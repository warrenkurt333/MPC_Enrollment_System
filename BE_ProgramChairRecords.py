import sqlite3

from DB_login import connect_db
from BE_Curriculum import normalize_curriculum_year_level


def _chair_program(cursor, chair_user_id):
    cursor.execute("""
        SELECT p.program_id
        FROM program_chairs pc
        JOIN programs p ON p.program_id = pc.program_id
        JOIN users u ON u.user_id = pc.user_id
        WHERE pc.user_id = ? AND u.role = 'Program Chair'
    """, (chair_user_id,))
    row = cursor.fetchone()
    return row[0] if row else None


def get_enrollment_section_options(chair_user_id, enrollment_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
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
    reason = str(reason or "").strip()
    connection = connect_db()
    cursor = connection.cursor()
    try:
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
