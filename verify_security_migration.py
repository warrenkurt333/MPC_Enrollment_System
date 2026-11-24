"""Read-only verification for the student first-login security migration."""

import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "database", "Enrollment.db")

if not os.path.exists(DATABASE_PATH):
    raise SystemExit(f"Database not found: {DATABASE_PATH}")

connection = sqlite3.connect(
    f"file:{DATABASE_PATH}?mode=ro",
    uri=True
)

try:
    columns = {
        row[1]
        for row in connection.execute("PRAGMA table_info(users)")
    }

    required_columns = {
        "must_change_password",
        "security_question",
        "security_answer_hash",
    }

    print("Security columns present:", sorted(required_columns & columns))
    missing = required_columns - columns

    if missing:
        print("MISSING COLUMNS:", sorted(missing))
        raise SystemExit(1)

    student_count = connection.execute(
        "SELECT COUNT(*) FROM users WHERE role = ?",
        ("Student",),
    ).fetchone()[0]

    students_requiring_setup = connection.execute(
        "SELECT COUNT(*) FROM users "
        "WHERE role = ? AND must_change_password = 1",
        ("Student",),
    ).fetchone()[0]

    staff_requiring_setup = connection.execute(
        "SELECT COUNT(*) FROM users "
        "WHERE role != ? AND must_change_password = 1",
        ("Student",),
    ).fetchone()[0]

    migration_exists = connection.execute(
        "SELECT COUNT(*) FROM schema_migrations "
        "WHERE migration_id = ?",
        ("2026_11_student_first_login_security_setup",),
    ).fetchone()[0]

    print("Student accounts:", student_count)
    print("Students requiring setup:", students_requiring_setup)
    print("Staff requiring setup:", staff_requiring_setup)
    print("Migration recorded:", bool(migration_exists))
finally:
    connection.close()
