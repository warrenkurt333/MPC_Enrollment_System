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

    for role in ("Student", "Registrar", "Program Chair", "Admin"):
        total = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = ?",
            (role,),
        ).fetchone()[0]

        requiring_setup = connection.execute(
            "SELECT COUNT(*) FROM users "
            "WHERE role = ? AND must_change_password = 1",
            (role,),
        ).fetchone()[0]

        print(f"{role} accounts: {total}")
        print(f"{role} requiring setup: {requiring_setup}")

    expected_migrations = (
        "2026_11_student_first_login_security_setup",
        "2026_11_staff_first_login_security_setup",
    )
    for migration_id in expected_migrations:
        migration_exists = connection.execute(
            "SELECT COUNT(*) FROM schema_migrations "
            "WHERE migration_id = ?",
            (migration_id,),
        ).fetchone()[0]
        print(f"Migration {migration_id} recorded:", bool(migration_exists))
        if not migration_exists:
            raise SystemExit(f"Missing migration: {migration_id}")

finally:
    connection.close()
