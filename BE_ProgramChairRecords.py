import sqlite3

from DB_login import connect_db, set_audit_actor
from BE_Curriculum import normalize_curriculum_year_level


def _chair_program(cursor, chair_user_id):
    cursor.execute("""
        SELECT p.program_id
        FROM program_chairs pc
        JOIN programs p ON p.program_id = pc.program_id
        JOIN users u ON u.user_id = pc.user_id
        WHERE pc.user_id = ? AND u.role = 'Program Chair'
          AND COALESCE(u.account_status, 'Active') = 'Active'
    """, (chair_user_id,))
    row = cursor.fetchone()
    return row[0] if row else None


def get_enrollment_section_options(chair_user_id, enrollment_id):
    from BE_StudentSubjectApproval import _ensure_subject_approval_tables
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_subject_approval_tables(cursor)
        program_id = _chair_program(cursor, chair_user_id)
        if program_id is None:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT e.student_record_id, e.academic_period_id, s.year_level
            FROM enrollments e
            JOIN students s ON s.student_record_id = e.student_record_id
            JOIN programs p ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                              UPPER(REPLACE(TRIM(s.program), ' ', ''))
            WHERE e.enrollment_id = ? AND p.program_id = ?
        """, (enrollment_id, program_id))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record is not in your assigned program."

        cursor.execute("""
            SELECT section_id, section_name, year_level
            FROM program_sections
            WHERE program_id = ? AND academic_period_id = ?
            ORDER BY section_name
        """, (program_id, enrollment[1]))
        student_year = normalize_curriculum_year_level(enrollment[2]).casefold()
        sections = [
            row for row in cursor.fetchall()
            if normalize_curriculum_year_level(row[2]).casefold() == student_year
        ]
        cursor.execute("""
            SELECT sec.section_id, sec.section_name
            FROM student_section_assignments asa
            JOIN program_sections sec ON sec.section_id = asa.section_id
            WHERE asa.student_record_id = ? AND asa.academic_period_id = ?
        """, (enrollment[0], enrollment[1]))
        current = cursor.fetchone()
        return True, {"sections": sections, "current": current}
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()


def update_enrollment_section(chair_user_id, enrollment_id, section_id, reason=""):
    from BE_StudentSubjectApproval import _ensure_subject_approval_tables
    reason = str(reason or "").strip()
    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_subject_approval_tables(cursor)
        program_id = _chair_program(cursor, chair_user_id)
        if program_id is None:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT e.student_record_id, e.academic_period_id, s.year_level
            FROM enrollments e
            JOIN students s ON s.student_record_id = e.student_record_id
            JOIN programs p ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                              UPPER(REPLACE(TRIM(s.program), ' ', ''))
            WHERE e.enrollment_id = ? AND p.program_id = ?
        """, (enrollment_id, program_id))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record is not in your assigned program."

        student_record_id, period_id, student_year_level = enrollment
        cursor.execute("""
            SELECT 1 FROM enrollment_subject_approvals
            WHERE enrollment_id = ? AND status IN ('Pending', 'Submitted')
        """, (enrollment_id,))
        if cursor.fetchone():
            return False, "This enrollment has been sent for student approval. Section changes are locked."
        cursor.execute("""
            SELECT section_name, year_level
            FROM program_sections
            WHERE section_id = ? AND program_id = ? AND academic_period_id = ?
        """, (section_id, program_id, period_id))
        new_section = cursor.fetchone()
        if not new_section:
            return False, "Selected section does not belong to your program and this academic period."
        if (
            normalize_curriculum_year_level(student_year_level).casefold()
            != normalize_curriculum_year_level(new_section[1]).casefold()
        ):
            return False, (
                "Student year level does not match the selected section. "
                "Choose a section for the student's current year level."
            )

        cursor.execute("""
            SELECT asa.assignment_id, asa.section_id, sec.section_name
            FROM student_section_assignments asa
            JOIN program_sections sec ON sec.section_id = asa.section_id
            WHERE asa.student_record_id = ? AND asa.academic_period_id = ?
        """, (student_record_id, period_id))
        old = cursor.fetchone()
        if old and int(old[1]) == int(section_id):
            return True, "Student is already assigned to this section."

        old_section_id = old[1] if old else None
        old_section_name = old[2] if old else "Not Assigned"
        if old:
            cursor.execute("""
                UPDATE student_section_assignments
                SET section_id = ?, assigned_at = CURRENT_TIMESTAMP
                WHERE assignment_id = ?
            """, (section_id, old[0]))
        else:
            cursor.execute("""
                INSERT INTO student_section_assignments
                    (section_id, student_record_id, academic_period_id)
                VALUES (?, ?, ?)
            """, (section_id, student_record_id, period_id))

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS program_chair_section_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                old_section_id INTEGER,
                old_section_name TEXT,
                new_section_id INTEGER NOT NULL,
                new_section_name TEXT NOT NULL,
                changed_by INTEGER NOT NULL,
                reason TEXT,
                changed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            INSERT INTO program_chair_section_audit (
                student_record_id, academic_period_id,
                old_section_id, old_section_name,
                new_section_id, new_section_name, changed_by, reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            student_record_id, period_id, old_section_id, old_section_name,
            section_id, new_section[0], chair_user_id, reason or None
        ))
        connection.commit()
        return True, f"Section updated to {new_section[0]} successfully. Change recorded in assignment history."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Unable to update section because an assignment already exists."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_enrollment_edit_options(chair_user_id, enrollment_id):
    """Return curriculum subjects, current assignments, and valid sections for an editable enrollment."""
    from BE_ProgramChair import get_curriculum_with_prerequisites

    connection = connect_db()
    cursor = connection.cursor()
    try:
        program_id = _chair_program(cursor, chair_user_id)
        if program_id is None:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT e.student_record_id, e.academic_period_id, e.status,
                   s.year_level, p.program_code
            FROM enrollments e
            JOIN students s ON s.student_record_id = e.student_record_id
            JOIN programs p
              ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                 UPPER(REPLACE(TRIM(s.program), ' ', ''))
            WHERE e.enrollment_id = ? AND p.program_id = ?
        """, (enrollment_id, program_id))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record is not in your assigned program."
        if str(enrollment[2] or "").strip().casefold() != "for assessment":
            return False, "Only enrollments with status 'For Assessment' can be edited. Enrolled records are locked."

        cursor.execute("""
            SELECT ss.curriculum_subject_id
            FROM student_subjects ss
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
              AND UPPER(COALESCE(ss.status, 'For Assessment')) <> 'DROP'
            ORDER BY ss.curriculum_subject_id
        """, (enrollment[0], enrollment[1]))
        current_subject_ids = [row[0] for row in cursor.fetchall()]

        cursor.execute("""
            SELECT sec.section_id, sec.section_name
            FROM student_section_assignments asa
            JOIN program_sections sec ON sec.section_id = asa.section_id
            WHERE asa.student_record_id = ? AND asa.academic_period_id = ?
        """, (enrollment[0], enrollment[1]))
        current_section = cursor.fetchone()

        cursor.execute("""
            SELECT section_id, section_name, year_level
            FROM program_sections
            WHERE program_id = ? AND academic_period_id = ?
            ORDER BY section_name
        """, (program_id, enrollment[1]))
        student_year = normalize_curriculum_year_level(enrollment[3]).casefold()
        sections = [
            row for row in cursor.fetchall()
            if normalize_curriculum_year_level(row[2]).casefold() == student_year
        ]

        connection.commit()
        curriculum_ok, curriculum = get_curriculum_with_prerequisites(
            chair_user_id, enrollment[0]
        )
        if not curriculum_ok:
            return False, curriculum
        return True, {
            "student_record_id": enrollment[0],
            "academic_period_id": enrollment[1],
            "student_year_level": enrollment[3],
            "program_code": enrollment[4],
            "current_subject_ids": current_subject_ids,
            "subjects": curriculum,
            "sections": sections,
            "current_section": current_section,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def update_enrollment_record(
    chair_user_id, enrollment_id, selected_curriculum_subject_ids,
    section_id=None, reason=""
):
    """Atomically update subjects and section for an editable For Assessment enrollment."""
    import json
    from BE_ProgramChair import prepare_subject_selection, get_curriculum_with_prerequisites
    from BE_ProgramChairRules import _subject_rule_violations, _ensure_assignment_audit_table
    from BE_Grades import _is_passing_grade
    from BE_StudentSubjectApproval import _ensure_subject_approval_tables

    try:
        selected_ids = [int(value) for value in (selected_curriculum_subject_ids or [])]
        if not selected_ids:
            return False, "An enrollment must retain at least one subject."
        if len(selected_ids) != len(set(selected_ids)):
            return False, "Duplicate subject selection detected."
        section_id = None if section_id in (None, "", "Not Assigned") else int(section_id)
    except (TypeError, ValueError):
        return False, "Invalid subject or section selection."

    reason = str(reason or "").strip()
    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        program_id = _chair_program(cursor, chair_user_id)
        if program_id is None:
            return False, "Access denied. Program Chair account not found."

        cursor.execute("""
            SELECT e.student_record_id, e.academic_period_id, e.status,
                   s.year_level, p.program_code
            FROM enrollments e
            JOIN students s ON s.student_record_id = e.student_record_id
            JOIN programs p
              ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                 UPPER(REPLACE(TRIM(s.program), ' ', ''))
            WHERE e.enrollment_id = ? AND p.program_id = ?
        """, (enrollment_id, program_id))
        enrollment = cursor.fetchone()
        if not enrollment:
            return False, "Enrollment record is not in your assigned program."

        student_record_id, period_id, status, student_year, program_code = enrollment
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            SELECT status FROM enrollment_subject_approvals
            WHERE enrollment_id = ?
        """, (enrollment_id,))
        approval_state = cursor.fetchone()
        if approval_state:
            return False, (
                "This enrollment has already been sent for student approval. "
                "Subject and section changes are locked."
            )
        if str(status or "").strip().casefold() != "for assessment":
            return False, "Only enrollments with status 'For Assessment' can be edited. Enrolled records are locked."

        # Do not modify a record after the Registrar has started an assessment.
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
                return False, "An EAF assessment already exists for this enrollment. Subject and section changes are locked."

        ok, prepared = prepare_subject_selection(
            chair_user_id, student_record_id, selected_ids
        )
        if not ok:
            return False, prepared

        curriculum_ok, curriculum = get_curriculum_with_prerequisites(
            chair_user_id, student_record_id
        )
        if not curriculum_ok:
            return False, curriculum
        selected_set = set(selected_ids)

        cursor.execute("""
            SELECT ss.student_subject_id, ss.curriculum_subject_id
            FROM student_subjects ss
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
              AND UPPER(COALESCE(ss.status, 'For Assessment')) <> 'DROP'
        """, (student_record_id, period_id))
        existing_rows = cursor.fetchall()
        existing_ids = {row[1] for row in existing_rows}
        if not existing_ids:
            return False, (
                "Assign at least one subject through Subject Assignment before editing this enrollment record."
            )

        cursor.execute("""
            SELECT 1
            FROM student_section_assignments
            WHERE student_record_id = ? AND academic_period_id = ?
            LIMIT 1
        """, (student_record_id, period_id))
        if cursor.fetchone() is None:
            return False, (
                "Assign the student to a section through Section Assignment before editing this enrollment record."
            )

        # Preserve grade history: any subject with a grade record is immutable here.
        cursor.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type = 'table' AND name = 'grades'
        """)
        has_grades = cursor.fetchone() is not None
        if has_grades and existing_rows:
            placeholders = ",".join("?" for _ in existing_rows)
            subject_row_ids = [row[0] for row in existing_rows]
            cursor.execute(
                f"SELECT 1 FROM grades WHERE student_subject_id IN ({placeholders}) LIMIT 1",
                subject_row_ids
            )
            if cursor.fetchone():
                return False, "This enrollment has grade records. Subject changes are locked to preserve academic history."

        # Validate the target section before making any writes.
        new_section = None
        if section_id is not None:
            cursor.execute("""
                SELECT section_name, year_level
                FROM program_sections
                WHERE section_id = ? AND program_id = ? AND academic_period_id = ?
            """, (section_id, program_id, period_id))
            new_section = cursor.fetchone()
            if not new_section:
                return False, "Selected section does not belong to your program and this academic period."
            if normalize_curriculum_year_level(student_year).casefold() != normalize_curriculum_year_level(new_section[1]).casefold():
                return False, "Student year level does not match the selected section."

        removed_ids = existing_ids - selected_set
        added_ids = selected_set - existing_ids
        added_subjects = [
            subject for subject in prepared["selected_subjects"]
            if subject["curriculum_subject_id"] in added_ids
        ]
        rule_violations = _subject_rule_violations(
            cursor, student_record_id, added_subjects, curriculum, selected_set
        )
        if rule_violations:
            return False, (
                "Subject assignment blocked. Resolve prerequisite/corequisite "
                "requirements first: " + "; ".join(rule_violations)
            )

        warnings = []
        cursor.execute("""
            SELECT semester FROM academic_periods
            WHERE academic_period_id = ?
        """, (period_id,))
        period_row = cursor.fetchone()
        period_semester = str(period_row[0] or "").strip().casefold() if period_row else ""
        for subject in prepared["selected_subjects"]:
            if normalize_curriculum_year_level(subject.get("year_level")).casefold() != normalize_curriculum_year_level(student_year).casefold():
                warnings.append(f"{subject['subject_code']}: curriculum year level differs from the student's current year level")
            if str(subject.get("semester") or "").strip().casefold() != period_semester:
                warnings.append(f"{subject['subject_code']}: subject semester differs from the enrollment academic period")
        warnings = sorted(set(warnings))
        if warnings and not reason:
            return False, (
                "Subject rule warnings were found (year level or semester). "
                "Enter a reason to document the override before saving."
            )

        # A released passing subject is completed and cannot be assigned again.
        if has_grades and added_ids:
            cursor.execute("""
                SELECT ss.curriculum_subject_id, g.final_grade
                FROM student_subjects ss
                JOIN grades g ON g.student_subject_id = ss.student_subject_id
                WHERE ss.student_record_id = ?
                  AND g.is_released = 1
                  AND UPPER(COALESCE(ss.status, '')) <> 'DROP'
            """, (student_record_id,))
            completed_ids = {
                row[0] for row in cursor.fetchall()
                if _is_passing_grade(row[1])
            }
            already_completed = sorted(added_ids & completed_ids)
            if already_completed:
                return False, (
                    "A subject with a released passing grade cannot be added again. "
                    f"Completed curriculum subject ID(s): {already_completed}"
                )
        # Do not silently reactivate subjects previously marked DROP by the Registrar.
        cursor.execute("""
            SELECT curriculum_subject_id FROM student_subjects
            WHERE student_record_id = ? AND academic_period_id = ?
              AND UPPER(COALESCE(status, '')) = 'DROP'
        """, (student_record_id, period_id))
        dropped_ids = {row[0] for row in cursor.fetchall()}
        if selected_set & dropped_ids:
            return False, "A subject previously marked DROP cannot be re-added through Enrollment Records. Please coordinate with the Registrar."

        if removed_ids:
            remove_placeholders = ",".join("?" for _ in removed_ids)
            cursor.execute(f"""
                DELETE FROM student_subjects
                WHERE student_record_id = ? AND academic_period_id = ?
                  AND curriculum_subject_id IN ({remove_placeholders})
                  AND UPPER(COALESCE(status, 'For Assessment')) <> 'DROP'
            """, (student_record_id, period_id, *sorted(removed_ids)))

        for subject_id in sorted(added_ids):
            cursor.execute("""
                INSERT INTO student_subjects
                    (student_record_id, curriculum_subject_id, academic_period_id, status)
                VALUES (?, ?, ?, 'For Assessment')
            """, (student_record_id, subject_id, period_id))

        cursor.execute("""
            SELECT assignment_id, section_id
            FROM student_section_assignments
            WHERE student_record_id = ? AND academic_period_id = ?
        """, (student_record_id, period_id))
        old_assignment = cursor.fetchone()
        old_section_id = old_assignment[1] if old_assignment else None
        old_section_name = "Not Assigned"
        if old_section_id is not None:
            cursor.execute("SELECT section_name FROM program_sections WHERE section_id = ?", (old_section_id,))
            old_name = cursor.fetchone()
            if old_name:
                old_section_name = old_name[0]

        if section_id is None:
            if old_assignment:
                cursor.execute(
                    "DELETE FROM student_section_assignments WHERE assignment_id = ?",
                    (old_assignment[0],)
                )
        elif old_section_id != section_id:
            if old_assignment:
                cursor.execute("""
                    UPDATE student_section_assignments
                    SET section_id = ?, assigned_at = CURRENT_TIMESTAMP
                    WHERE assignment_id = ?
                """, (section_id, old_assignment[0]))
            else:
                cursor.execute("""
                    INSERT INTO student_section_assignments
                        (section_id, student_record_id, academic_period_id)
                    VALUES (?, ?, ?)
                """, (section_id, student_record_id, period_id))

        _ensure_assignment_audit_table(cursor)
        if added_ids or removed_ids:
            cursor.execute("""
                INSERT INTO program_chair_assignment_audit
                    (student_record_id, academic_period_id, changed_by,
                     action, subject_ids, warnings, override_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                student_record_id, period_id, chair_user_id,
                "UPDATE ENROLLMENT SUBJECTS",
                json.dumps({"added": sorted(added_ids), "removed": sorted(removed_ids)}),
                json.dumps(warnings), reason or None
            ))

        if old_section_id != section_id:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS program_chair_section_audit (
                    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_record_id INTEGER NOT NULL,
                    academic_period_id INTEGER NOT NULL,
                    old_section_id INTEGER,
                    old_section_name TEXT,
                    new_section_id INTEGER,
                    new_section_name TEXT NOT NULL,
                    changed_by INTEGER NOT NULL,
                    reason TEXT,
                    changed_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                INSERT INTO program_chair_section_audit (
                    student_record_id, academic_period_id,
                    old_section_id, old_section_name,
                    new_section_id, new_section_name, changed_by, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                student_record_id, period_id, old_section_id, old_section_name,
                section_id if section_id is not None else 0,
                new_section[0] if new_section else "Not Assigned",
                chair_user_id, reason or None
            ))

        connection.commit()
        return True, {
            "added_count": len(added_ids),
            "removed_count": len(removed_ids),
            "section_name": new_section[0] if new_section else "Not Assigned",
            "warnings": warnings,
            "message": "Enrollment record updated successfully."
        }
    except sqlite3.IntegrityError as error:
        connection.rollback()
        return False, f"Unable to update enrollment record: {error}"
    except (sqlite3.Error, ValueError) as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()
