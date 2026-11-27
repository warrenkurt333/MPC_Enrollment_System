"""Safely add the 160 presentation/demo students to Enrollment.db.

Run from the project root. This script does not call create_tables(), does not
modify existing accounts, and creates a timestamped backup before importing.
"""
import os
import shutil
import sqlite3
from datetime import datetime

from DB_login import DATABASE_PATH
from BE_AddStudent import hash_password, validate_password_strength

TEMPORARY_PASSWORD = "DemoStudent2026!"
PROGRAMS = {"BSCpE": "CPE", "BSECE": "ECE"}
YEAR_LEVELS = {1: "1st Year", 2: "2nd Year", 3: "3rd Year", 4: "4th Year"}


def build_demo_records():
    records = []
    for program, prefix in PROGRAMS.items():
        for year_number, year_level in YEAR_LEVELS.items():
            for number in range(1, 21):
                suffix = f"{number:03d}"
                records.append((
                    f"DEMO-{prefix}-Y{year_number}-{suffix}",
                    f"DEMO {prefix} Year {year_number} Student {suffix}",
                    f"demo.{prefix.lower()}.y{year_number}.{suffix}@mpes.test",
                    program,
                    year_level,
                ))
    return records


def main():
    db_path = os.path.abspath(DATABASE_PATH)
    if os.path.basename(db_path).casefold() != "enrollment.db":
        raise SystemExit(
            f"STOP: Expected database/Enrollment.db, but active DB is: {db_path}"
        )
    if not os.path.isfile(db_path):
        raise SystemExit(f"STOP: Database file not found: {db_path}")

    ok, message = validate_password_strength(TEMPORARY_PASSWORD)
    if not ok:
        raise SystemExit(f"STOP: Demo password no longer meets policy: {message}")

    records = build_demo_records()
    print(f"TARGET DATABASE: {db_path}")
    print(f"DEMO ACCOUNTS TO ADD: {len(records)}")
    print("Existing Admin and staff accounts will be preserved.")
    confirmation = input(
        "Type IMPORT-DEMO-TO-ENROLLMENT to continue: "
    ).strip()
    if confirmation != "IMPORT-DEMO-TO-ENROLLMENT":
        print("Cancelled. No changes made.")
        return

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{db_path}.backup_before_demo_import_{stamp}"
    shutil.copy2(db_path, backup_path)
    print(f"BACKUP CREATED: {backup_path}")

    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        # Verify required tables/columns exist; intentionally do not run migrations.
        user_cols = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        student_cols = {row[1] for row in connection.execute("PRAGMA table_info(students)")}
        required_user_cols = {"user_id", "full_name", "email", "password", "role", "must_change_password"}
        required_student_cols = {"user_id", "student_id", "program", "year_level"}
        if not required_user_cols.issubset(user_cols) or not required_student_cols.issubset(student_cols):
            raise RuntimeError("Database schema is missing required columns; no import performed.")

        # Abort as a whole if any target identifier already exists; never overwrite.
        for student_id, full_name, email, program, year_level in records:
            found = connection.execute(
                """SELECT 1 FROM users WHERE email = ?
                   UNION ALL
                   SELECT 1 FROM students WHERE student_id = ? LIMIT 1""",
                (email, student_id),
            ).fetchone()
            if found:
                raise RuntimeError(
                    f"Conflict detected ({student_id} / {email}). "
                    "No demo accounts were imported; existing data was not changed."
                )

        users_before = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        students_before = connection.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        staff_before = connection.execute(
            """SELECT user_id, full_name, email, password, role,
                      must_change_password, security_question, security_answer_hash
               FROM users WHERE role <> 'Student' ORDER BY user_id"""
        ).fetchall()

        with connection:
            for student_id, full_name, email, program, year_level in records:
                cursor = connection.execute(
                    """INSERT INTO users
                       (full_name, email, password, role, must_change_password)
                       VALUES (?, ?, ?, 'Student', 1)""",
                    (full_name, email, hash_password(TEMPORARY_PASSWORD)),
                )
                connection.execute(
                    """INSERT INTO students (user_id, student_id, program, year_level)
                       VALUES (?, ?, ?, ?)""",
                    (cursor.lastrowid, student_id, program, year_level),
                )

        users_after = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        students_after = connection.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        staff_after = connection.execute(
            """SELECT user_id, full_name, email, password, role,
                      must_change_password, security_question, security_answer_hash
               FROM users WHERE role <> 'Student' ORDER BY user_id"""
        ).fetchall()

        if staff_before != staff_after:
            raise RuntimeError("Staff/Admin verification failed after import.")
        if users_after != users_before + len(records):
            raise RuntimeError("Unexpected users count after import.")
        if students_after != students_before + len(records):
            raise RuntimeError("Unexpected students count after import.")

        print("\nIMPORT SUCCESSFUL")
        print(f"Users added: {users_after - users_before}")
        print(f"Students added: {students_after - students_before}")
        print(f"Admin/staff records preserved: {len(staff_after)} verified")
        print(f"Backup retained at: {backup_path}")
        print(f"Temporary password for demo accounts: {TEMPORARY_PASSWORD}")
    except Exception:
        connection.rollback()
        print("\nIMPORT ABORTED. Database transaction rolled back.")
        print(f"Backup retained at: {backup_path}")
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
