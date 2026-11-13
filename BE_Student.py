
import sqlite3
from DB_login import connect_db


def get_all_students():

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                users.user_id,
                students.student_id,
                users.full_name,
                users.email,
                students.program,
                students.year_level

            FROM students

            INNER JOIN users
            ON students.user_id = users.user_id

            WHERE users.role = 'Student'

            ORDER BY users.full_name ASC
        """)

        students = cursor.fetchall()

        return students

    except sqlite3.Error as error:
        print("Database Error:", error)
        return []

    finally:
        connection.close()


def search_students(keyword):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                users.user_id,
                students.student_id,
                users.full_name,
                users.email,
                students.program,
                students.year_level

            FROM students

            INNER JOIN users
            ON students.user_id = users.user_id

            WHERE users.role = 'Student'
            AND (
                students.student_id LIKE ?
                OR users.full_name LIKE ?
            )

            ORDER BY users.full_name ASC
        """, (f"%{keyword}%", f"%{keyword}%"))

        return cursor.fetchall()

    except sqlite3.Error as error:
        print("Database Error:", error)
        return []

    finally:
        connection.close()
        
def update_student(user_id, full_name, email, program, year_level):

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE users
            SET full_name = ?, email = ?
            WHERE user_id = ? AND role = 'Student'
        """, (full_name, email, user_id))

        cursor.execute("""
            UPDATE students
            SET program = ?, year_level = ?
            WHERE user_id = ?
        """, (program, year_level, user_id))

        connection.commit()
        return True, "Student information updated successfully!"

    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Email already exists."

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()
        
def delete_student(user_id):

    connection = connect_db()
    cursor = connection.cursor()

    try:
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