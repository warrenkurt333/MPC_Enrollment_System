import json
import sqlite3

from DB_login import connect_db
from BE_RegistrarAssignments import normalize_program_code
from BE_Curriculum import normalize_curriculum_year_level
from BE_ProgramChair import prepare_subject_selection
from BE_EnrollmentRequests import _ensure_request_tables


def _chair_assignment(cursor, chair_user_id):
    cursor.execute("""
        SELECT p.program_id, p.program_code
        FROM program_chairs pc
        JOIN programs p ON p.program_id = pc.program_id
        JOIN users u ON u.user_id = pc.user_id
        WHERE pc.user_id = ? AND u.role = 'Program Chair'
    """, (chair_user_id,))
    return cursor.fetchone()


def _ensure_assignment_audit_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS program_chair_assignment_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_record_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            changed_by INTEGER NOT NULL,
            action TEXT NOT NULL,
            subject_ids TEXT NOT NULL,
            warnings TEXT,
            override_reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)


def get_bulk_subject_assignment_candidates(
    chair_user_id, academic_period_id, year_level
):
    """Return only verified Regular students without an enrollment in this period."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        assignment = _chair_assignment(cursor, chair_user_id)
        if not assignment:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT s.student_record_id, s.student_id, u.full_name, s.year_level
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            JOIN enrollment_requests er
              ON er.request_id = (
                    SELECT MAX(er2.request_id)
                    FROM enrollment_requests er2
                    WHERE er2.student_record_id = s.student_record_id
                      AND er2.academic_period_id = ?
                 )
            WHERE u.role = 'Student'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
              AND LOWER(TRIM(er.status)) = 'program chair verified'
              AND LOWER(TRIM(COALESCE(er.student_type, ''))) = 'regular'
              AND LOWER(TRIM(s.year_level)) = LOWER(TRIM(?))
              AND NOT EXISTS (
                    SELECT 1 FROM enrollments e
                    WHERE e.student_record_id = s.student_record_id
                      AND e.academic_period_id = ?
              )
            ORDER BY u.full_name COLLATE NOCASE
        """, (
            academic_period_id, assignment[1], year_level, academic_period_id
        ))
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()


def bulk_assign_regular_students(
    chair_user_id,
    academic_period_id,
    year_level,
    student_record_ids,
    selected_curriculum_subject_ids,
    override_reason=""
):
    """Atomically assign one subject set to selected verified Regular students."""
    try:
        student_ids = [int(value) for value in (student_record_ids or [])]
        subject_ids = [int(value) for value in (selected_curriculum_subject_ids or [])]
        if not student_ids or not subject_ids:
            return False, "Select at least one Regular student and one subject."
        if len(student_ids) != len(set(student_ids)):
            return False, "Duplicate student selection detected."
        if len(subject_ids) != len(set(subject_ids)):
            return False, "Duplicate subject selection detected."
    except (TypeError, ValueError):
        return False, "Invalid student or subject selection."

    override_reason = str(override_reason or "").strip()
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        _ensure_assignment_audit_table(cursor)

        assignment = _chair_assignment(cursor, chair_user_id)
        if not assignment:
            return False, "Access denied. Program Chair account not found."
        program_id, program_code = assignment

        cursor.execute("""
            SELECT 1 FROM academic_periods WHERE academic_period_id = ?
        """, (academic_period_id,))
        if cursor.fetchone() is None:
            return False, "Selected academic period does not exist."

        cursor.execute("""
            SELECT academic_period_id, semester
            FROM academic_periods WHERE academic_period_id = ?
        """, (academic_period_id,))
        period = cursor.fetchone()
        semester = str(period[1] or "").strip().casefold()

        prepared = {}
        all_warnings = {}
        for student_record_id in student_ids:
            cursor.execute("""
                SELECT s.year_level, er.request_id, er.student_type, er.status
                FROM students s
                JOIN users u ON u.user_id = s.user_id
                JOIN enrollment_requests er
                  ON er.request_id = (
                        SELECT MAX(er2.request_id)
                        FROM enrollment_requests er2
                        WHERE er2.student_record_id = s.student_record_id
                          AND er2.academic_period_id = ?
                  )
                WHERE s.student_record_id = ?
                  AND u.role = 'Student'
                  AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                      UPPER(REPLACE(TRIM(?), ' ', ''))
            """, (academic_period_id, student_record_id, program_code))
            candidate = cursor.fetchone()
            if not candidate:
                return False, (
                    f"Student record {student_record_id} is not in your program "
                    "or has no request for this academic period."
                )
            if str(candidate[2] or "").strip().casefold() != "regular":
                return False, (
                    f"Student record {student_record_id} is not classified as Regular. "
                    "Irregular and Transferee students must use individual subject assignment."
                )
            if str(candidate[3] or "").strip() != "Program Chair Verified":
                return False, (
                    f"Student record {student_record_id} has not completed academic-history verification."
                )
            if str(candidate[0] or "").strip().casefold() != str(year_level or "").strip().casefold():
                return False, (
                    f"Student record {student_record_id} does not match the selected year level."
                )

            cursor.execute("""
                SELECT 1 FROM enrollments
                WHERE student_record_id = ? AND academic_period_id = ?
            """, (student_record_id, academic_period_id))
            if cursor.fetchone():
                return False, (
                    f"Student record {student_record_id} already has an enrollment for this period."
                )

            ok, result = prepare_subject_selection(
                chair_user_id, student_record_id, subject_ids
            )
            if not ok:
                return False, result
            prepared[student_record_id] = result

            warnings = []
            for subject in result["selected_subjects"]:
                for prerequisite in subject.get("prerequisite_status") or []:
                    if prerequisite.get("satisfied") is not True:
                        warnings.append(
                            f"{subject['subject_code']}: prerequisite not satisfied "
                            f"({prerequisite.get('prerequisite', 'unspecified')})"
                        )
                if normalize_curriculum_year_level(subject.get("year_level")).casefold() != normalize_curriculum_year_level(year_level).casefold():
                    warnings.append(
                        f"{subject['subject_code']}: curriculum year level differs from selected group"
                    )
                if str(subject.get("semester") or "").strip().casefold() != semester:
                    warnings.append(
                        f"{subject['subject_code']}: subject semester differs from selected academic period"
                    )
            all_warnings[student_record_id] = sorted(set(warnings))

        # All students are validated before any enrollment rows are written.
        saved = []
        for student_record_id in student_ids:
            result = prepared[student_record_id]
            cursor.execute("""
                INSERT INTO enrollments
                    (student_record_id, academic_period_id, status)
                VALUES (?, ?, 'For Assessment')
            """, (student_record_id, academic_period_id))
            enrollment_id = cursor.lastrowid

            for subject in result["selected_subjects"]:
                cursor.execute("""
                    SELECT 1 FROM student_subjects
                    WHERE student_record_id = ?
                      AND curriculum_subject_id = ?
                      AND academic_period_id = ?
                """, (
                    student_record_id,
                    subject["curriculum_subject_id"],
                    academic_period_id
                ))
                if cursor.fetchone():
                    raise ValueError(
                        f"{subject['subject_code']} is already assigned to student record {student_record_id}."
                    )
                cursor.execute("""
                    INSERT INTO student_subjects
                        (student_record_id, curriculum_subject_id, academic_period_id, status)
                    VALUES (?, ?, ?, 'For Assessment')
                """, (
                    student_record_id,
                    subject["curriculum_subject_id"],
                    academic_period_id
                ))

            cursor.execute("""
                UPDATE enrollment_requests
                SET status = 'Subjects Assigned'
                WHERE student_record_id = ?
                  AND academic_period_id = ?
                  AND status = 'Program Chair Verified'
            """, (student_record_id, academic_period_id))

            cursor.execute("""
                INSERT INTO program_chair_assignment_audit
                    (student_record_id, academic_period_id, changed_by,
                     action, subject_ids, warnings, override_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                student_record_id,
                academic_period_id,
                chair_user_id,
                "BULK SUBJECT ASSIGNMENT",
                json.dumps(subject_ids),
                json.dumps(all_warnings[student_record_id]),
                override_reason
            ))
            saved.append({
                "student_record_id": student_record_id,
                "enrollment_id": enrollment_id,
                "subject_count": len(result["selected_subjects"]),
                "total_units": result["total_units"],
                "warnings": all_warnings[student_record_id]
            })

        connection.commit()
        return True, {
            "students": saved,
            "student_count": len(saved),
            "warning_count": sum(bool(row["warnings"]) for row in saved)
        }
    except ValueError as error:
        connection.rollback()
        return False, str(error)
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()
