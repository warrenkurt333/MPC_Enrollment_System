"""Student subject approval workflow between Program Chair, student, and EAF."""

import sqlite3
from DB_login import connect_db, set_audit_actor


def _ensure_subject_approval_tables(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_subject_approvals (
            approval_id INTEGER PRIMARY KEY AUTOINCREMENT,
            enrollment_id INTEGER NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK (status IN ('Pending', 'Submitted')),
            sent_by INTEGER NOT NULL,
            sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            submitted_at TEXT,
            section_id INTEGER,
            section_name TEXT NOT NULL DEFAULT 'Not Assigned',
            FOREIGN KEY (enrollment_id)
                REFERENCES enrollments(enrollment_id) ON DELETE CASCADE,
            FOREIGN KEY (sent_by)
                REFERENCES users(user_id),
            FOREIGN KEY (section_id)
                REFERENCES program_sections(section_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_subject_approval_items (
            approval_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            approval_id INTEGER NOT NULL,
            student_subject_id INTEGER NOT NULL,
            curriculum_subject_id INTEGER NOT NULL,
            subject_code TEXT NOT NULL,
            subject_title TEXT NOT NULL,
            units REAL NOT NULL DEFAULT 0,
            decision TEXT NOT NULL DEFAULT 'Pending'
                CHECK (decision IN ('Pending', 'Accepted', 'Rejected')),
            UNIQUE (approval_id, student_subject_id),
            FOREIGN KEY (approval_id)
                REFERENCES enrollment_subject_approvals(approval_id)
                ON DELETE CASCADE,
            FOREIGN KEY (student_subject_id)
                REFERENCES student_subjects(student_subject_id),
            FOREIGN KEY (curriculum_subject_id)
                REFERENCES curriculum_subjects(curriculum_subject_id)
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_subject_approval_status
        ON enrollment_subject_approvals(status)
    """)


def get_enrollment_approval_status(chair_user_id, enrollment_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            SELECT p.program_id
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users u ON u.user_id = pc.user_id
            WHERE pc.user_id = ? AND u.role = 'Program Chair'
              AND COALESCE(u.account_status, 'Active') = 'Active'
        """, (chair_user_id,))
        chair = cursor.fetchone()
        if not chair:
            return False, "Access denied. Program Chair account not found."
        cursor.execute("""
            SELECT 1
            FROM enrollments e
            JOIN students s ON s.student_record_id = e.student_record_id
            JOIN programs p
              ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                 UPPER(REPLACE(TRIM(s.program), ' ', ''))
            WHERE e.enrollment_id = ? AND p.program_id = ?
        """, (enrollment_id, chair[0]))
        if not cursor.fetchone():
            return False, "Enrollment record is not in your assigned program."
        cursor.execute("""
            SELECT status, sent_at, submitted_at
            FROM enrollment_subject_approvals
            WHERE enrollment_id = ?
        """, (enrollment_id,))
        row = cursor.fetchone()
        connection.commit()
        return True, {
            "status": row[0] if row else "Not Sent",
            "sent_at": row[1] if row else None,
            "submitted_at": row[2] if row else None,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def send_enrollment_for_student_approval(chair_user_id, enrollment_id):
    """Snapshot current subjects/section and send them to the owning student."""
    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            SELECT p.program_id
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users u ON u.user_id = pc.user_id
            WHERE pc.user_id = ? AND u.role = 'Program Chair'
              AND COALESCE(u.account_status, 'Active') = 'Active'
        """, (chair_user_id,))
        chair = cursor.fetchone()
        if not chair:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT e.student_record_id, e.academic_period_id, e.status
            FROM enrollments e
            JOIN students s ON s.student_record_id = e.student_record_id
            JOIN programs p
              ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                 UPPER(REPLACE(TRIM(s.program), ' ', ''))
            WHERE e.enrollment_id = ? AND p.program_id = ?
        """, (enrollment_id, chair[0]))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record is not in your assigned program."
        student_record_id, period_id, enrollment_status = enrollment
        if str(enrollment_status or "").strip().casefold() != "for assessment":
            return False, "Only For Assessment enrollments can be sent for student approval."

        cursor.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type = 'table' AND name = 'enrollment_assessments'
        """)
        if cursor.fetchone():
            cursor.execute("""
                SELECT 1 FROM enrollment_assessments
                WHERE enrollment_id = ? LIMIT 1
            """, (enrollment_id,))
            if cursor.fetchone():
                return False, "An EAF assessment already exists. This enrollment cannot be sent again."

        cursor.execute("""
            SELECT asa.section_id, ps.section_name
            FROM student_section_assignments asa
            JOIN program_sections ps ON ps.section_id = asa.section_id
            WHERE asa.student_record_id = ? AND asa.academic_period_id = ?
            LIMIT 1
        """, (student_record_id, period_id))
        section = cursor.fetchone()
        section_id = section[0] if section else None
        section_name = section[1] if section else "Not Assigned"
        if section_id is None:
            return False, "Assign the student to a section before sending enrollment for approval."

        cursor.execute("""
            SELECT ss.student_subject_id, ss.curriculum_subject_id,
                   sub.subject_code, sub.subject_title, sub.units
            FROM student_subjects ss
            JOIN curriculum_subjects cs
              ON cs.curriculum_subject_id = ss.curriculum_subject_id
            JOIN subjects sub ON sub.subject_id = cs.subject_id
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
              AND UPPER(COALESCE(ss.status, 'For Assessment')) <> 'DROP'
            ORDER BY cs.display_order, sub.subject_code
        """, (student_record_id, period_id))
        subjects = cursor.fetchall()
        if not subjects:
            return False, "There are no eligible subjects to send for approval."

        cursor.execute("""
            SELECT approval_id, status
            FROM enrollment_subject_approvals
            WHERE enrollment_id = ?
        """, (enrollment_id,))
        existing = cursor.fetchone()
        if existing and existing[1] == "Submitted":
            return False, "The student has already submitted subject approval for this enrollment."

        if existing:
            approval_id = existing[0]
            cursor.execute("""
                DELETE FROM enrollment_subject_approval_items
                WHERE approval_id = ?
            """, (approval_id,))
            cursor.execute("""
                UPDATE enrollment_subject_approvals
                SET status = 'Pending', sent_by = ?, sent_at = CURRENT_TIMESTAMP,
                    submitted_at = NULL, section_id = ?, section_name = ?
                WHERE approval_id = ?
            """, (chair_user_id, section_id, section_name, approval_id))
        else:
            cursor.execute("""
                INSERT INTO enrollment_subject_approvals
                    (enrollment_id, sent_by, section_id, section_name)
                VALUES (?, ?, ?, ?)
            """, (enrollment_id, chair_user_id, section_id, section_name))
            approval_id = cursor.lastrowid

        cursor.executemany("""
            INSERT INTO enrollment_subject_approval_items (
                approval_id, student_subject_id, curriculum_subject_id,
                subject_code, subject_title, units, decision
            ) VALUES (?, ?, ?, ?, ?, ?, 'Pending')
        """, [
            (approval_id, row[0], row[1], row[2], row[3], row[4])
            for row in subjects
        ])
        connection.commit()
        return True, {
            "approval_id": approval_id,
            "subject_count": len(subjects),
            "section_name": section_name,
            "status": "Pending",
            "message": "Enrollment subjects sent to the student for approval.",
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_student_subject_approval(student_user_id):
    """Return the student's latest pending/submitted approval for a For Assessment enrollment."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            SELECT s.student_record_id, COALESCE(u.account_status, 'Active')
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.user_id = ? AND u.role = 'Student'
        """, (student_user_id,))
        student = cursor.fetchone()
        if not student:
            return False, "Student record not found."
        if student[1] != "Active":
            return False, "Access denied. This student account is not active."
        cursor.execute("""
            SELECT esa.approval_id, esa.enrollment_id, esa.status,
                   esa.sent_at, esa.submitted_at, esa.section_name,
                   ap.school_year, ap.semester
            FROM enrollment_subject_approvals esa
            JOIN enrollments e ON e.enrollment_id = esa.enrollment_id
            JOIN academic_periods ap
              ON ap.academic_period_id = e.academic_period_id
            WHERE e.student_record_id = ? AND e.status = 'For Assessment'
            ORDER BY esa.approval_id DESC LIMIT 1
        """, (student[0],))
        approval = cursor.fetchone()
        if not approval:
            connection.commit()
            return True, None
        cursor.execute("""
            SELECT approval_item_id, curriculum_subject_id, subject_code,
                   subject_title, units, decision
            FROM enrollment_subject_approval_items
            WHERE approval_id = ?
            ORDER BY approval_item_id
        """, (approval[0],))
        items = cursor.fetchall()
        connection.commit()
        return True, {
            "approval_id": approval[0],
            "enrollment_id": approval[1],
            "status": approval[2],
            "sent_at": approval[3],
            "submitted_at": approval[4],
            "section_name": approval[5] or "Not Assigned",
            "school_year": approval[6],
            "semester": approval[7],
            "items": items,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def submit_student_subject_approval(student_user_id, decisions):
    """Save one final Accept/Reject decision for every subject in the pending snapshot."""
    try:
        normalized = {
            int(item_id): str(decision).strip().title()
            for item_id, decision in dict(decisions or {}).items()
        }
    except (TypeError, ValueError, AttributeError):
        return False, "Invalid subject approval decisions."
    if not normalized or any(
        decision not in ("Accepted", "Rejected")
        for decision in normalized.values()
    ):
        return False, "Choose Accept or Reject for every assigned subject."

    connection = connect_db()
    set_audit_actor(connection, student_user_id)
    cursor = connection.cursor()
    try:
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            SELECT s.student_record_id, COALESCE(u.account_status, 'Active')
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.user_id = ? AND u.role = 'Student'
        """, (student_user_id,))
        student = cursor.fetchone()
        if not student:
            return False, "Student record not found."
        if student[1] != "Active":
            return False, "Access denied. This student account is not active."
        cursor.execute("""
            SELECT esa.approval_id
            FROM enrollment_subject_approvals esa
            JOIN enrollments e ON e.enrollment_id = esa.enrollment_id
            WHERE e.student_record_id = ? AND e.status = 'For Assessment'
              AND esa.status = 'Pending'
            ORDER BY esa.approval_id DESC LIMIT 1
        """, (student[0],))
        approval = cursor.fetchone()
        if not approval:
            return False, "There is no pending subject approval to submit."
        approval_id = approval[0]
        cursor.execute("""
            SELECT approval_item_id
            FROM enrollment_subject_approval_items
            WHERE approval_id = ?
        """, (approval_id,))
        expected_ids = {row[0] for row in cursor.fetchall()}
        if set(normalized) != expected_ids:
            return False, "Approval decisions do not match the current assigned subjects. Refresh and try again."
        accepted_count = sum(
            decision == "Accepted" for decision in normalized.values()
        )
        if accepted_count == 0:
            return False, "You must accept at least one subject before submitting. No EAF can be processed with zero accepted subjects."

        cursor.executemany("""
            UPDATE enrollment_subject_approval_items
            SET decision = ?
            WHERE approval_item_id = ? AND approval_id = ?
        """, [
            (decision, item_id, approval_id)
            for item_id, decision in normalized.items()
        ])
        cursor.execute("""
            UPDATE enrollment_subject_approvals
            SET status = 'Submitted', submitted_at = CURRENT_TIMESTAMP
            WHERE approval_id = ? AND status = 'Pending'
        """, (approval_id,))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, "The approval was already submitted. Refresh the Enrollment page."
        connection.commit()
        return True, {
            "accepted_count": accepted_count,
            "rejected_count": len(normalized) - accepted_count,
            "message": "Subject approval submitted. Accepted subjects are now forwarded for EAF processing.",
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()
