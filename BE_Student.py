import re
import sqlite3

from BE_Email import normalize_mpc_email

from DB_login import connect_db


PROGRAM_ALIASES = {
    "CPE": "BSCpE",
    "BSCPE": "BSCpE",
    "ECE": "BSECE",
    "BSECE": "BSECE",
}
ALLOWED_YEAR_LEVELS = {
    "1ST YEAR": "1st Year",
    "2ND YEAR": "2nd Year",
    "3RD YEAR": "3rd Year",
    "4TH YEAR": "4th Year",
    "IRREGULAR": "Irregular",
}


def _is_admin(cursor, admin_user_id):
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (admin_user_id,))
    row = cursor.fetchone()
    return bool(row and row[0] == "Admin" and row[1] == "Active")


def _validate_student_details(full_name, email, program, year_level):
    full_name = full_name.strip() if isinstance(full_name, str) else ""
    email = email.strip().lower() if isinstance(email, str) else ""
    program_key = program.strip().upper() if isinstance(program, str) else ""
    year_key = year_level.strip().upper() if isinstance(year_level, str) else ""

    if not full_name or not email or not program_key or not year_key:
        return False, "Please complete all required fields.", None

    email = normalize_mpc_email(email)
    if email is None:
        return False, "Please use an @mpc.edu.ph school email address.", None

    normalized_program = PROGRAM_ALIASES.get(program_key)
    if normalized_program is None:
        return False, "Only BSCpE and BSECE programs are allowed.", None

    normalized_year = ALLOWED_YEAR_LEVELS.get(year_key)
    if normalized_year is None:
        return False, "Select a valid year level or classification.", None

    return True, "", (full_name, email, normalized_program, normalized_year)


def get_all_students(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not _is_admin(cursor, admin_user_id):
            return []
        cursor.execute("""
            SELECT
                users.user_id,
                students.student_id,
                users.full_name,
                users.email,
                students.program,
                CASE WHEN UPPER(TRIM(students.year_level)) = 'TRANSFEREE' THEN 'Irregular' ELSE students.year_level END
            FROM students
            INNER JOIN users ON students.user_id = users.user_id
            WHERE users.role = 'Student'
            ORDER BY users.user_id DESC
            LIMIT 20
        """)
        return cursor.fetchall()

    except sqlite3.Error as error:
        print("Database Error:", error)
        return []

    finally:
        connection.close()


def search_students(admin_user_id, keyword):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not _is_admin(cursor, admin_user_id):
            return []
        cursor.execute("""
            SELECT
                users.user_id,
                students.student_id,
                users.full_name,
                users.email,
                students.program,
                CASE WHEN UPPER(TRIM(students.year_level)) = 'TRANSFEREE' THEN 'Irregular' ELSE students.year_level END
            FROM students
            INNER JOIN users ON students.user_id = users.user_id
            WHERE users.role = 'Student'
              AND (
                    students.student_id LIKE ?
                    OR users.full_name LIKE ?
                    OR users.email LIKE ?
              )
            ORDER BY users.user_id DESC
        """, (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"))
        return cursor.fetchall()

    except sqlite3.Error as error:
        print("Database Error:", error)
        return []

    finally:
        connection.close()


def update_student(admin_user_id, user_id, full_name, email, program, year_level):
    valid, message, normalized = _validate_student_details(
        full_name, email, program, year_level
    )
    if not valid:
        return False, message

    full_name, email, program, year_level = normalized
    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            UPDATE users
            SET full_name = ?, email = ?
            WHERE user_id = ? AND role = 'Student'
        """, (full_name, email, user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Student account not found."

        cursor.execute("""
            UPDATE students
            SET program = ?, year_level = ?
            WHERE user_id = ?
        """, (program, year_level, user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Student record not found."

        connection.commit()
        return True, "Student information updated successfully!"

    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Email already exists or conflicts with another record."

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()


def delete_student(admin_user_id, user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            SELECT student_record_id
            FROM students
            WHERE user_id = ?
        """, (user_id,))
        student = cursor.fetchone()
        if student:
            student_record_id = student[0]
            for table_name in (
                "enrollment_requests",
                "enrollments",
                "student_subjects",
                "student_documents",
            ):
                cursor.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                    (table_name,)
                )
                if cursor.fetchone() is None:
                    continue
                cursor.execute(
                    f"SELECT 1 FROM {table_name} "
                    "WHERE student_record_id = ? LIMIT 1",
                    (student_record_id,)
                )
                if cursor.fetchone():
                    connection.rollback()
                    return (
                        False,
                        "This student has document submissions, enrollment history, or transactions. "
                        "Deletion is blocked to preserve student records. Deactivate the account instead."
                    )

        cursor.execute("""
            DELETE FROM users
            WHERE user_id = ? AND role = 'Student'
        """, (user_id,))

        if cursor.rowcount == 0:
            connection.rollback()
            return False, "Student not found."

        connection.commit()
        return True, "Student deleted successfully!"

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()
