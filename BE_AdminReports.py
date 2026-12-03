"""Admin-only enrollment and student reporting queries."""

import sqlite3

from DB_login import connect_db


def _is_admin(cursor, admin_user_id):
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (admin_user_id,))
    row = cursor.fetchone()
    return bool(row and row[0] == "Admin" and row[1] == "Active")


def _table_exists(cursor, table_name):
    cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,)
    )
    return cursor.fetchone() is not None


def get_admin_report_data(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."

        cursor.execute("""
            SELECT COUNT(*)
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student'
        """)
        total_students = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM programs")
        total_programs = cursor.fetchone()[0]

        cursor.execute("""
            SELECT
                CASE UPPER(REPLACE(TRIM(s.program), ' ', ''))
                    WHEN 'CPE' THEN 'BSCpE'
                    WHEN 'BSCPE' THEN 'BSCpE'
                    WHEN 'ECE' THEN 'BSECE'
                    WHEN 'BSECE' THEN 'BSECE'
                    ELSE TRIM(s.program)
                END AS normalized_program,
                COUNT(*)
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student'
            GROUP BY normalized_program
            ORDER BY normalized_program
        """)
        by_program = cursor.fetchall()

        cursor.execute("""
            SELECT
                CASE LOWER(TRIM(s.year_level))
                    WHEN 'first year' THEN '1st Year'
                    WHEN '1st year' THEN '1st Year'
                    WHEN 'second year' THEN '2nd Year'
                    WHEN '2nd year' THEN '2nd Year'
                    WHEN 'third year' THEN '3rd Year'
                    WHEN '3rd year' THEN '3rd Year'
                    WHEN 'fourth year' THEN '4th Year'
                    WHEN '4th year' THEN '4th Year'
                    ELSE TRIM(s.year_level)
                END AS normalized_year,
                COUNT(*)
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student'
            GROUP BY normalized_year
            ORDER BY normalized_year
        """)
        by_year_level = cursor.fetchall()

        request_statuses = []
        if _table_exists(cursor, "enrollment_requests"):
            cursor.execute("""
                SELECT status, COUNT(*)
                FROM enrollment_requests
                GROUP BY status
                ORDER BY status
            """)
            request_statuses = cursor.fetchall()

        enrollment_statuses = []
        if _table_exists(cursor, "enrollments"):
            cursor.execute("""
                SELECT status, COUNT(*)
                FROM enrollments
                GROUP BY status
                ORDER BY status
            """)
            enrollment_statuses = cursor.fetchall()

        eaf_statuses = []
        if _table_exists(cursor, "enrollment_assessments"):
            cursor.execute("""
                SELECT status, COUNT(*)
                FROM enrollment_assessments
                GROUP BY status
                ORDER BY status
            """)
            eaf_statuses = cursor.fetchall()

        return True, {
            "total_students": total_students,
            "total_programs": total_programs,
            "by_program": by_program,
            "by_year_level": by_year_level,
            "request_statuses": request_statuses,
            "enrollment_statuses": enrollment_statuses,
            "eaf_statuses": eaf_statuses,
        }
    except sqlite3.Error as error:
        return False, f"Unable to generate reports: {error}"
    finally:
        connection.close()


def get_admin_student_export_rows(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            SELECT
                s.student_id,
                u.full_name,
                u.email,
                s.program,
                s.year_level
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student'
            ORDER BY s.program, s.year_level, u.full_name
        """)
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Unable to export student records: {error}"
    finally:
        connection.close()


def get_admin_enrollment_export_rows(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        if not _table_exists(cursor, "enrollment_requests"):
            return True, []
        cursor.execute("""
            SELECT
                s.student_id,
                u.full_name,
                s.program,
                s.year_level,
                er.student_type,
                er.status,
                ap.school_year,
                ap.semester,
                er.submitted_at
            FROM enrollment_requests er
            JOIN students s ON s.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = s.user_id
            JOIN academic_periods ap ON ap.academic_period_id = er.academic_period_id
            ORDER BY er.request_id DESC
        """)
        return True, cursor.fetchall()
    except sqlite3.Error as error:
        return False, f"Unable to export enrollment records: {error}"
    finally:
        connection.close()
