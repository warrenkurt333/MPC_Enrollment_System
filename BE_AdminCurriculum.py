"""Admin-only curriculum maintenance operations.

Read-only curriculum access remains in BE_Curriculum.py for student and
Program Chair workflows. Mutations in this module always verify the Admin
session on the server side.
"""

import sqlite3

from DB_login import connect_db, set_audit_actor


YEAR_LEVELS = ("1st Year", "2nd Year", "3rd Year", "4th Year")
SEMESTERS = ("First Semester", "Second Semester", "Mid-Year Term", "Summer")


def _admin_authorized(cursor, admin_user_id):
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (admin_user_id,))
    row = cursor.fetchone()
    return bool(row and row[0] == "Admin" and row[1] == "Active")


def _validate_subject_fields(
    subject_code, subject_title, units, year_level, semester, display_order,
    prerequisite=None, corequisite=None
):
    if not isinstance(subject_code, str) or not isinstance(subject_title, str):
        return False, "Subject code and title must be text.", None

    subject_code = subject_code.strip().upper()
    subject_title = subject_title.strip()
    if not subject_code or not subject_title:
        return False, "Subject code and title are required.", None

    if isinstance(units, bool) or isinstance(display_order, bool):
        return False, "Units and display order must be whole numbers.", None

    try:
        units = int(units)
        display_order = int(display_order)
    except (TypeError, ValueError):
        return False, "Units and display order must be whole numbers.", None

    if units <= 0:
        return False, "Units must be greater than zero.", None
    if display_order < 1:
        return False, "Display order must be at least 1.", None
    if prerequisite is not None and not isinstance(prerequisite, str):
        return False, "Prerequisite must be text.", None
    if corequisite is not None and not isinstance(corequisite, str):
        return False, "Corequisite must be text.", None
    if year_level not in YEAR_LEVELS:
        return False, "Select a valid curriculum year level.", None
    if semester not in SEMESTERS:
        return False, "Select a valid semester or term.", None

    return True, "", (
        subject_code,
        subject_title,
        units,
        year_level,
        semester,
        (display_order),
    )


def get_admin_programs(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            SELECT program_id, program_code, program_name
            FROM programs
            ORDER BY program_code
        """)
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Unable to load programs: {error}"
    finally:
        connection.close()


def get_admin_curriculum_subjects(admin_user_id, program_code):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            SELECT
                cs.curriculum_subject_id,
                s.subject_code,
                s.subject_title,
                s.units,
                cs.year_level,
                cs.semester,
                cs.prerequisite,
                cs.corequisite,
                cs.display_order
            FROM curriculum_subjects cs
            JOIN subjects s ON s.subject_id = cs.subject_id
            JOIN programs p ON p.program_id = cs.program_id
            WHERE UPPER(TRIM(p.program_code)) = UPPER(TRIM(?))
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
                    WHEN 'Summer' THEN 4
                    ELSE 5
                END,
                cs.display_order,
                s.subject_code
        """, (program_code,))
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Unable to load curriculum: {error}"
    finally:
        connection.close()


def add_admin_curriculum_subject(
    admin_user_id,
    program_code,
    subject_code,
    subject_title,
    units,
    year_level,
    semester,
    prerequisite=None,
    corequisite=None,
    display_order=1,
):
    valid, message, values = _validate_subject_fields(
        subject_code, subject_title, units, year_level, semester, display_order,
        prerequisite, corequisite
    )
    if not valid:
        return False, message

    subject_code, subject_title, units, year_level, semester, display_order = values
    prerequisite = (prerequisite or "").strip() or None
    corequisite = (corequisite or "").strip() or None

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."

        cursor.execute("""
            SELECT program_id FROM programs
            WHERE UPPER(TRIM(program_code)) = UPPER(TRIM(?))
        """, (program_code or "",))
        program = cursor.fetchone()
        if not program:
            return False, "Selected program does not exist."

        cursor.execute("""
            SELECT subject_id, subject_title, units
            FROM subjects
            WHERE UPPER(TRIM(subject_code)) = UPPER(TRIM(?))
        """, (subject_code,))
        existing_subject = cursor.fetchone()

        if existing_subject:
            subject_id, existing_title, existing_units = existing_subject
            if (
                existing_title.strip() != subject_title
                or int(existing_units) != units
            ):
                return False, (
                    "This subject code already exists with different details. "
                    "Edit the existing shared subject instead."
                )
        else:
            cursor.execute("""
                INSERT INTO subjects(subject_code, subject_title, units)
                VALUES (?, ?, ?)
            """, (subject_code, subject_title, units))
            subject_id = cursor.lastrowid

        cursor.execute("""
            SELECT 1
            FROM curriculum_subjects
            WHERE program_id = ?
              AND subject_id = ?
              AND year_level = ?
              AND semester = ?
        """, (program[0], subject_id, year_level, semester))
        if cursor.fetchone():
            connection.rollback()
            return False, "This subject is already in that curriculum year and term."

        cursor.execute("""
            INSERT INTO curriculum_subjects(
                program_id, subject_id, year_level, semester,
                prerequisite, corequisite, display_order
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            program[0], subject_id, year_level, semester,
            prerequisite, corequisite, display_order
        ))
        connection.commit()
        return True, "Curriculum subject added successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "A subject with this code or curriculum placement already exists."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to add curriculum subject: {error}"
    finally:
        connection.close()


def update_admin_curriculum_subject(
    admin_user_id,
    curriculum_subject_id,
    subject_code,
    subject_title,
    units,
    year_level,
    semester,
    prerequisite=None,
    corequisite=None,
    display_order=1,
):
    valid, message, values = _validate_subject_fields(
        subject_code, subject_title, units, year_level, semester, display_order,
        prerequisite, corequisite
    )
    if not valid:
        return False, message

    subject_code, subject_title, units, year_level, semester, display_order = values
    prerequisite = (prerequisite or "").strip() or None
    corequisite = (corequisite or "").strip() or None

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."

        cursor.execute("""
            SELECT cs.program_id, cs.subject_id
            FROM curriculum_subjects cs
            WHERE cs.curriculum_subject_id = ?
        """, (curriculum_subject_id,))
        mapping = cursor.fetchone()
        if not mapping:
            return False, "Curriculum subject not found."

        program_id, old_subject_id = mapping
        cursor.execute("""
            SELECT subject_id
            FROM subjects
            WHERE UPPER(TRIM(subject_code)) = UPPER(TRIM(?))
              AND subject_id <> ?
        """, (subject_code, old_subject_id))
        if cursor.fetchone():
            return False, "Another subject already uses this subject code."

        cursor.execute("""
            SELECT 1 FROM curriculum_subjects
            WHERE program_id = ?
              AND year_level = ?
              AND semester = ?
              AND curriculum_subject_id <> ?
              AND subject_id = ?
        """, (
            program_id, year_level, semester,
            curriculum_subject_id, old_subject_id
        ))
        if cursor.fetchone():
            return False, "This subject is already mapped to that year and term."

        cursor.execute("""
            UPDATE subjects
            SET subject_code = ?, subject_title = ?, units = ?
            WHERE subject_id = ?
        """, (subject_code, subject_title, units, old_subject_id))
        cursor.execute("""
            UPDATE curriculum_subjects
            SET year_level = ?, semester = ?, prerequisite = ?,
                corequisite = ?, display_order = ?
            WHERE curriculum_subject_id = ?
        """, (
            year_level, semester, prerequisite, corequisite,
            display_order, curriculum_subject_id
        ))
        connection.commit()
        return True, "Curriculum subject updated successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "The subject code or curriculum placement is already in use."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to update curriculum subject: {error}"
    finally:
        connection.close()


def delete_admin_curriculum_subject(admin_user_id, curriculum_subject_id):
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."

        cursor.execute("""
            SELECT subject_id
            FROM curriculum_subjects
            WHERE curriculum_subject_id = ?
        """, (curriculum_subject_id,))
        mapping = cursor.fetchone()
        if not mapping:
            return False, "Curriculum subject not found."
        subject_id = mapping[0]

        cursor.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type = 'table' AND name = 'student_subjects'
        """)
        if cursor.fetchone():
            cursor.execute("""
                SELECT 1 FROM student_subjects
                WHERE curriculum_subject_id = ?
                LIMIT 1
            """, (curriculum_subject_id,))
            if cursor.fetchone():
                return False, (
                    "This curriculum subject is already linked to student "
                    "enrollment records and cannot be deleted."
                )

        cursor.execute("""
            DELETE FROM curriculum_subjects
            WHERE curriculum_subject_id = ?
        """, (curriculum_subject_id,))

        cursor.execute("""
            SELECT 1 FROM curriculum_subjects
            WHERE subject_id = ?
            LIMIT 1
        """, (subject_id,))
        if cursor.fetchone() is None:
            cursor.execute("""
                DELETE FROM subjects
                WHERE subject_id = ?
            """, (subject_id,))

        connection.commit()
        return True, "Curriculum subject removed successfully."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to remove curriculum subject: {error}"
    finally:
        connection.close()



def add_admin_program(admin_user_id, program_code, program_name):
    """Create a program after validating the Admin session and unique code."""
    code = str(program_code or "").strip().upper()
    name = str(program_name or "").strip()
    if not code or not name:
        return False, "Program code and program name are required."
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute(
            "INSERT INTO programs (program_code, program_name) VALUES (?, ?)",
            (code, name)
        )
        connection.commit()
        return True, "Program created successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "A program with this code already exists."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to create program: {error}"
    finally:
        connection.close()


def update_admin_program(admin_user_id, program_id, program_code, program_name):
    """Update program details without silently changing student program links."""
    code = str(program_code or "").strip().upper()
    name = str(program_name or "").strip()
    if not code or not name:
        return False, "Program code and program name are required."
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute(
            "SELECT program_code FROM programs WHERE program_id = ?",
            (program_id,)
        )
        existing = cursor.fetchone()
        if not existing:
            return False, "Program not found."
        old_code = existing[0]
        if code != old_code:
            cursor.execute(
                "SELECT 1 FROM students WHERE UPPER(TRIM(program)) = UPPER(TRIM(?)) LIMIT 1",
                (old_code,)
            )
            if cursor.fetchone():
                return False, "Program code cannot be changed while student records use it."
        cursor.execute(
            "UPDATE programs SET program_code = ?, program_name = ? WHERE program_id = ?",
            (code, name, program_id)
        )
        connection.commit()
        return True, "Program updated successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Another program already uses this code."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to update program: {error}"
    finally:
        connection.close()


def delete_admin_program(admin_user_id, program_id):
    """Delete only unused programs; preserve every program referenced by records."""
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin_authorized(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute(
            "SELECT program_code FROM programs WHERE program_id = ?",
            (program_id,)
        )
        existing = cursor.fetchone()
        if not existing:
            return False, "Program not found."
        code = existing[0]
        checks = (
            ("curriculum_subjects", "program_id", program_id),
            ("program_chairs", "program_id", program_id),
            ("registrar_assignments", "program_id", program_id),
            ("program_sections", "program_id", program_id),
        )
        for table, column, value in checks:
            cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,)
            )
            if cursor.fetchone():
                cursor.execute(
                    f"SELECT 1 FROM {table} WHERE {column} = ? LIMIT 1",
                    (value,)
                )
                if cursor.fetchone():
                    return False, "This program is in use and cannot be deleted. Remove or reassign its linked records first."
        cursor.execute(
            "SELECT 1 FROM students WHERE UPPER(TRIM(program)) = UPPER(TRIM(?)) LIMIT 1",
            (code,)
        )
        if cursor.fetchone():
            return False, "This program has student records and cannot be deleted."
        cursor.execute("DELETE FROM programs WHERE program_id = ?", (program_id,))
        connection.commit()
        return True, "Program deleted successfully."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to delete program: {error}"
    finally:
        connection.close()
