"""Dashboard summaries scoped to the current Admin or Registrar account."""

from DB_login import connect_db
from BE_RegistrarAssignments import (
    get_registrar_assignment,
    normalize_program_code,
)


def _get_dashboard_scope(cursor, user_id):
    if user_id is None:
        return None, None
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (user_id,))
    user = cursor.fetchone()
    if not user or user[1] != "Active":
        return None, None
    if user[0] == "Admin":
        return "Admin", None
    if user[0] != "Registrar":
        return None, None
    assignment = get_registrar_assignment(cursor, user_id)
    if not assignment:
        return "Registrar", None
    cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type = 'table' AND name = 'enrollment_requests'
    """)
    if cursor.fetchone() is None:
        return "Registrar", None
    return "Registrar", {
        "program_code": normalize_program_code(assignment[1]),
        "slot": assignment[2],
    }


def _registrar_student_filter(scope):
    latest_type = """(
        SELECT er.student_type
        FROM enrollment_requests er
        WHERE er.student_record_id = s.student_record_id
        ORDER BY er.request_id DESC
        LIMIT 1
    )"""
    conditions = [
        "UPPER(REPLACE(TRIM(s.program), ' ', '')) = ?"
    ]
    parameters = [scope["program_code"]]

    if scope["slot"] == "Irregular":
        conditions.append(f"LOWER(TRIM({latest_type})) = 'irregular'")
    elif scope["slot"] == "Transferee":
        conditions.append(f"LOWER(TRIM({latest_type})) = 'transferee'")
    else:
        conditions.extend([
            f"LOWER(TRIM({latest_type})) = 'regular'",
            """CASE LOWER(TRIM(s.year_level))
                WHEN 'first year' THEN '1st year'
                WHEN 'second year' THEN '2nd year'
                WHEN 'third year' THEN '3rd year'
                WHEN 'fourth year' THEN '4th year'
                ELSE LOWER(TRIM(s.year_level))
            END = ?""",
        ])
        parameters.append(scope["slot"].lower())

    return " AND ".join(conditions), parameters


def get_dashboard_counts(user_id=None):
    """Return all-school counts for Admin or exact program/slot counts for Registrar."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        role, scope = _get_dashboard_scope(cursor, user_id)
        if role == "Admin":
            cursor.execute("SELECT COUNT(*) FROM students")
            total_students = cursor.fetchone()[0]
            cursor.execute("""
                SELECT COUNT(DISTINCT
                    CASE UPPER(REPLACE(TRIM(program), ' ', ''))
                        WHEN 'CPE' THEN 'BSCPE'
                        WHEN 'BSCPE' THEN 'BSCPE'
                        WHEN 'ECE' THEN 'BSECE'
                        WHEN 'BSECE' THEN 'BSECE'
                        ELSE UPPER(TRIM(program))
                    END
                )
                FROM students
            """)
            total_programs = cursor.fetchone()[0]
            cursor.execute("""
                SELECT
                    CASE LOWER(TRIM(s.year_level))
                        WHEN 'first year' THEN '1st year'
                        WHEN 'second year' THEN '2nd year'
                        WHEN 'third year' THEN '3rd year'
                        WHEN 'fourth year' THEN '4th year'
                        ELSE LOWER(TRIM(s.year_level))
                    END AS normalized_year,
                    COUNT(*)
                FROM students s
                JOIN users u ON u.user_id = s.user_id
                WHERE u.role = 'Student'
                GROUP BY normalized_year
            """)
            return total_students, total_programs, dict(cursor.fetchall())

        if role != "Registrar" or not scope:
            return 0, 0, {}

        where_sql, parameters = _registrar_student_filter(scope)
        cursor.execute(f"""
            SELECT COUNT(*)
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student' AND {where_sql}
        """, parameters)
        total_students = cursor.fetchone()[0]

        cursor.execute(f"""
            SELECT
                CASE LOWER(TRIM(s.year_level))
                    WHEN 'first year' THEN '1st year'
                    WHEN 'second year' THEN '2nd year'
                    WHEN 'third year' THEN '3rd year'
                    WHEN 'fourth year' THEN '4th year'
                    ELSE LOWER(TRIM(s.year_level))
                END AS normalized_year,
                COUNT(*)
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student' AND {where_sql}
            GROUP BY normalized_year
        """, parameters)
        year_counts = dict(cursor.fetchall())
        return total_students, 1, year_counts
    except Exception as error:
        print("Error retrieving dashboard counts:", error)
        return 0, 0, {}
    finally:
        connection.close()


def get_recent_students(user_id=None):
    """Return recent students for Admin or only the assigned Registrar scope."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        role, scope = _get_dashboard_scope(cursor, user_id)
        if role == "Admin":
            cursor.execute("""
                SELECT s.student_id, u.full_name, s.program, s.year_level
                FROM students s
                JOIN users u ON u.user_id = s.user_id
                WHERE u.role = 'Student'
                ORDER BY s.student_record_id DESC
                LIMIT 5
            """)
            return cursor.fetchall()

        if role != "Registrar" or not scope:
            return []

        where_sql, parameters = _registrar_student_filter(scope)
        cursor.execute(f"""
            SELECT s.student_id, u.full_name, s.program, s.year_level
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student' AND {where_sql}
            ORDER BY s.student_record_id DESC
            LIMIT 5
        """, parameters)
        return cursor.fetchall()
    except Exception as error:
        print("Error retrieving recent dashboard students:", error)
        return []
    finally:
        connection.close()
