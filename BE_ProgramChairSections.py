import sqlite3

from DB_login import connect_db, set_audit_actor
from BE_RegistrarAssignments import normalize_program_code
from BE_Curriculum import normalize_curriculum_year_level


def _ensure_section_tables(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS program_sections (
            section_id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            year_level TEXT NOT NULL,
            section_name TEXT NOT NULL,
            created_by INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(program_id, academic_period_id, year_level, section_name),
            FOREIGN KEY (program_id) REFERENCES programs(program_id),
            FOREIGN KEY (academic_period_id) REFERENCES academic_periods(academic_period_id),
            FOREIGN KEY (created_by) REFERENCES users(user_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_section_assignments (
            assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            section_id INTEGER NOT NULL,
            student_record_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            assigned_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_record_id, academic_period_id),
            FOREIGN KEY (section_id) REFERENCES program_sections(section_id) ON DELETE CASCADE,
            FOREIGN KEY (student_record_id) REFERENCES students(student_record_id) ON DELETE CASCADE,
            FOREIGN KEY (academic_period_id) REFERENCES academic_periods(academic_period_id)
        )
    """)


def _chair_program(cursor, chair_user_id):
    cursor.execute("""
        SELECT p.program_id, p.program_code
        FROM program_chairs pc
        JOIN programs p ON p.program_id = pc.program_id
        JOIN users u ON u.user_id = pc.user_id
        WHERE pc.user_id = ? AND u.role = 'Program Chair'
          AND COALESCE(u.account_status, 'Active') = 'Active'
    """, (chair_user_id,))
    return cursor.fetchone()


def get_section_setup_options(chair_user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."

        program_id, program_code = assignment
        cursor.execute("""
            SELECT year_level
            FROM curriculum_subjects
            WHERE program_id = ?
              AND LOWER(TRIM(year_level)) <> 'mid-year'
            GROUP BY year_level
            ORDER BY
                CASE LOWER(TRIM(year_level))
                    WHEN 'first year' THEN 1
                    WHEN '1st year' THEN 1
                    WHEN 'second year' THEN 2
                    WHEN '2nd year' THEN 2
                    WHEN 'third year' THEN 3
                    WHEN '3rd year' THEN 3
                    WHEN 'fourth year' THEN 4
                    WHEN '4th year' THEN 4
                    ELSE 99
                END,
                year_level
        """, (program_id,))
        year_levels = [row[0] for row in cursor.fetchall()]

        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            ORDER BY academic_period_id DESC
        """)
        periods = cursor.fetchall()
        return True, {
            "program_code": program_code,
            "year_levels": year_levels,
            "periods": periods
        }
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()


def create_program_section(chair_user_id, academic_period_id, year_level, section_number):
    year_level = (year_level or "").strip()
    section_number = str(section_number or "").strip()
    year_prefixes = {
        "first year": "1", "1st year": "1",
        "second year": "2", "2nd year": "2",
        "third year": "3", "3rd year": "3",
        "fourth year": "4", "4th year": "4",
    }
    year_prefix = year_prefixes.get(year_level.casefold())
    if not year_prefix:
        return False, "Only First Year through Fourth Year sections are supported."
    if not section_number.isdigit() or int(section_number) < 1:
        return False, "Enter a valid positive section number (e.g. 1)."
    section_name = f"{year_prefix}-{int(section_number)}"

    from BE_StudentSubjectApproval import _ensure_subject_approval_tables

    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        _ensure_subject_approval_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, _ = assignment

        cursor.execute("""
            SELECT 1 FROM academic_periods WHERE academic_period_id = ?
        """, (academic_period_id,))
        if cursor.fetchone() is None:
            return False, "Selected academic period does not exist."

        cursor.execute("""
            SELECT 1 FROM curriculum_subjects
            WHERE program_id = ?
              AND LOWER(TRIM(year_level)) = LOWER(TRIM(?))
              AND LOWER(TRIM(year_level)) <> 'mid-year'
            LIMIT 1
        """, (program_id, year_level))
        if cursor.fetchone() is None:
            return False, "Selected year level is not part of your assigned program's curriculum."

        cursor.execute("""
            INSERT INTO program_sections
                (program_id, academic_period_id, year_level, section_name, created_by)
            VALUES (?, ?, ?, ?, ?)
        """, (program_id, academic_period_id, year_level, section_name, chair_user_id))
        connection.commit()
        return True, "Section created successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "A section with this name already exists for that year level and academic period."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_program_sections(chair_user_id, academic_period_id=None):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, _ = assignment

        query = """
            SELECT
                sec.section_id, sec.section_name, sec.year_level,
                ap.school_year, ap.semester,
                COUNT(DISTINCT asa.student_record_id) AS student_count
            FROM program_sections sec
            JOIN academic_periods ap ON ap.academic_period_id = sec.academic_period_id
            LEFT JOIN student_section_assignments asa ON asa.section_id = sec.section_id
            WHERE sec.program_id = ?
        """
        params = [program_id]
        if academic_period_id is not None:
            query += " AND sec.academic_period_id = ?"
            params.append(academic_period_id)
        query += """
            GROUP BY sec.section_id
            ORDER BY
                ap.academic_period_id DESC,
                CASE LOWER(TRIM(sec.year_level))
                    WHEN 'first year' THEN 1 WHEN '1st year' THEN 1
                    WHEN 'second year' THEN 2 WHEN '2nd year' THEN 2
                    WHEN 'third year' THEN 3 WHEN '3rd year' THEN 3
                    WHEN 'fourth year' THEN 4 WHEN '4th year' THEN 4
                    ELSE 99
                END,
                CAST(SUBSTR(sec.section_name, INSTR(sec.section_name, '-') + 1) AS INTEGER)
        """
        cursor.execute(query, params)
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_section_students(chair_user_id, section_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, _ = assignment
        cursor.execute("""
            SELECT s.student_id, u.full_name, s.year_level, asa.assigned_at
            FROM program_sections sec
            JOIN student_section_assignments asa ON asa.section_id = sec.section_id
            JOIN students s ON s.student_record_id = asa.student_record_id
            JOIN users u ON u.user_id = s.user_id
            WHERE sec.section_id = ? AND sec.program_id = ?
            ORDER BY u.full_name COLLATE NOCASE
        """, (section_id, program_id))
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_section_eligible_students(chair_user_id, section_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, _ = assignment

        cursor.execute("""
            SELECT sec.academic_period_id, sec.year_level
            FROM program_sections sec
            WHERE sec.section_id = ? AND sec.program_id = ?
        """, (section_id, program_id))
        section = cursor.fetchone()
        if not section:
            return False, "Section not found in your assigned program."

        academic_period_id, section_year_level = section
        normalized_year = normalize_curriculum_year_level(section_year_level).casefold()
        year_aliases = {
            "1st year": ("1st year", "first year"),
            "2nd year": ("2nd year", "second year"),
            "3rd year": ("3rd year", "third year"),
            "4th year": ("4th year", "fourth year"),
        }
        matching_year_labels = year_aliases.get(normalized_year, (normalized_year,))
        placeholders = ", ".join("?" for _ in matching_year_labels)
        cursor.execute(f"""
            SELECT s.student_record_id, s.student_id, u.full_name, s.year_level
            FROM enrollment_requests er
            JOIN students s ON s.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = s.user_id
            LEFT JOIN student_section_assignments asa
                ON asa.student_record_id = s.student_record_id
               AND asa.academic_period_id = er.academic_period_id
            WHERE er.academic_period_id = ?
              AND LOWER(TRIM(COALESCE(er.status, ''))) = 'program chair verified'
              AND asa.assignment_id IS NULL
              AND (
                  EXISTS (
                      SELECT 1 FROM student_subjects ss
                      JOIN grades g ON g.student_subject_id = ss.student_subject_id
                      WHERE ss.student_record_id = s.student_record_id
                        AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                        AND g.is_released = 1 AND g.final_grade IS NOT NULL
                  )
                  OR EXISTS (
                      SELECT 1 FROM enrollment_requests prev_er
                      JOIN enrollment_request_subjects ers ON ers.request_id = prev_er.request_id
                      WHERE prev_er.student_record_id = s.student_record_id
                        AND COALESCE(ers.previous_grade_released, 0) = 1
                        AND ers.previous_grade IS NOT NULL
                  )
              )
              AND LOWER(TRIM(u.role)) = 'student'
              AND COALESCE(u.account_status, 'Active') = 'Active'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
              AND LOWER(TRIM(s.year_level)) IN ({placeholders})
            ORDER BY u.full_name COLLATE NOCASE
        """, (academic_period_id, assignment[1], *matching_year_labels))
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Database error: {error}"
    finally:
        connection.close()


def assign_student_to_section(chair_user_id, section_id, student_record_id):
    from BE_StudentSubjectApproval import _ensure_subject_approval_tables
    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        _ensure_subject_approval_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, program_code = assignment

        cursor.execute("""
            SELECT academic_period_id, year_level
            FROM program_sections
            WHERE section_id = ? AND program_id = ?
        """, (section_id, program_id))
        section = cursor.fetchone()
        if not section:
            return False, "Section not found in your assigned program."
        academic_period_id, section_year_level = section

        cursor.execute("""
            SELECT s.year_level
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            JOIN enrollment_requests er
              ON er.student_record_id = s.student_record_id
             AND er.academic_period_id = ?
            WHERE s.student_record_id = ?
              AND LOWER(TRIM(er.status)) = 'program chair verified'
              AND LOWER(TRIM(u.role)) = 'student'
              AND (
                  EXISTS (
                      SELECT 1 FROM student_subjects ss
                      JOIN grades g ON g.student_subject_id = ss.student_subject_id
                      WHERE ss.student_record_id = s.student_record_id
                        AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                        AND g.is_released = 1 AND g.final_grade IS NOT NULL
                  )
                  OR EXISTS (
                      SELECT 1 FROM enrollment_requests prev_er
                      JOIN enrollment_request_subjects ers ON ers.request_id = prev_er.request_id
                      WHERE prev_er.student_record_id = s.student_record_id
                        AND COALESCE(ers.previous_grade_released, 0) = 1
                        AND ers.previous_grade IS NOT NULL
                  )
              )
              AND COALESCE(u.account_status, 'Active') = 'Active'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
        """, (academic_period_id, student_record_id, program_code))
        student = cursor.fetchone()
        if student is None:
            return False, "Only students with a Program Chair verified enrollment request and at least one released grade in your program for this academic period can be assigned."

        cursor.execute("""
            SELECT 1
            FROM enrollments e
            JOIN enrollment_subject_approvals esa
              ON esa.enrollment_id = e.enrollment_id
            WHERE e.student_record_id = ? AND e.academic_period_id = ?
              AND esa.status IN ('Pending', 'Submitted')
            LIMIT 1
        """, (student_record_id, academic_period_id))
        if cursor.fetchone():
            return False, "This enrollment has been sent for student approval. Section changes are locked."

        if (
            normalize_curriculum_year_level(student[0]).casefold()
            != normalize_curriculum_year_level(section_year_level).casefold()
        ):
            return False, (
                "Student year level does not match this section. "
                "Choose a section for the student's current year level."
            )

        cursor.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (?, ?, ?)
        """, (section_id, student_record_id, academic_period_id))
        connection.commit()
        return True, "Student assigned to section successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "This student is already assigned to a section for this academic period."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()



def update_program_section(chair_user_id, section_id, section_number):
    """Rename a section within its existing year level and academic period."""
    section_number = str(section_number or "").strip()
    if not section_number.isdigit() or int(section_number) < 1:
        return False, "Enter a valid positive section number (e.g. 1)."

    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, _ = assignment

        cursor.execute("""
            SELECT academic_period_id, year_level
            FROM program_sections
            WHERE section_id = ? AND program_id = ?
        """, (section_id, program_id))
        section = cursor.fetchone()
        if not section:
            return False, "Section not found in your assigned program."

        year_prefixes = {
            "first year": "1", "1st year": "1",
            "second year": "2", "2nd year": "2",
            "third year": "3", "3rd year": "3",
            "fourth year": "4", "4th year": "4",
        }
        prefix = year_prefixes.get(str(section[1]).strip().casefold())
        if not prefix:
            return False, "This section has an unsupported year level."
        new_name = f"{prefix}-{int(section_number)}"

        cursor.execute("""
            UPDATE program_sections
            SET section_name = ?
            WHERE section_id = ? AND program_id = ?
        """, (new_name, section_id, program_id))
        connection.commit()
        return True, f"Section renamed to {new_name}."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "A section with this name already exists for that year level and academic period."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def delete_program_section(chair_user_id, section_id):
    """Delete only an empty section; assigned student records are never cascaded."""
    connection = connect_db()
    set_audit_actor(connection, chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_section_tables(cursor)
        assignment = _chair_program(cursor, chair_user_id)
        if not assignment:
            return False, "No program is assigned to this Program Chair."
        program_id, _ = assignment

        cursor.execute("""
            SELECT section_name
            FROM program_sections
            WHERE section_id = ? AND program_id = ?
        """, (section_id, program_id))
        section = cursor.fetchone()
        if not section:
            return False, "Section not found in your assigned program."

        cursor.execute("""
            SELECT COUNT(*)
            FROM student_section_assignments
            WHERE section_id = ?
        """, (section_id,))
        if int(cursor.fetchone()[0] or 0) > 0:
            return False, "This section has assigned students. Remove or reassign students before deleting it."

        cursor.execute("""
            DELETE FROM program_sections
            WHERE section_id = ? AND program_id = ?
        """, (section_id, program_id))
        connection.commit()
        return True, f"Section {section[0]} deleted successfully."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()
