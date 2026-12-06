import re
from decimal import Decimal, InvalidOperation
from DB_login import connect_db, set_audit_actor
from BE_RegistrarAssignments import registrar_can_access_student, normalize_program_code
from BE_Curriculum import normalize_curriculum_year_level


def get_student_subjects(student_record_id, academic_period_id, registrar_user_id):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        if academic_period_id is None:
            return []
        permitted, _reason = registrar_can_access_student(
            cursor, registrar_user_id, student_record_id,
            academic_period_id=academic_period_id
        )
        if not permitted:
            return []
        query = """
            SELECT
                ss.student_subject_id,
                ss.curriculum_subject_id,
                s.subject_code,
                s.subject_title,
                s.units,
                cs.year_level,
                cs.semester,
                ss.instructor_name,
                ss.status,
                CASE
                    WHEN UPPER(TRIM(COALESCE(ss.status, ''))) = 'DROP'
                    THEN NULL ELSE g.final_grade
                END AS final_grade,
                CASE
                    WHEN UPPER(TRIM(COALESCE(ss.status, ''))) = 'DROP'
                    THEN 0 ELSE g.is_released
                END AS is_released
            FROM student_subjects ss
            JOIN curriculum_subjects cs
                ON ss.curriculum_subject_id = cs.curriculum_subject_id
            JOIN subjects s
                ON cs.subject_id = s.subject_id
            LEFT JOIN grades g
                ON ss.student_subject_id = g.student_subject_id
            WHERE ss.student_record_id = ?
        """

        parameters = [student_record_id]

        if academic_period_id is not None:
            query += " AND ss.academic_period_id = ?"
            parameters.append(academic_period_id)

        query += """
            ORDER BY
                CASE LOWER(TRIM(cs.year_level))
                    WHEN '1st year' THEN 1
                    WHEN 'first year' THEN 1
                    WHEN '2nd year' THEN 2
                    WHEN 'second year' THEN 2
                    WHEN '3rd year' THEN 3
                    WHEN 'third year' THEN 3
                    WHEN '4th year' THEN 4
                    WHEN 'fourth year' THEN 4
                    ELSE 5
                END,
                CASE cs.semester
                    WHEN 'First Semester' THEN 1
                    WHEN 'Second Semester' THEN 2
                    WHEN 'Mid-Year Term' THEN 3
                    WHEN 'Summer' THEN 3
                    ELSE 4
                END,
                cs.display_order
        """

        cursor.execute(query, parameters)

        return cursor.fetchall()

    except Exception as error:
        print("Error retrieving student subjects:", error)
        return []

    finally:
        connection.close()


def set_student_subject_drop(student_subject_id, registrar_user_id):
    """Mark one assigned subject as DROP without deleting its grade history."""
    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (registrar_user_id,))
        actor = cursor.fetchone()
        if not actor or actor[0] != "Registrar" or actor[1] != "Active":
            return False, "Only an authorized Registrar can mark a subject as DROP."

        cursor.execute("""
            SELECT student_record_id, academic_period_id, status
            FROM student_subjects
            WHERE student_subject_id = ?
        """, (student_subject_id,))
        subject = cursor.fetchone()
        if not subject:
            return False, "Student subject record not found."

        student_record_id, academic_period_id, current_status = subject
        cursor.execute("""
            SELECT e.status, ea.status
            FROM enrollments e
            LEFT JOIN enrollment_assessments ea
              ON ea.enrollment_id = e.enrollment_id
            WHERE e.student_record_id = ? AND e.academic_period_id = ?
            ORDER BY e.enrollment_id DESC
            LIMIT 1
        """, (student_record_id, academic_period_id))
        enrollment = cursor.fetchone()
        if enrollment and (
            str(enrollment[0] or "").strip().casefold() == "enrolled"
            or str(enrollment[1] or "").strip().casefold() == "released"
        ):
            return False, (
                "Subjects cannot be marked as DROP after the enrollment is "
                "finalized or the EAF has been released."
            )

        permitted, reason = registrar_can_access_student(
            cursor, registrar_user_id, student_record_id,
            academic_period_id=academic_period_id
        )
        if not permitted:
            return False, reason or "Access denied."

        if str(current_status or "").strip().upper() == "DROP":
            return False, "This subject is already marked as DROP."

        cursor.execute("""
            SELECT 1 FROM grades
            WHERE student_subject_id = ? AND is_released = 1
            LIMIT 1
        """, (student_subject_id,))
        if cursor.fetchone():
            return False, "A subject with a released grade cannot be marked as DROP."

        cursor.execute("""
            UPDATE student_subjects
            SET status = 'DROP'
            WHERE student_subject_id = ?
              AND student_record_id = ?
              AND academic_period_id = ?
        """, (student_subject_id, student_record_id, academic_period_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, "The subject status was not updated."

        connection.commit()
        return True, "Subject marked as DROP. Its grade will be treated as empty."
    except Exception as error:
        connection.rollback()
        print("Error marking subject as DROP:", error)
        return False, str(error)
    finally:
        connection.close()


def assign_semester_subjects(
    student_record_id,
    academic_period_id,
    year_level,
    semester
):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT students.program
            FROM students
            WHERE student_record_id = ?
        """, (student_record_id,))

        student = cursor.fetchone()

        if student is None:
            return False, "Student not found."

        program_code = normalize_program_code(student[0])

        normalized_year = normalize_curriculum_year_level(year_level).casefold()
        year_aliases = {
            "1st year": ("1st year", "first year"),
            "2nd year": ("2nd year", "second year"),
            "3rd year": ("3rd year", "third year"),
            "4th year": ("4th year", "fourth year"),
        }
        matching_year_labels = year_aliases.get(normalized_year, (normalized_year,))
        placeholders = ", ".join("?" for _ in matching_year_labels)
        cursor.execute(f"""
            SELECT
                cs.curriculum_subject_id
            FROM curriculum_subjects cs
            JOIN programs p
                ON cs.program_id = p.program_id
            WHERE UPPER(REPLACE(TRIM(p.program_code), ' ', '')) = ?
              AND LOWER(TRIM(cs.year_level)) IN ({placeholders})
              AND LOWER(TRIM(cs.semester)) = LOWER(TRIM(?))
            ORDER BY cs.display_order
        """, (program_code, *matching_year_labels, semester))

        curriculum_subjects = cursor.fetchall()

        if not curriculum_subjects:
            return False, "No curriculum subjects found."

        added_count = 0

        for subject in curriculum_subjects:
            cursor.execute("""
                SELECT student_subject_id
                FROM student_subjects
                WHERE student_record_id = ?
                  AND curriculum_subject_id = ?
                  AND academic_period_id = ?
            """, (
                student_record_id,
                subject[0],
                academic_period_id
            ))

            if cursor.fetchone() is None:
                cursor.execute("""
                    INSERT INTO student_subjects
                    (
                        student_record_id,
                        curriculum_subject_id,
                        academic_period_id,
                        status
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    student_record_id,
                    subject[0],
                    academic_period_id,
                    "For Assessment"
                ))

                added_count += 1

        connection.commit()

        return True, f"{added_count} subjects assigned successfully."

    except Exception as error:
        connection.rollback()
        print("Error assigning semester subjects:", error)
        return False, str(error)

    finally:
        connection.close()


def _is_passing_grade(value):
    """
    Returns True only if the grade is a valid numeric value
    between 1.00 and 3.00, inclusive.
    """
    try:
        grade = Decimal(str(value).strip())

        if not grade.is_finite():
            return False

        return Decimal("1.00") <= grade <= Decimal("3.00")

    except (InvalidOperation, ValueError, TypeError):
        return False



def _normalize_prerequisite(value):
    """Normalize subject codes and titles for matching."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _get_year_number(year_level):
    """Convert year-level labels into numbers."""
    value = year_level.strip().lower()

    year_numbers = {
        "first year": 1,
        "second year": 2,
        "third year": 3,
        "fourth year": 4,
        "1st year": 1,
        "2nd year": 2,
        "3rd year": 3,
        "4th year": 4
    }

    return year_numbers.get(value)


def check_subject_prerequisites(student_record_id, curriculum_subject_id):
    """
    Check all prerequisites of a selected curriculum subject.

    A subject prerequisite is satisfied only if the student
    has a released passing grade (1.00 to 3.00).

    Year-standing requirements are checked against the
    student's current year level.

    Returns a list of prerequisite status dictionaries.
    """

    connection = connect_db()
    cursor = connection.cursor()

    try:
        # Get student program, year level, and target prerequisite
        cursor.execute("""
            SELECT
                st.program,
                st.year_level,
                cs.prerequisite
            FROM students st
            JOIN curriculum_subjects cs
                ON cs.curriculum_subject_id = ?
            JOIN programs p
                ON p.program_id = cs.program_id
            WHERE st.student_record_id = ?
              AND UPPER(REPLACE(TRIM(st.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(p.program_code), ' ', ''))
        """, (curriculum_subject_id, student_record_id))

        student_data = cursor.fetchone()

        if student_data is None:
            return [{
                "prerequisite": "Student or subject not found",
                "satisfied": False,
                "message": "Unable to validate prerequisites."
            }]

        program_code, year_level, prerequisite_text = student_data

        if not prerequisite_text or not prerequisite_text.strip():
            return []

        # Get all subjects in the student's program
        cursor.execute("""
            SELECT
                cs.curriculum_subject_id,
                s.subject_code,
                s.subject_title
            FROM curriculum_subjects cs
            JOIN subjects s
                ON s.subject_id = cs.subject_id
            JOIN programs p
                ON p.program_id = cs.program_id
            WHERE UPPER(TRIM(p.program_code)) =
                  UPPER(TRIM(?))
        """, (program_code,))

        curriculum_subjects = cursor.fetchall()

        # Separate multiple prerequisites
        prerequisites = [
            item.strip()
            for item in re.split(r"[,;]", prerequisite_text)
            if item.strip()
        ]

        results = []

        for prerequisite in prerequisites:

            # Check year-standing requirements
            standing_match = re.fullmatch(
                r"(\d+)(?:st|nd|rd|th)\s+year\s+standing",
                prerequisite,
                re.IGNORECASE
            )

            if standing_match:
                required_year = int(standing_match.group(1))
                student_year = _get_year_number(year_level)

                satisfied = (
                    student_year is not None
                    and student_year >= required_year
                )

                results.append({
                    "prerequisite": prerequisite,
                    "satisfied": satisfied,
                    "message": (
                        "Year standing requirement satisfied."
                        if satisfied
                        else "Year standing requirement not yet satisfied."
                    )
                })

                continue


            # Match prerequisite by subject code or title
            normalized_prerequisite = _normalize_prerequisite(
                prerequisite
            )

            code_matches = []
            title_matches = []

            for subject in curriculum_subjects:
                curriculum_id, subject_code, subject_title = subject

                if (
                    normalized_prerequisite
                    == _normalize_prerequisite(subject_code)
                ):
                    code_matches.append(curriculum_id)

                elif (
                    normalized_prerequisite
                    == _normalize_prerequisite(subject_title)
                ):
                    title_matches.append(curriculum_id)

            # Prioritize exact subject code matches.
            if code_matches:
                matching_ids = code_matches

            elif title_matches:
                if len(title_matches) > 1:
                    results.append({
                        "prerequisite": prerequisite,
                        "satisfied": False,
                        "message": (
                            "Ambiguous prerequisite title. "
                            "Please verify curriculum data."
                        )
                    })

                    continue

                matching_ids = title_matches

            else:
                results.append({
                    "prerequisite": prerequisite,
                    "satisfied": False,
                    "message": (
                        "Unresolved prerequisite. "
                        "Please verify curriculum data."
                    )
                })

                continue

            # Check for a released passing grade
            passed = False


            matching_codes = [
                subject_code
                for curriculum_id, subject_code, _subject_title in curriculum_subjects
                if curriculum_id in matching_ids
            ]

            for matched_id in matching_ids:
                cursor.execute("""
                    SELECT g.final_grade
                    FROM student_subjects ss
                    JOIN grades g
                        ON g.student_subject_id =
                           ss.student_subject_id
                    WHERE ss.student_record_id = ?
                      AND ss.curriculum_subject_id = ?
                      AND g.is_released = 1
                      AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                """, (student_record_id, matched_id))

                grade_rows = cursor.fetchall()

                if any(
                    _is_passing_grade(row[0])
                    for row in grade_rows
                ):
                    passed = True
                    break

            # Registrar-encoded previous academic-history grades are stored
            # on enrollment request subjects, not student_subjects. They
            # are released individually when saved and must satisfy the
            # same prerequisite rule as released current-record grades.
            if not passed and matching_codes:
                placeholders = ", ".join("?" for _ in matching_codes)
                cursor.execute(f"""
                    SELECT ers.previous_grade
                    FROM enrollment_requests er
                    JOIN enrollment_request_subjects ers
                      ON ers.request_id = er.request_id
                    WHERE er.student_record_id = ?
                      AND COALESCE(ers.previous_grade_released, 0) = 1
                      AND UPPER(TRIM(ers.subject_code)) IN (
                          {placeholders}
                      )
                """, (student_record_id, *[
                    str(code).strip().upper() for code in matching_codes
                ]))
                historical_grade_rows = cursor.fetchall()
                passed = any(
                    _is_passing_grade(row[0])
                    for row in historical_grade_rows
                )

            results.append({
                "prerequisite": prerequisite,
                "satisfied": passed,
                "message": (
                    "Prerequisite completed."
                    if passed
                    else "No released passing grade found."
                )
            })

        return results

    except Exception as error:
        print("Error checking prerequisites:", error)

        return [{
            "prerequisite": "Validation error",
            "satisfied": False,
            "message": str(error)
        }]

    finally:
        connection.close()

# Official grade values accepted by the Registrar grade-entry workflow.
APPROVED_GRADES = (
    "1.00", "1.25", "1.50", "1.75", "2.00", "2.25",
    "2.50", "2.75", "3.00", "4.00", "5.00", "INC"
)


def _validate_registrar(registrar_user_id, cursor):
    """Allow grade changes only from an account with the Registrar role."""
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (registrar_user_id,))
    user = cursor.fetchone()

    return (
        user is not None
        and user[0] in ("Registrar", "Admin")
        and user[1] == "Active"
    )


def _ensure_grade_correction_table(cursor):
    """Create an append-only audit table for corrections to released grades."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS grade_correction_history (
            correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            grade_id INTEGER NOT NULL,
            student_subject_id INTEGER NOT NULL,
            previous_grade TEXT NOT NULL,
            corrected_grade TEXT NOT NULL,
            correction_reason TEXT NOT NULL,
            changed_by INTEGER NOT NULL,
            changed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (grade_id) REFERENCES grades(grade_id),
            FOREIGN KEY (student_subject_id)
                REFERENCES student_subjects(student_subject_id),
            FOREIGN KEY (changed_by) REFERENCES users(user_id)
        )
    """)



def _has_eligible_enrollment_request_for_subject(cursor, student_subject_id):
    """Check that a subject belongs to a requested and assigned enrollment."""
    cursor.execute("""
        SELECT 1
        FROM student_subjects ss
        JOIN enrollment_requests er
          ON er.student_record_id = ss.student_record_id
         AND er.academic_period_id = ss.academic_period_id
        JOIN enrollments e
          ON e.student_record_id = ss.student_record_id
         AND e.academic_period_id = ss.academic_period_id
        WHERE ss.student_subject_id = ?
          AND er.status IN ('Grades Encoded', 'Grades Released')
    """, (student_subject_id,))
    return cursor.fetchone() is not None


def save_and_release_student_subject_grade(
    student_subject_id,
    final_grade,
    registrar_user_id
):
    """Save and release a new or unreleased grade in one transaction."""
    grade_value = str(final_grade).strip().upper()
    if grade_value not in APPROVED_GRADES:
        return False, "Invalid grade. Please select an approved grade value."

    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        if not _validate_registrar(registrar_user_id, cursor):
            return False, "Only Registrar or Admin accounts can manage grades."
        cursor.execute("""
            SELECT student_record_id, academic_period_id, status
            FROM student_subjects WHERE student_subject_id = ?
        """, (student_subject_id,))
        subject_scope = cursor.fetchone()
        if not subject_scope:
            return False, "Student subject record not found."
        if str(subject_scope[2] or "").strip().upper() == "DROP":
            return False, "This subject is marked as DROP and cannot receive a grade."
        permitted, access_reason = registrar_can_access_student(
            cursor, registrar_user_id, subject_scope[0],
            academic_period_id=subject_scope[1]
        )
        if not permitted:
            return False, access_reason
        if not _has_eligible_enrollment_request_for_subject(cursor, student_subject_id):
            return False, "This subject is not part of a verified enrollment request."

        cursor.execute("""
            SELECT grade_id, is_released
            FROM grades
            WHERE student_subject_id = ?
        """, (student_subject_id,))
        existing = cursor.fetchone()

        if existing and existing[1]:
            return False, "This grade is already released. Use the correction workflow."

        if existing:
            cursor.execute("""
                UPDATE grades
                SET final_grade = ?, is_released = 1,
                    encoded_by = ?, encoded_at = CURRENT_TIMESTAMP
                WHERE student_subject_id = ? AND is_released = 0
            """, (grade_value, registrar_user_id, student_subject_id))
        else:
            cursor.execute("""
                INSERT INTO grades
                (student_subject_id, final_grade, is_released, encoded_by)
                VALUES (?, ?, 1, ?)
            """, (student_subject_id, grade_value, registrar_user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "The grade was not saved and released. Please refresh and try again."

        connection.commit()
        return True, "Grade saved and released successfully."
    except Exception as error:
        connection.rollback()
        print("Error saving and releasing grade:", error)
        return False, str(error)
    finally:
        connection.close()



def save_all_student_period_grades(student_record_id, academic_period_id, grade_map, registrar_user_id):
    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        if not _validate_registrar(registrar_user_id, cursor):
            return False, "Only Registrar or Admin accounts can save grades."
        permitted, reason = registrar_can_access_student(
            cursor, registrar_user_id, student_record_id,
            academic_period_id=academic_period_id
        )
        if not permitted:
            return False, reason
        cursor.execute("""
            SELECT 1 FROM enrollment_requests er
            JOIN enrollments e
              ON e.student_record_id = er.student_record_id
             AND e.academic_period_id = er.academic_period_id
            WHERE er.student_record_id = ? AND er.academic_period_id = ?
              AND er.status IN ('Subjects Assigned', 'Grades Encoded')
        """, (student_record_id, academic_period_id))
        if cursor.fetchone() is None:
            return False, "This student has no verified enrollment with assigned subjects for the selected period."
        cursor.execute("""
            SELECT ss.student_subject_id, g.final_grade, g.is_released, ss.status
            FROM student_subjects ss LEFT JOIN grades g
            ON g.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
        """, (student_record_id, academic_period_id))
        rows = cursor.fetchall()
        if not rows:
            return False, "No assigned subjects found."
        active_rows = [row for row in rows if str(row[3] or "").strip().upper() != "DROP"]
        dropped_ids = {str(row[0]) for row in rows if str(row[3] or "").strip().upper() == "DROP"}
        values = {str(k): str(v or "").strip().upper() for k, v in (grade_map or {}).items()}
        if set(values) - {str(row[0]) for row in rows}:
            return False, "The submitted grade list contains an unknown subject."
        if any(values.get(sid, "") for sid in dropped_ids):
            return False, "DROP subjects must remain blank and cannot receive grades."
        if any(not values.get(str(row[0])) for row in active_rows):
            return False, "A grade is required for every non-DROP assigned subject."
        for sid, old_grade, released, _status in active_rows:
            value = values[str(sid)]
            if value not in APPROVED_GRADES:
                return False, "One or more grades are invalid or missing."
            if released and str(old_grade).strip().upper() != value:
                return False, "Released grades must be corrected individually with an audit reason."
        count = 0
        for sid, old_grade, released, _status in active_rows:
            if released:
                continue
            value = values[str(sid)]
            cursor.execute("SELECT grade_id FROM grades WHERE student_subject_id = ?", (sid,))
            exists = cursor.fetchone()
            if exists:
                cursor.execute("""
                    UPDATE grades SET final_grade = ?, is_released = 0,
                    encoded_by = ?, encoded_at = CURRENT_TIMESTAMP
                    WHERE student_subject_id = ? AND is_released = 0
                """, (value, registrar_user_id, sid))
            else:
                cursor.execute("""
                    INSERT INTO grades (student_subject_id, final_grade, is_released, encoded_by)
                    VALUES (?, ?, 0, ?)
                """, (sid, value, registrar_user_id))
            if cursor.rowcount != 1:
                connection.rollback()
                return False, (
                    "A grade changed while the batch was being saved. "
                    "No batch changes were kept; refresh and try again."
                )
            count += 1
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Grades Encoded'
            WHERE student_record_id = ? AND academic_period_id = ?
              AND status IN ('Subjects Assigned', 'Grades Encoded')
        """, (student_record_id, academic_period_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "The enrollment request changed while grades were being saved. "
                "Refresh the record and try again."
            )
        connection.commit()
        return True, f"{count} grade(s) saved as unreleased."
    except Exception as error:
        connection.rollback()
        print("Error saving batch grades:", error)
        return False, str(error)
    finally:
        connection.close()


def release_all_student_period_grades(student_record_id, academic_period_id, registrar_user_id):
    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        if not _validate_registrar(registrar_user_id, cursor):
            return False, "Only Registrar or Admin accounts can release grades."
        permitted, reason = registrar_can_access_student(
            cursor, registrar_user_id, student_record_id,
            academic_period_id=academic_period_id
        )
        if not permitted:
            return False, reason
        cursor.execute("""
            SELECT status
            FROM enrollments
            WHERE student_record_id = ? AND academic_period_id = ?
            ORDER BY enrollment_id DESC
            LIMIT 1
        """, (student_record_id, academic_period_id))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "No enrollment record found for the selected academic period."
        if str(enrollment[0] or "").strip().casefold() != "enrolled":
            return False, "Release the student's EAF before releasing final grades."
        cursor.execute("""
            SELECT 1 FROM enrollment_requests er
            JOIN enrollments e
              ON e.student_record_id = er.student_record_id
             AND e.academic_period_id = er.academic_period_id
            WHERE er.student_record_id = ? AND er.academic_period_id = ?
              AND er.status IN ('Grades Encoded', 'Grades Released')
        """, (student_record_id, academic_period_id))
        if cursor.fetchone() is None:
            return False, "This student has no verified enrollment with assigned subjects for the selected period."
        cursor.execute("""
            SELECT ss.student_subject_id, g.final_grade, ss.status
            FROM student_subjects ss LEFT JOIN grades g
            ON g.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
        """, (student_record_id, academic_period_id))
        rows = cursor.fetchall()
        if not rows:
            return False, "No assigned subjects found."
        active_rows = [row for row in rows if str(row[2] or "").strip().upper() != "DROP"]
        if not active_rows:
            return False, "All assigned subjects are marked as DROP; there are no grades to release."
        missing = [row[0] for row in active_rows if not row[1]]
        if missing:
            return False, f"{len(missing)} non-DROP assigned subject(s) have no saved grade."
        cursor.execute("""
            UPDATE grades SET is_released = 1
            WHERE is_released = 0 AND student_subject_id IN (
                SELECT student_subject_id FROM student_subjects
                WHERE student_record_id = ? AND academic_period_id = ?
                  AND UPPER(TRIM(COALESCE(status, ''))) <> 'DROP'
            )
        """, (student_record_id, academic_period_id))
        count = cursor.rowcount
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Grades Released'
            WHERE student_record_id = ? AND academic_period_id = ?
              AND status IN ('Grades Encoded', 'Grades Released')
        """, (student_record_id, academic_period_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "The enrollment request changed while grades were being released. "
                "Refresh the record and try again."
            )
        connection.commit()
        return True, f"{count} grade(s) released successfully."
    except Exception as error:
        connection.rollback()
        print("Error releasing batch grades:", error)
        return False, str(error)
    finally:
        connection.close()


def correct_released_student_subject_grade(
    student_subject_id,
    corrected_grade,
    registrar_user_id,
    correction_reason
):
    """Correct a released grade while preserving its previous value in audit history."""
    grade_value = str(corrected_grade).strip().upper()
    reason = str(correction_reason or "").strip()

    if grade_value not in APPROVED_GRADES:
        return False, "Invalid grade. Please select an approved grade value."
    if not reason:
        return False, "Please provide a reason for correcting this grade."

    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        if not _validate_registrar(registrar_user_id, cursor):
            return False, "Only Registrar or Admin accounts can correct grades."
        cursor.execute("""
            SELECT student_record_id, academic_period_id, status
            FROM student_subjects WHERE student_subject_id = ?
        """, (student_subject_id,))
        subject_scope = cursor.fetchone()
        if not subject_scope:
            return False, "Student subject record not found."
        if str(subject_scope[2] or "").strip().upper() == "DROP":
            return False, "A DROP subject cannot use the grade correction workflow."
        permitted, access_reason = registrar_can_access_student(
            cursor, registrar_user_id, subject_scope[0],
            academic_period_id=subject_scope[1]
        )
        if not permitted:
            return False, access_reason
        if not _has_eligible_enrollment_request_for_subject(cursor, student_subject_id):
            return False, "This subject is not part of a verified enrollment request."

        _ensure_grade_correction_table(cursor)
        cursor.execute("""
            SELECT grade_id, final_grade, is_released
            FROM grades
            WHERE student_subject_id = ?
        """, (student_subject_id,))
        existing = cursor.fetchone()

        if existing is None or not existing[2]:
            return False, "Only an already released grade can use the correction workflow."

        previous_grade = str(existing[1]).strip().upper()
        if previous_grade == "5.00":
            return False, "A released grade of 5.00 is final and cannot be corrected."
        if previous_grade == grade_value:
            return False, "The corrected grade is the same as the current grade."

        cursor.execute("""
            INSERT INTO grade_correction_history
            (grade_id, student_subject_id, previous_grade,
             corrected_grade, correction_reason, changed_by)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            existing[0], student_subject_id, previous_grade,
            grade_value, reason, registrar_user_id
        ))

        from DB_login import authorize_released_grade_correction
        authorize_released_grade_correction(connection)
        cursor.execute("""
            UPDATE grades
            SET final_grade = ?, encoded_by = ?,
                encoded_at = CURRENT_TIMESTAMP, is_released = 1
            WHERE student_subject_id = ? AND is_released = 1
        """, (grade_value, registrar_user_id, student_subject_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "The grade correction could not be completed. Please refresh and try again."

        connection.commit()
        return True, "Released grade corrected successfully. The previous value was recorded in the correction history."
    except Exception as error:
        connection.rollback()
        print("Error correcting released grade:", error)
        return False, str(error)
    finally:
        connection.close()


def get_grade_correction_history(student_subject_id, user_id=None):
    """Return correction history only to Admin or the assigned Registrar."""
    if user_id is None:
        return []
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_grade_correction_table(cursor)
        cursor.execute("""
            SELECT student_record_id, academic_period_id
            FROM student_subjects
            WHERE student_subject_id = ?
        """, (student_subject_id,))
        scope = cursor.fetchone()
        if not scope:
            return []
        permitted, _reason = registrar_can_access_student(
            cursor, user_id, scope[0], academic_period_id=scope[1]
        )
        if not permitted:
            return []
        cursor.execute("""
            SELECT
                h.previous_grade,
                h.corrected_grade,
                h.correction_reason,
                u.full_name,
                h.changed_at
            FROM grade_correction_history h
            JOIN users u ON u.user_id = h.changed_by
            WHERE h.student_subject_id = ?
            ORDER BY h.correction_id DESC
        """, (student_subject_id,))
        rows = cursor.fetchall()
        connection.commit()
        return rows
    except Exception as error:
        print("Error retrieving grade correction history:", error)
        return []
    finally:
        connection.close()


def is_registrar_account(registrar_user_id):
    """Check whether the supplied user ID belongs to a Registrar."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT 1 FROM users
            WHERE user_id = ? AND role IN (?, ?)
              AND COALESCE(account_status, 'Active') = 'Active'
        """, (registrar_user_id, "Registrar", "Admin"))
        return cursor.fetchone() is not None
    except Exception as error:
        print("Error validating Registrar account:", error)
        return False
    finally:
        connection.close()


def get_registrar_students(
    search_term="", academic_period_id=None, registrar_user_id=None
):
    """Return students in the requesting Admin/Registrar's authorized scope."""
    if academic_period_id is None or registrar_user_id is None:
        return []
    connection = connect_db()
    cursor = connection.cursor()
    try:
        query = """
            SELECT DISTINCT
                st.student_record_id,
                st.student_id,
                u.full_name,
                st.program,
                st.year_level,
                er.request_id
            FROM students st
            JOIN users u ON u.user_id = st.user_id
            JOIN enrollment_requests er
                ON er.student_record_id = st.student_record_id
               AND er.academic_period_id = ?
               AND er.status IN ('Grades Encoded', 'Grades Released')
            JOIN enrollments e
                ON e.student_record_id = st.student_record_id
               AND e.academic_period_id = er.academic_period_id
            WHERE u.role = 'Student'
        """
        parameters = [academic_period_id]
        term = str(search_term or "").strip()
        if term:
            pattern = "%" + term + "%"
            query += """
                AND (
                    st.student_id LIKE ?
                    OR u.full_name LIKE ?
                    OR st.program LIKE ?
                )
            """
            parameters.extend([pattern, pattern, pattern])
        query += " ORDER BY u.full_name COLLATE NOCASE"
        cursor.execute(query, parameters)
        rows = cursor.fetchall()
        visible = []
        for row in rows:
            permitted, _reason = registrar_can_access_student(
                cursor, registrar_user_id, row[0],
                request_id=row[5]
            )
            if permitted:
                visible.append(row[:5])
        return visible
    except Exception as error:
        print("Error retrieving Registrar student list:", error)
        return []
    finally:
        connection.close()


def get_registrar_academic_periods():
    """Return academic periods, newest first."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            ORDER BY academic_period_id DESC
        """)
        return cursor.fetchall()
    except Exception as error:
        print("Error retrieving academic periods:", error)
        return []
    finally:
        connection.close()
