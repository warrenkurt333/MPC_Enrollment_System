
from DB_login import connect_db


def get_dashboard_counts():

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT COUNT(*)
            FROM students
        """)

        total_students = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(DISTINCT program)
            FROM students
        """)

        total_programs = cursor.fetchone()[0]
        
        cursor.execute("""
            SELECT LOWER(TRIM(year_level)), COUNT(*)
            FROM students
            GROUP BY LOWER(TRIM(year_level))
        """)

        year_counts = dict(cursor.fetchall())

        return total_students, total_programs, year_counts

    finally:
        connection.close()


def get_recent_students():

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                students.student_id,
                users.full_name,
                students.program,
                students.year_level
            FROM students
            INNER JOIN users
                ON students.user_id = users.user_id
            ORDER BY students.student_record_id DESC
            LIMIT 5
        """)

        return cursor.fetchall()

    finally:
        connection.close()
