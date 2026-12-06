"""EAF / Registration Form assessment and release workflow.

Fees are entered manually by authorized Registrar/Admin staff. Releasing an
assessment marks the matching enrollment as Enrolled in the same transaction.
"""

import sqlite3
from decimal import Decimal, InvalidOperation

from DB_login import connect_db, set_audit_actor
from BE_RegistrarAssignments import registrar_can_access_student
from BE_EnrollmentRequests import _ensure_request_tables
from BE_StudentSubjectApproval import _ensure_subject_approval_tables
from BE_ProgramChairSections import _ensure_section_tables


FEE_CATEGORIES = (
    "Tuition Fee",
    "Laboratory Fee",
    "Miscellaneous Fee",
    "Others Fee",
)


def _ensure_eaf_tables(cursor):
    # Approval tables reference program_sections, so create that dependency first.
    _ensure_section_tables(cursor)
    _ensure_subject_approval_tables(cursor)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_assessments (
            assessment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            enrollment_id INTEGER NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'Draft'
                CHECK (status IN ('Draft', 'Released')),
            upon_enrollment REAL NOT NULL DEFAULT 0,
            balance_payable REAL NOT NULL DEFAULT 0,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            released_by INTEGER,
            released_at TEXT,
            FOREIGN KEY (enrollment_id) REFERENCES enrollments(enrollment_id)
                ON DELETE CASCADE,
            FOREIGN KEY (created_by) REFERENCES users(user_id),
            FOREIGN KEY (released_by) REFERENCES users(user_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_assessment_items (
            item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            assessment_id INTEGER NOT NULL,
            fee_category TEXT NOT NULL,
            description TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount >= 0),
            display_order INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (assessment_id)
                REFERENCES enrollment_assessments(assessment_id)
                ON DELETE CASCADE
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_enrollments_status
        ON enrollments(status, academic_period_id)
    """)


def _authorized_registrar(cursor, user_id):
    cursor.execute(
        "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?", (user_id,)
    )
    row = cursor.fetchone()
    return bool(row and row[0] in ("Admin", "Registrar") and row[1] == "Active")


def _program_chair_can_view_enrollment(cursor, user_id, student_record_id):
    """Allow read-only EAF viewing only inside the Chair's assigned program."""
    cursor.execute("""
        SELECT p.program_code
        FROM program_chairs pc
        JOIN programs p ON p.program_id = pc.program_id
        JOIN users u ON u.user_id = pc.user_id
        WHERE pc.user_id = ? AND u.role = 'Program Chair'
          AND COALESCE(u.account_status, 'Active') = 'Active'
    """, (user_id,))
    assignment = cursor.fetchone()
    if not assignment:
        return False, "Access denied. Program Chair account not found."
    cursor.execute("""
        SELECT st.program
        FROM students st
        WHERE st.student_record_id = ?
    """, (student_record_id,))
    student = cursor.fetchone()
    if not student:
        return False, "Student record not found."
    if (
        str(student[0] or "").replace(" ", "").strip().casefold()
        != str(assignment[0] or "").replace(" ", "").strip().casefold()
    ):
        return False, "Access denied. Student is outside your assigned program."
    return True, ""


def _money(value, field_name):
    try:
        amount = Decimal(str(value).strip() or "0")
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a valid amount.")
    if not amount.is_finite():
        raise ValueError(f"{field_name} must be a finite amount.")
    if amount < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    try:
        return amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(
            f"{field_name} is too large to process. Enter a smaller amount."
        )


def get_registrar_eaf_queue(user_id):
    """Return only EAF work routed to the Registrar's assigned slot."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        if not _authorized_registrar(cursor, user_id):
            return False, "Access denied. Registrar/Admin access is required."
        cursor.execute("""
            SELECT e.enrollment_id, st.student_id, u.full_name,
                   st.program, st.year_level, ap.school_year, ap.semester,
                   e.status, COALESCE(ea.status, 'Not Started') AS eaf_status,
                   e.student_record_id, e.academic_period_id
            FROM enrollments e
            JOIN students st ON st.student_record_id = e.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = e.academic_period_id
            LEFT JOIN enrollment_assessments ea
                ON ea.enrollment_id = e.enrollment_id
            JOIN enrollment_subject_approvals esa
              ON esa.enrollment_id = e.enrollment_id
             AND esa.status = 'Submitted'
            WHERE e.status = 'For Assessment'
              AND EXISTS (
                  SELECT 1
                  FROM enrollment_subject_approval_items esai
                  JOIN student_subjects ss
                    ON ss.student_subject_id = esai.student_subject_id
                  WHERE esai.approval_id = esa.approval_id
                    AND esai.decision = 'Accepted'
                    AND UPPER(COALESCE(ss.status, 'For Assessment')) <> 'DROP'
              )
            ORDER BY e.created_at, e.enrollment_id
        """)
        rows = cursor.fetchall()
        visible = []
        for row in rows:
            allowed, _reason = registrar_can_access_student(
                cursor, user_id, row[9], academic_period_id=row[10]
            )
            if allowed:
                visible.append(row[:9])
        connection.commit()
        return True, visible
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_registrar_recent_released_eafs(user_id, limit=10):
    """Return recent released EAFs within the caller's assigned program and slot."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        if not _authorized_registrar(cursor, user_id):
            return False, "Access denied. Registrar/Admin access is required."
        cursor.execute("""
            SELECT e.enrollment_id, st.student_id, u.full_name,
                   st.program, st.year_level, ap.school_year, ap.semester,
                   e.status, ea.status AS eaf_status, ea.released_at,
                   e.student_record_id, e.academic_period_id
            FROM enrollment_assessments ea
            JOIN enrollments e ON e.enrollment_id = ea.enrollment_id
            JOIN students st ON st.student_record_id = e.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = e.academic_period_id
            WHERE ea.status = 'Released' AND e.status = 'Enrolled'
            ORDER BY ea.released_at DESC, ea.assessment_id DESC
        """)
        rows = cursor.fetchall()
        visible = []
        for row in rows:
            allowed, _reason = registrar_can_access_student(
                cursor, user_id, row[10], academic_period_id=row[11]
            )
            if allowed:
                visible.append(row[:10])
        connection.commit()
        return True, visible[:max(1, min(int(limit), 10))]
    except (sqlite3.Error, TypeError, ValueError) as error:
        connection.rollback()
        return False, f"Unable to load recent released EAFs: {error}"
    finally:
        connection.close()


def get_eaf_details(user_id, enrollment_id):
    """Return EAF details only for Admin or the assigned Registrar slot."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        cursor.execute(
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?", (user_id,)
        )
        role_row = cursor.fetchone()
        if (
            not role_row
            or role_row[0] not in ("Admin", "Registrar", "Program Chair")
            or role_row[1] != "Active"
        ):
            return False, "Access denied."
        cursor.execute("""
            SELECT e.enrollment_id, e.student_record_id, st.student_id,
                   u.full_name, st.program, st.year_level, ap.school_year,
                   ap.semester, e.status, p.program_name,
                   ea.assessment_id, ea.status, ea.upon_enrollment,
                   ea.balance_payable, ea.released_at, e.academic_period_id
            FROM enrollments e
            JOIN students st ON st.student_record_id = e.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = e.academic_period_id
            LEFT JOIN programs p
                ON UPPER(REPLACE(p.program_code, ' ', '')) =
                   UPPER(REPLACE(st.program, ' ', ''))
            LEFT JOIN enrollment_assessments ea
                ON ea.enrollment_id = e.enrollment_id
            WHERE e.enrollment_id = ?
        """, (enrollment_id,))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record not found."
        if role_row[0] == "Program Chair":
            allowed, reason = _program_chair_can_view_enrollment(
                cursor, user_id, enrollment[1]
            )
        else:
            allowed, reason = registrar_can_access_student(
                cursor, user_id, enrollment[1],
                academic_period_id=enrollment[15]
            )
        if not allowed:
            return False, reason

        cursor.execute("""
            SELECT ss.student_subject_id, sub.subject_code,
                   sub.subject_title, sub.units,
                   COALESCE(ss.instructor_name, 'To be announced')
            FROM student_subjects ss
            JOIN curriculum_subjects cs
                ON cs.curriculum_subject_id = ss.curriculum_subject_id
            JOIN subjects sub ON sub.subject_id = cs.subject_id
            LEFT JOIN enrollment_subject_approvals esa
              ON esa.enrollment_id = ?
            LEFT JOIN enrollment_subject_approval_items esai
              ON esai.approval_id = esa.approval_id
             AND esai.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
              AND UPPER(COALESCE(ss.status, 'Enrolled')) != 'DROP'
              AND (esa.approval_id IS NULL OR (
                  esa.status = 'Submitted' AND esai.decision = 'Accepted'
              ))
            ORDER BY cs.display_order, sub.subject_code
        """, (enrollment_id, enrollment[1], enrollment[15]))
        subjects = cursor.fetchall()

        cursor.execute("""
            SELECT section_name FROM enrollment_subject_approvals
            WHERE enrollment_id = ?
        """, (enrollment_id,))
        section_row = cursor.fetchone()
        section_name = section_row[0] if section_row else None
        if not section_name:
            cursor.execute("""
                SELECT ps.section_name
                FROM student_section_assignments asa
                JOIN program_sections ps ON ps.section_id = asa.section_id
                WHERE asa.student_record_id = ? AND asa.academic_period_id = ?
                LIMIT 1
            """, (enrollment[1], enrollment[15]))
            section_row = cursor.fetchone()
            section_name = section_row[0] if section_row else "Not Assigned"

        items = []
        if enrollment[10]:
            cursor.execute("""
                SELECT item_id, fee_category, description, amount
                FROM enrollment_assessment_items
                WHERE assessment_id = ?
                ORDER BY display_order, item_id
            """, (enrollment[10],))
            items = cursor.fetchall()

        total = sum(
            (Decimal(str(item[3])) for item in items),
            Decimal("0")
        )
        connection.commit()
        return True, {
            "enrollment": enrollment[:15],
            "subjects": subjects,
            "section_name": section_name,
            "fee_items": items,
            "total_assessment": total.quantize(Decimal("0.01")),
            "eaf_number": (
                f"MPC-EAF-{enrollment[10]:06d}"
                if enrollment[10] else "Assigned on save"
            ),
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def save_eaf_draft(user_id, enrollment_id, fee_items, upon_enrollment=0):
    """Create or update a manual fee assessment while it is still a Draft."""
    prepared = []
    try:
        for index, item in enumerate(fee_items or []):
            category = str(item.get("category", "")).strip()
            description = str(item.get("description", "")).strip()
            if category not in FEE_CATEGORIES:
                raise ValueError("Choose a valid fee category for every item.")
            if not description:
                description = category
            amount = _money(item.get("amount", 0), "Fee amount")
            prepared.append((category, description, float(amount), index))
        upon = _money(upon_enrollment, "Upon Enrollment")
        total = sum(
            (Decimal(str(row[2])) for row in prepared),
            Decimal("0")
        )
        if upon > total:
            raise ValueError(
                "Upon Enrollment cannot exceed the total assessment amount."
            )
    except (ValueError, AttributeError) as error:
        return False, str(error)

    connection = connect_db()
    set_audit_actor(connection, user_id)
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        _ensure_request_tables(cursor)
        if not _authorized_registrar(cursor, user_id):
            return False, "Access denied."
        cursor.execute("""
            SELECT status, student_record_id, academic_period_id
            FROM enrollments WHERE enrollment_id = ?
        """, (enrollment_id,))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record not found."
        permitted, reason = registrar_can_access_student(
            cursor, user_id, enrollment[1], academic_period_id=enrollment[2]
        )
        if not permitted:
            return False, reason
        if enrollment[0] != "For Assessment":
            return False, "Only enrollments marked For Assessment can be edited."

        cursor.execute("""
            SELECT status FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
        """, (enrollment[1], enrollment[2]))
        linked_statuses = [row[0] for row in cursor.fetchall()]
        if not linked_statuses:
            return False, (
                "EAF processing is blocked because no linked enrollment request "
                "was found for this student and academic period."
            )
        # Request completion is finalized atomically during EAF release.
        # Saving a Draft must not require the request to have reached Grades Encoded.

        cursor.execute("""
            SELECT esa.approval_id
            FROM enrollment_subject_approvals esa
            WHERE esa.enrollment_id = ? AND esa.status = 'Submitted'
              AND EXISTS (
                  SELECT 1
                  FROM enrollment_subject_approval_items esai
                  JOIN student_subjects ss
                    ON ss.student_subject_id = esai.student_subject_id
                  WHERE esai.approval_id = esa.approval_id
                    AND esai.decision = 'Accepted'
                    AND UPPER(COALESCE(ss.status, 'For Assessment')) <> 'DROP'
              )
        """, (enrollment_id,))
        if not cursor.fetchone():
            return False, "Student subject approval is not complete or there are no accepted subjects. EAF processing is blocked."

        cursor.execute("""
            SELECT assessment_id, status
            FROM enrollment_assessments WHERE enrollment_id = ?
        """, (enrollment_id,))
        existing = cursor.fetchone()
        if existing and existing[1] == "Released":
            return False, "This EAF has already been released and is locked."

        if existing:
            assessment_id = existing[0]
            cursor.execute("""
                UPDATE enrollment_assessments
                SET upon_enrollment = ?, balance_payable = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE assessment_id = ? AND status = 'Draft'
            """, (float(upon), float(max(Decimal("0"), total - upon)), assessment_id))
            cursor.execute("""
                DELETE FROM enrollment_assessment_items
                WHERE assessment_id = ?
            """, (assessment_id,))
        else:
            cursor.execute("""
                INSERT INTO enrollment_assessments
                    (enrollment_id, upon_enrollment, balance_payable, created_by)
                VALUES (?, ?, ?, ?)
            """, (
                enrollment_id, float(upon),
                float(max(Decimal("0"), total - upon)),
                user_id
            ))
            assessment_id = cursor.lastrowid

        cursor.executemany("""
            INSERT INTO enrollment_assessment_items
                (assessment_id, fee_category, description, amount, display_order)
            VALUES (?, ?, ?, ?, ?)
        """, [
            (assessment_id, category, description, amount, order)
            for category, description, amount, order in prepared
        ])
        connection.commit()
        return True, {
            "assessment_id": assessment_id,
            "eaf_number": f"MPC-EAF-{assessment_id:06d}",
            "total_assessment": total.quantize(Decimal("0.01")),
            "upon_enrollment": upon,
            "balance_payable": max(Decimal("0"), total - upon).quantize(Decimal("0.01")),
            "status": "Draft",
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def release_eaf(user_id, enrollment_id):
    """Release the EAF and mark enrollment/previous grades released atomically."""
    connection = connect_db()
    set_audit_actor(connection, user_id)
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        _ensure_request_tables(cursor)
        if not _authorized_registrar(cursor, user_id):
            return False, "Access denied."
        cursor.execute("""
            SELECT e.student_record_id, e.academic_period_id, e.status,
                   ea.assessment_id, ea.status
            FROM enrollments e
            JOIN enrollment_assessments ea
                ON ea.enrollment_id = e.enrollment_id
            WHERE e.enrollment_id = ?
        """, (enrollment_id,))
        row = cursor.fetchone()
        if not row:
            return False, "Save the EAF assessment before releasing it."
        student_record_id, period_id, enrollment_status, assessment_id, eaf_status = row
        permitted, reason = registrar_can_access_student(
            cursor, user_id, student_record_id, academic_period_id=period_id
        )
        if not permitted:
            return False, reason
        if enrollment_status != "For Assessment" or eaf_status != "Draft":
            return False, "Only a saved Draft EAF for a For Assessment enrollment can be released."

        cursor.execute("""
            SELECT COUNT(*)
            FROM enrollment_subject_approvals esa
            JOIN enrollment_subject_approval_items esai
              ON esai.approval_id = esa.approval_id
            JOIN student_subjects ss
              ON ss.student_subject_id = esai.student_subject_id
            WHERE esa.enrollment_id = ? AND esa.status = 'Submitted'
              AND esai.decision = 'Accepted'
              AND UPPER(COALESCE(ss.status, 'For Assessment')) <> 'DROP'
        """, (enrollment_id,))
        if cursor.fetchone()[0] == 0:
            return False, "No student-approved subjects were found. EAF cannot be released."

        # EAF release is the final confirmation point. Complete the linked
        # request in this same transaction after checking the EAF is releasable.
        cursor.execute("""
            SELECT request_id, status
            FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
        """, (student_record_id, period_id))
        linked_requests = cursor.fetchall()
        if not linked_requests:
            return False, (
                "Enrollment cannot be finalized because its linked enrollment "
                "request could not be found."
            )
        if any(status in ("Rejected", "Abandoned") for _request_id, status in linked_requests):
            return False, (
                "Enrollment cannot be finalized because the linked enrollment "
                "request is Rejected or Abandoned."
            )
        if any(
            status not in ("Subjects Assigned", "Grades Encoded")
            for _request_id, status in linked_requests
        ):
            return False, (
                "The linked enrollment request must be Subjects Assigned or "
                "Grades Encoded before EAF release."
            )
        cursor.execute("""
            SELECT COUNT(*) FROM enrollment_assessment_items
            WHERE assessment_id = ?
        """, (assessment_id,))
        if cursor.fetchone()[0] == 0:
            return False, "Add at least one valid EAF fee item before releasing the assessment."

        cursor.execute("""
            UPDATE enrollment_assessments
            SET status = 'Released', released_by = ?,
                released_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE assessment_id = ? AND status = 'Draft'
        """, (user_id, assessment_id))
        if cursor.rowcount != 1:
            raise sqlite3.Error("EAF release could not be confirmed.")

        cursor.execute("""
            UPDATE enrollments SET status = 'Enrolled'
            WHERE enrollment_id = ? AND status = 'For Assessment'
        """, (enrollment_id,))
        if cursor.rowcount != 1:
            raise sqlite3.Error("Enrollment status could not be updated.")

        # Preserve the required grade-encoding stage even when the EAF
        # release action completes the workflow in one atomic transaction.
        for request_id, request_status in linked_requests:
            if request_status == "Subjects Assigned":
                cursor.execute("""
                    UPDATE enrollment_requests
                    SET status = 'Grades Encoded'
                    WHERE request_id = ? AND status = 'Subjects Assigned'
                """, (request_id,))
                if cursor.rowcount != 1:
                    raise sqlite3.Error(
                        "Linked enrollment request could not enter Grades Encoded."
                    )

        cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Grades Released'
            WHERE student_record_id = ? AND academic_period_id = ?
              AND status = 'Grades Encoded'
        """, (student_record_id, period_id))
        if cursor.rowcount != len(linked_requests):
            raise sqlite3.Error("Linked enrollment request could not be marked as completed.")
        cursor.execute("""
            UPDATE enrollment_request_subjects
            SET previous_grade_released = 1
            WHERE request_id IN (
                SELECT request_id FROM enrollment_requests
                WHERE student_record_id = ? AND academic_period_id = ?
                  AND status = 'Grades Released'
            )
              AND previous_grade IS NOT NULL
        """, (student_record_id, period_id))

        # Apply the selected classification only after EAF release succeeds.
        cursor.execute("""
            SELECT student_classification
            FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
            ORDER BY request_id DESC LIMIT 1
        """, (student_record_id, period_id))
        selected_classification = cursor.fetchone()
        if selected_classification and selected_classification[0] in (
            "1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"
        ):
            cursor.execute("""
                UPDATE students SET year_level = ?
                WHERE student_record_id = ?
            """, (selected_classification[0], student_record_id))
            if cursor.rowcount != 1:
                raise sqlite3.Error(
                    "Student classification could not be updated after EAF release."
                )
        connection.commit()
        return True, {
            "status": "Enrolled",
            "eaf_number": f"MPC-EAF-{assessment_id:06d}",
            "message": "EAF released. Enrollment is now Enrolled.",
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_student_recent_released_eafs(user_id, limit=5):
    """Return a student's latest released EAF summaries, newest first."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        cursor.execute("""
            SELECT st.student_record_id, COALESCE(u.account_status, 'Active')
            FROM students st JOIN users u ON u.user_id = st.user_id
            WHERE st.user_id = ? AND u.role = 'Student'
        """, (user_id,))
        student = cursor.fetchone()
        if not student:
            return False, "Student record not found."
        if student[1] != "Active":
            return False, "Access denied. Student account is inactive."
        cursor.execute("""
            SELECT e.enrollment_id, ea.assessment_id, ap.school_year,
                   ap.semester, ea.released_at
            FROM enrollments e
            JOIN enrollment_assessments ea ON ea.enrollment_id = e.enrollment_id
            JOIN academic_periods ap ON ap.academic_period_id = e.academic_period_id
            WHERE e.student_record_id = ? AND ea.status = 'Released'
              AND e.status = 'Enrolled'
            ORDER BY ea.released_at DESC, ea.assessment_id DESC
            LIMIT ?
        """, (student[0], max(1, min(int(limit), 10))))
        rows = cursor.fetchall()
        connection.commit()
        return True, rows
    except (sqlite3.Error, TypeError, ValueError) as error:
        connection.rollback()
        return False, f"Unable to load recent released EAFs: {error}"
    finally:
        connection.close()


def get_student_released_eaf(user_id, enrollment_id=None):
    """Return one released EAF for this student, optionally by enrollment ID."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_eaf_tables(cursor)
        cursor.execute("""
            SELECT st.student_record_id, COALESCE(u.account_status, 'Active')
            FROM students st JOIN users u ON u.user_id = st.user_id
            WHERE st.user_id = ? AND u.role = 'Student'
        """, (user_id,))
        student = cursor.fetchone()
        if not student:
            return False, "Student record not found."
        if student[1] != "Active":
            return False, "Access denied. Student account is inactive."
        if enrollment_id is None:
            cursor.execute("""
                SELECT e.enrollment_id
                FROM enrollments e
                JOIN enrollment_assessments ea
                    ON ea.enrollment_id = e.enrollment_id
                WHERE e.student_record_id = ? AND ea.status = 'Released'
                  AND e.status = 'Enrolled'
                ORDER BY ea.released_at DESC, ea.assessment_id DESC LIMIT 1
            """, (student[0],))
        else:
            cursor.execute("""
                SELECT e.enrollment_id
                FROM enrollments e
                JOIN enrollment_assessments ea
                    ON ea.enrollment_id = e.enrollment_id
                WHERE e.student_record_id = ? AND e.enrollment_id = ?
                  AND ea.status = 'Released' AND e.status = 'Enrolled'
            """, (student[0], enrollment_id))
        enrollment = cursor.fetchone()
        if not enrollment:
            connection.commit()
            return True, None
        enrollment_id = enrollment[0]
        cursor.execute("""
            SELECT e.enrollment_id, st.student_id, u.full_name, st.program,
                   st.year_level, ap.school_year, ap.semester, e.status,
                   p.program_name, ea.assessment_id, ea.upon_enrollment,
                   ea.balance_payable, ea.released_at
            FROM enrollments e
            JOIN students st ON st.student_record_id = e.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap ON ap.academic_period_id = e.academic_period_id
            LEFT JOIN programs p
                ON UPPER(REPLACE(p.program_code, ' ', '')) =
                   UPPER(REPLACE(st.program, ' ', ''))
            JOIN enrollment_assessments ea ON ea.enrollment_id = e.enrollment_id
            WHERE e.enrollment_id = ?
        """, (enrollment_id,))
        enrollment_data = cursor.fetchone()
        cursor.execute("""
            SELECT sub.subject_code, sub.subject_title, sub.units,
                   COALESCE(ss.instructor_name, 'To be announced')
            FROM student_subjects ss
            JOIN curriculum_subjects cs ON cs.curriculum_subject_id = ss.curriculum_subject_id
            JOIN subjects sub ON sub.subject_id = cs.subject_id
            LEFT JOIN enrollment_subject_approvals esa
              ON esa.enrollment_id = ?
            LEFT JOIN enrollment_subject_approval_items esai
              ON esai.approval_id = esa.approval_id
             AND esai.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ? AND ss.academic_period_id = (
                SELECT academic_period_id FROM enrollments WHERE enrollment_id = ?
            )
              AND UPPER(COALESCE(ss.status, 'Enrolled')) != 'DROP'
              AND (esa.approval_id IS NULL OR (
                  esa.status = 'Submitted' AND esai.decision = 'Accepted'
              ))
            ORDER BY cs.display_order, sub.subject_code
        """, (enrollment_id, student[0], enrollment_id))
        subjects = cursor.fetchall()
        cursor.execute("""
            SELECT section_name FROM enrollment_subject_approvals
            WHERE enrollment_id = ?
        """, (enrollment_id,))
        section_row = cursor.fetchone()
        section_name = section_row[0] if section_row else None
        if not section_name:
            cursor.execute("""
                SELECT ps.section_name
                FROM student_section_assignments asa
                JOIN program_sections ps ON ps.section_id = asa.section_id
                WHERE asa.student_record_id = ? AND asa.academic_period_id = (
                    SELECT academic_period_id FROM enrollments WHERE enrollment_id = ?
                )
                LIMIT 1
            """, (student[0], enrollment_id))
            section_row = cursor.fetchone()
            section_name = section_row[0] if section_row else "Not Assigned"
        cursor.execute("""
            SELECT fee_category, description, amount
            FROM enrollment_assessment_items
            WHERE assessment_id = (SELECT assessment_id FROM enrollment_assessments
                                   WHERE enrollment_id = ?)
            ORDER BY display_order, item_id
        """, (enrollment_id,))
        items = cursor.fetchall()
        connection.commit()
        return True, {
            "enrollment": enrollment_data,
            "eaf_number": f"MPC-EAF-{enrollment_data[9]:06d}",
            "subjects": subjects,
            "section_name": section_name,
            "fee_items": items,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()
