"""Read-only inventory of test records in database/Enrollment.db.

This utility does not insert, update, or delete any database records.
It intentionally avoids printing passwords, emails, or full names.
"""
import os
import sqlite3


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "Enrollment.db")


def table_exists(cursor, table_name):
    cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    )
    return cursor.fetchone() is not None


def columns(cursor, table_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def count_for(cursor, query, params=()):
    cursor.execute(query, params)
    row = cursor.fetchone()
    return row[0] if row else 0


def main():
    if not os.path.exists(DB_PATH):
        print(f"Database not found: {DB_PATH}")
        return

    # Open in SQLite read-only mode to prevent accidental changes.
    from pathlib import Path\n    read_only_uri = Path(DB_PATH).resolve().as_uri() + "?mode=ro"\n    connection = sqlite3.connect(read_only_uri, uri=True)
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' ORDER BY name"
        )
        tables = [row[0] for row in cursor.fetchall()]
        print("DATABASE:", DB_PATH)
        print("\nTABLES:")
        for table in tables:
            print(" -", table)

        if not {"users", "students"}.issubset(tables):
            print("\nCannot inspect student accounts: users/students table missing.")
            return

        student_cols = columns(cursor, "students")
        user_cols = columns(cursor, "users")
        required_student = {"student_record_id", "user_id", "student_id", "program", "year_level"}
        if not required_student.issubset(student_cols) or not {"user_id", "role"}.issubset(user_cols):
            print("\nStudent table schema differs from expected structure.")
            return

        has_enrollments = table_exists(cursor, "enrollments")
        has_student_subjects = table_exists(cursor, "student_subjects")
        has_requests = table_exists(cursor, "enrollment_requests")
        has_request_subjects = table_exists(cursor, "enrollment_request_subjects")
        has_assessments = table_exists(cursor, "enrollment_assessments")

        select_parts = [
            "st.student_record_id",
            "st.student_id",
            "st.program",
            "st.year_level",
        ]
        joins = ["JOIN users u ON u.user_id = st.user_id"]
        where = ["u.role = 'Student'"]

        if has_enrollments:
            select_parts.append(
                "(SELECT COUNT(*) FROM enrollments e "
                "WHERE e.student_record_id = st.student_record_id) AS enrollment_count"
            )
        else:
            select_parts.append("0 AS enrollment_count")

        if has_student_subjects:
            select_parts.append(
                "(SELECT COUNT(*) FROM student_subjects ss "
                "WHERE ss.student_record_id = st.student_record_id) AS assigned_subject_count"
            )
        else:
            select_parts.append("0 AS assigned_subject_count")

        if has_requests:
            select_parts.append(
                "(SELECT COUNT(*) FROM enrollment_requests er "
                "WHERE er.student_record_id = st.student_record_id) AS request_count"
            )
        else:
            select_parts.append("0 AS request_count")

        if has_request_subjects and has_requests:
            select_parts.append(
                "(SELECT COUNT(*) FROM enrollment_request_subjects ers "
                "JOIN enrollment_requests er ON er.request_id = ers.request_id "
                "WHERE er.student_record_id = st.student_record_id "
                "AND ers.previous_grade IS NOT NULL) AS previous_grade_count"
            )
            request_status_expr = (
                "(SELECT GROUP_CONCAT(status, ', ') FROM "
                "(SELECT DISTINCT er.status AS status FROM enrollment_requests er "
                "WHERE er.student_record_id = st.student_record_id))"
            )
            select_parts.append(f"COALESCE({request_status_expr}, '-') AS request_statuses")
        else:
            select_parts.extend(["0 AS previous_grade_count", "'-' AS request_statuses"])

        if has_enrollments and has_assessments:
            select_parts.append(
                "(SELECT GROUP_CONCAT(e.status || "
                "CASE WHEN ea.status IS NOT NULL THEN '/' || ea.status ELSE '' END, '; ') "
                "FROM enrollments e LEFT JOIN enrollment_assessments ea "
                "ON ea.enrollment_id = e.enrollment_id "
                "WHERE e.student_record_id = st.student_record_id) AS enrollment_statuses"
            )
        elif has_enrollments:
            select_parts.append(
                "(SELECT GROUP_CONCAT(status, '; ') FROM enrollments e "
                "WHERE e.student_record_id = st.student_record_id) AS enrollment_statuses"
            )
        else:
            select_parts.append("'-' AS enrollment_statuses")

        query = (
            "SELECT " + ", ".join(select_parts) +
            " FROM students st " + " ".join(joins) +
            " WHERE " + " AND ".join(where) +
            " ORDER BY st.student_record_id"
        )
        cursor.execute(query)
        rows = cursor.fetchall()

        print(f"\nSTUDENT TEST ACCOUNTS: {len(rows)}")
        print(
            "Columns: record_id | student_id | program | year_level | "
            "enrollments | assigned_subjects | requests | previous_grades | "
            "request_statuses | enrollment/EAF statuses"
        )
        for row in rows:
            print(" | ".join("-" if value is None else str(value) for value in row))

        print("\nSUMMARY:")
        for table in ("enrollments", "student_subjects", "enrollment_requests",
                      "enrollment_request_subjects", "enrollment_assessments"):
            if table_exists(cursor, table):
                total = count_for(cursor, f"SELECT COUNT(*) FROM {table}")
                print(f" - {table}: {total} record(s)")

        print("\nNo database records were changed.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
