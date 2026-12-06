import sqlite3

from DB_login import connect_db, set_audit_actor
from BE_RegistrarAssignments import normalize_program_code
from BE_EnrollmentRequests import _ensure_request_tables
from BE_AddStudent import hash_password
from BE_Curriculum import get_full_curriculum
from BE_Grades import check_subject_prerequisites
from BE_StudentSubjectApproval import _ensure_subject_approval_tables

def _normalize_semester(value):
    """Normalize common academic-semester labels for strict term matching."""
    normalized = "".join(
        character for character in str(value or "").casefold()
        if character.isalnum()
    )
    aliases = {
        "1stsemester": "firstsemester",
        "firstsem": "firstsemester",
        "1stsem": "firstsemester",
        "2ndsemester": "secondsemester",
        "secondsem": "secondsemester",
        "2ndsem": "secondsemester",
    }
    return aliases.get(normalized, normalized)


def _subject_semester_violations(academic_period_semester, selected_subjects):
    """Reject curriculum subjects that do not belong to the selected period."""
    selected_semester = _normalize_semester(academic_period_semester)
    if not selected_semester:
        return ["The selected academic period has no valid semester configured."]

    violations = []
    for subject in selected_subjects:
        subject_semester = _normalize_semester(subject.get("semester"))
        if subject_semester != selected_semester:
            violations.append(
                f"{subject.get('subject_code', 'Subject')} "
                f"({subject.get('semester') or 'Unspecified semester'})"
            )
    return violations


def add_program_chair(admin_user_id, full_name, email, password, program_code):

    if not full_name or not email or not password or not program_code:
        return False, "Please fill in all fields!"

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (admin_user_id,))
        admin = cursor.fetchone()
        if not admin or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."

        # Find the selected program
        cursor.execute("""
            SELECT program_id
            FROM programs
            WHERE UPPER(program_code) = ?
        """, (program_code.strip().upper(),))

        program = cursor.fetchone()

        if program is None:
            return False, "Program not found!"

        program_id = program[0]

        # Hash the password
        hashed_password = hash_password(password)

        # Create user account
        cursor.execute("""
            INSERT INTO users
            (full_name, email, password, role)
            VALUES (?, ?, ?, ?)
        """, (
            full_name.strip(),
            email.strip().lower(),
            hashed_password,
            "Program Chair"
        ))

        user_id = cursor.lastrowid

        # Assign program to the chair
        cursor.execute("""
            INSERT INTO program_chairs
            (user_id, program_id)
            VALUES (?, ?)
        """, (user_id, program_id))

        connection.commit()

        return True, "Program Chair account created successfully!"

    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Email already exists or program already has an assigned chair!"

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()




def get_program_chair_curriculum(user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        # Get the program assigned to this Program Chair
        cursor.execute("""
            SELECT p.program_code
            FROM program_chairs pc
            JOIN programs p
                ON pc.program_id = p.program_id
            JOIN users chair
                ON chair.user_id = pc.user_id
               AND chair.role = 'Program Chair'
               AND COALESCE(chair.account_status, 'Active') = 'Active'
            WHERE pc.user_id = ?
        """, (user_id,))

        result = cursor.fetchone()

        if result is None:
            return False, "No program assigned to this Program Chair!"

        program_code = result[0]

        # Retrieve the entire curriculum
        curriculum = get_full_curriculum(program_code)

        if not curriculum:
            return False, "No curriculum subjects found for this program!"

        return True, curriculum

    except sqlite3.Error as error:
        return False, f"Database error: {error}"

    finally:
        connection.close()




def get_curriculum_with_prerequisites(user_id, student_record_id):
    """Return prerequisite details only when the Chair owns the student's program."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT p.program_code, st.program
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users chair
              ON chair.user_id = pc.user_id
             AND chair.role = 'Program Chair'
               AND COALESCE(chair.account_status, 'Active') = 'Active'
            JOIN students st
              ON st.student_record_id = ?
            WHERE pc.user_id = ?
        """, (student_record_id, user_id))
        assignment = cursor.fetchone()
        if assignment is None:
            return False, (
                "Access denied. Program Chair account or student record not found."
            )
        if normalize_program_code(assignment[0]) != normalize_program_code(assignment[1]):
            return False, (
                "Access denied. Student is outside your assigned program."
            )
    except sqlite3.Error as error:
        return False, f"Unable to verify Program Chair access: {error}"
    finally:
        connection.close()

    success, curriculum = get_program_chair_curriculum(user_id)
    if not success:
        return False, curriculum

    subjects_with_status = []
    for subject in curriculum:
        curriculum_subject_id = subject[0]
        prerequisite_status = check_subject_prerequisites(
            student_record_id,
            curriculum_subject_id
        )
        subjects_with_status.append({
            "curriculum_subject_id": subject[0],
            "subject_code": subject[1],
            "subject_title": subject[2],
            "units": subject[3],
            "year_level": subject[4],
            "semester": subject[5],
            "prerequisite": subject[6],
            "corequisite": subject[7],
            "display_order": subject[8],
            "prerequisite_status": prerequisite_status
        })
    return True, subjects_with_status



def prepare_subject_selection(
    user_id,
    student_record_id,
    selected_curriculum_subject_ids
):
    if not selected_curriculum_subject_ids:
        return False, "Please select at least one subject!"

    try:
        selected_ids = [
            int(subject_id)
            for subject_id in selected_curriculum_subject_ids
        ]
    except (ValueError, TypeError):
        return False, "Invalid subject selection!"

    if len(selected_ids) != len(set(selected_ids)):
        return False, "Duplicate subject selection detected!"

    success, curriculum = get_curriculum_with_prerequisites(
        user_id,
        student_record_id
    )

    if not success:
        return False, curriculum

    curriculum_lookup = {
        subject["curriculum_subject_id"]: subject
        for subject in curriculum
    }

    selected_subjects = []

    for subject_id in selected_ids:
        if subject_id not in curriculum_lookup:
            return False, (
                f"Subject ID {subject_id} does not belong "
                "to the Program Chair's assigned curriculum!"
            )

        selected_subjects.append(curriculum_lookup[subject_id])

    total_units = sum(
        subject["units"]
        for subject in selected_subjects
    )

    return True, {
        "selected_subjects": selected_subjects,
        "total_units": total_units
    }



def get_student_enrollment_warnings(
    user_id,
    student_record_id,
    academic_period_id,
    selected_curriculum_subject_ids
):
    """Preview curriculum warnings before the Chair confirms subject assignment."""
    success, result = prepare_subject_selection(
        user_id,
        student_record_id,
        selected_curriculum_subject_ids
    )
    if not success:
        return False, result

    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)

        cursor.execute("""
            SELECT p.program_code, st.program
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users chair
              ON chair.user_id = pc.user_id
             AND chair.role = 'Program Chair'
             AND COALESCE(chair.account_status, 'Active') = 'Active'
            JOIN students st ON st.student_record_id = ?
            WHERE pc.user_id = ?
        """, (student_record_id, user_id))
        assignment = cursor.fetchone()
        if assignment is None:
            return False, "Program Chair or student not found!"
        if normalize_program_code(assignment[0]) != normalize_program_code(assignment[1]):
            return False, "Student does not belong to your assigned program!"

        cursor.execute("""
            SELECT semester
            FROM academic_periods
            WHERE academic_period_id = ?
        """, (academic_period_id,))
        period = cursor.fetchone()
        if period is None:
            return False, "Academic period not found!"

        # Match the verification audit used by the Subject Selection list
        # and final save. Keep the status fallback for legacy/test databases
        # where the audit field may not have been populated.
        cursor.execute("PRAGMA table_info(enrollment_requests)")
        request_columns = {row[1] for row in cursor.fetchall()}
        if "program_chair_verified_by" in request_columns:
            verification_condition = (
                "program_chair_verified_by IS NOT NULL "
                "OR LOWER(TRIM(status)) = 'program chair verified'"
            )
        else:
            verification_condition = (
                "LOWER(TRIM(status)) = 'program chair verified'"
            )
        cursor.execute(f"""
            SELECT request_id
            FROM enrollment_requests
            WHERE student_record_id = ?
              AND academic_period_id = ?
              AND ({verification_condition})
            ORDER BY request_id DESC
            LIMIT 1
        """, (student_record_id, academic_period_id))
        if cursor.fetchone() is None:
            return False, (
                "This student's academic history has not been verified by the Program Chair."
            )

        cursor.execute("""
            SELECT enrollment_id
            FROM enrollments
            WHERE student_record_id = ?
              AND academic_period_id = ?
        """, (student_record_id, academic_period_id))
        if cursor.fetchone() is not None:
            return False, "Student already has an enrollment for this academic period!"

        selected_subjects = result["selected_subjects"]
        warnings = [
            "Different semester: " + item
            for item in _subject_semester_violations(
                period[0], selected_subjects
            )
        ]

        from BE_ProgramChairRules import (
            _previously_passed_subject_violations,
            _subject_rule_violations,
        )
        warnings.extend(
            "Previously passed subject: " + item
            for item in _previously_passed_subject_violations(
                cursor, student_record_id, selected_subjects
            )
        )

        curriculum_ok, curriculum = get_curriculum_with_prerequisites(
            user_id, student_record_id
        )
        if not curriculum_ok:
            return False, curriculum
        selected_ids = {
            subject["curriculum_subject_id"] for subject in selected_subjects
        }
        warnings.extend(
            "Prerequisite/corequisite warning: " + item
            for item in _subject_rule_violations(
                cursor, student_record_id, selected_subjects,
                curriculum, selected_ids
            )
        )
        return True, sorted(set(warnings))
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()



def save_student_enrollment(
    user_id,
    student_record_id,
    academic_period_id,
    selected_curriculum_subject_ids
):
    # Validate and prepare selected subjects
    success, result = prepare_subject_selection(
        user_id,
        student_record_id,
        selected_curriculum_subject_ids
    )

    if not success:
        return False, result

    connection = connect_db()
    set_audit_actor(connection, user_id)
    cursor = connection.cursor()

    try:
        _ensure_request_tables(cursor)

        # Verify Program Chair assignment and student program
        cursor.execute("""
            SELECT p.program_code, st.program
            FROM program_chairs pc
            JOIN programs p
                ON pc.program_id = p.program_id
            JOIN users chair
                ON chair.user_id = pc.user_id
               AND chair.role = 'Program Chair'
               AND COALESCE(chair.account_status, 'Active') = 'Active'
            JOIN students st
                ON st.student_record_id = ?
            WHERE pc.user_id = ?
        """, (student_record_id, user_id))

        assignment = cursor.fetchone()

        if assignment is None:
            return False, "Program Chair or student not found!"

        if normalize_program_code(assignment[0]) != normalize_program_code(assignment[1]):
            return False, "Student does not belong to your assigned program!"

        # Verify academic period
        cursor.execute("""
            SELECT semester
            FROM academic_periods
            WHERE academic_period_id = ?
        """, (academic_period_id,))

        academic_period = cursor.fetchone()
        if academic_period is None:
            return False, "Academic period not found!"

        selected_subjects = result["selected_subjects"]
        warnings = []
        semester_violations = _subject_semester_violations(
            academic_period[0], selected_subjects
        )
        warnings.extend("Different semester: " + item for item in semester_violations)

        # Prefer the verification audit field so later workflow statuses do
        # not hide a previously verified request. Older/test schemas may not
        # have completed the request-table migration, so retain the legacy
        # status check as a compatibility fallback.
        cursor.execute("PRAGMA table_info(enrollment_requests)")
        request_columns = {row[1] for row in cursor.fetchall()}
        has_chair_audit = "program_chair_verified_by" in request_columns
        verification_condition = (
            "program_chair_verified_by IS NOT NULL"
            if has_chair_audit else "LOWER(TRIM(status)) = 'program chair verified'"
        )
        cursor.execute(f"""
            SELECT request_id
            FROM enrollment_requests
            WHERE student_record_id = ?
              AND academic_period_id = ?
              AND {verification_condition}
            ORDER BY request_id DESC
            LIMIT 1
        """, (student_record_id, academic_period_id))
        request = cursor.fetchone()
        if request is None:
            return False, (
                "This student's previous academic history has not yet been verified by the Program Chair."
            )

        # Prevent duplicate enrollment
        cursor.execute("""
            SELECT enrollment_id
            FROM enrollments
            WHERE student_record_id = ?
              AND academic_period_id = ?
        """, (student_record_id, academic_period_id))

        if cursor.fetchone() is not None:
            return False, "Student already has an enrollment for this academic period!"

        from BE_ProgramChairRules import (
            _previously_passed_subject_violations,
            _subject_rule_violations,
        )
        completed_subject_violations = _previously_passed_subject_violations(
            cursor, student_record_id, selected_subjects
        )
        warnings.extend(
            "Previously passed subject: " + item
            for item in completed_subject_violations
        )

        curriculum_ok, curriculum = get_curriculum_with_prerequisites(
            user_id, student_record_id
        )
        if not curriculum_ok:
            return False, curriculum
        selected_ids = {
            subject["curriculum_subject_id"] for subject in selected_subjects
        }
        rule_violations = _subject_rule_violations(
            cursor, student_record_id, selected_subjects, curriculum, selected_ids
        )
        warnings.extend(
            "Prerequisite/corequisite warning: " + item
            for item in rule_violations
        )

        # Prevent duplicate subject assignments
        for subject in selected_subjects:
            cursor.execute("""
                SELECT student_subject_id
                FROM student_subjects
                WHERE student_record_id = ?
                  AND curriculum_subject_id = ?
                  AND academic_period_id = ?
            """, (
                student_record_id,
                subject["curriculum_subject_id"],
                academic_period_id
            ))

            if cursor.fetchone() is not None:
                return False, (
                    f"{subject['subject_code']} is already assigned "
                    "to this student for this academic period!"
                )

        # Create enrollment record
        cursor.execute("""
            INSERT INTO enrollments (
                student_record_id,
                academic_period_id,
                status
            )
            VALUES (?, ?, ?)
        """, (
            student_record_id,
            academic_period_id,
            "For Assessment"
        ))

        enrollment_id = cursor.lastrowid

        # Save selected subjects
        for subject in selected_subjects:
            cursor.execute("""
                INSERT INTO student_subjects (
                    student_record_id,
                    curriculum_subject_id,
                    academic_period_id,
                    status
                )
                VALUES (?, ?, ?, ?)
            """, (
                student_record_id,
                subject["curriculum_subject_id"],
                academic_period_id,
                "For Assessment"
            ))

        cursor.execute(f"""
            UPDATE enrollment_requests
            SET status = 'Subjects Assigned'
            WHERE request_id = ?
              AND student_record_id = ?
              AND academic_period_id = ?
              AND {verification_condition}
        """, (request[0], student_record_id, academic_period_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "The verified enrollment request changed during assignment. "
                "Refresh the student record and try again."
            )
        connection.commit()

        return True, {
            "enrollment_id": enrollment_id,
            "status": "For Assessment",
            "selected_subjects": selected_subjects,
            "total_units": result["total_units"],
            "warnings": warnings
        }

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()



def get_program_enrollment_records(user_id):
    """Return enrollment records limited to the Program Chair's assigned program."""
    connection = connect_db()
    cursor = connection.cursor()

    try:
        # Ensure approval tracking exists before excluding sent records from
        # the active Enrollment Records list. The enrollment itself is retained.
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            SELECT
                e.enrollment_id,
                st.student_id,
                u.full_name,
                ap.school_year,
                ap.semester,
                e.status,
                e.created_at,
                COALESCE(
                    GROUP_CONCAT(DISTINCT sub.subject_code || ' - ' || sub.subject_title),
                    'No subjects recorded'
                ) AS subjects,
                COALESCE((
                    SELECT sec.section_name
                    FROM student_section_assignments asa
                    JOIN program_sections sec ON sec.section_id = asa.section_id
                    WHERE asa.student_record_id = e.student_record_id
                      AND asa.academic_period_id = e.academic_period_id
                    LIMIT 1
                ), 'Not Assigned') AS section_name,
                e.student_record_id,
                e.academic_period_id
            FROM program_chairs pc
            JOIN programs p
                ON pc.program_id = p.program_id
            JOIN users chair
                ON chair.user_id = pc.user_id
               AND chair.role = 'Program Chair'
               AND COALESCE(chair.account_status, 'Active') = 'Active'
            JOIN students st
                ON UPPER(REPLACE(TRIM(st.program), ' ', '')) =
                   UPPER(REPLACE(TRIM(p.program_code), ' ', ''))
            JOIN users u
                ON st.user_id = u.user_id
            JOIN enrollments e
                ON e.student_record_id = st.student_record_id
            JOIN academic_periods ap
                ON e.academic_period_id = ap.academic_period_id
            LEFT JOIN student_subjects ss
                ON ss.student_record_id = e.student_record_id
               AND ss.academic_period_id = e.academic_period_id
            LEFT JOIN curriculum_subjects cs
                ON ss.curriculum_subject_id = cs.curriculum_subject_id
            LEFT JOIN subjects sub
                ON cs.subject_id = sub.subject_id
            WHERE pc.user_id = ?
              AND LOWER(TRIM(COALESCE(e.status, ''))) <> 'enrolled'
              AND NOT EXISTS (
                  SELECT 1
                  FROM enrollment_subject_approvals esa
                  WHERE esa.enrollment_id = e.enrollment_id
                    AND LOWER(TRIM(COALESCE(esa.status, ''))) = 'submitted'
                    AND EXISTS (
                        SELECT 1
                        FROM enrollment_subject_approval_items accepted_item
                        WHERE accepted_item.approval_id = esa.approval_id
                    )
                    AND NOT EXISTS (
                        SELECT 1
                        FROM enrollment_subject_approval_items undecided_item
                        WHERE undecided_item.approval_id = esa.approval_id
                          AND LOWER(TRIM(COALESCE(undecided_item.decision, ''))) <> 'accepted'
                    )
              )
            GROUP BY
                e.enrollment_id,
                st.student_id,
                u.full_name,
                ap.school_year,
                ap.semester,
                e.status,
                e.created_at
            ORDER BY e.created_at DESC, e.enrollment_id DESC
        """, (user_id,))

        return True, cursor.fetchall()

    except sqlite3.Error as error:
        return False, f"Database error: {error}"

    finally:
        connection.close()


if __name__ == "__main__":

    from getpass import getpass

    print("=== Create Program Chair Test ===")

    admin_user_id = int(input("Admin User ID: "))
    full_name = input("Full Name: ")
    email = input("Email: ")
    password = getpass("Password: ")
    program_code = input("Program (BSCpE/BSECE): ")

    success, message = add_program_chair(
        admin_user_id,
        full_name,
        email,
        password,
        program_code
    )

    if success:
        print("SUCCESS:", message)
    else:
        print("ERROR:", message)
