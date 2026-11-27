"""Create presentation/demo student accounts in the isolated test database.

Run from the project root after setting MPES_DATABASE_PATH to
 database/Enrollment_TEST.db in the current PowerShell session.
"""

import os
import sqlite3

from DB_login import DATABASE_PATH, create_tables, connect_db

EXPECTED_DATABASE_NAME = "Enrollment_TEST.db"
TEMPORARY_PASSWORD = "DemoStudent2026!"

PROGRAMS = {
    "BSCpE": "CPE",
    "BSECE": "ECE",
}

YEAR_LEVELS = {
    1: "1st Year",
    2: "2nd Year",
    3: "3rd Year",
    4: "4th Year",
}


def main():
    # Fail closed: never allow this script to seed the production database.
    actual_name = os.path.basename(DATABASE_PATH)
    if actual_name.casefold() != EXPECTED_DATABASE_NAME.casefold():
        raise SystemExit(
            "STOP: This seeder only runs against "
            f"{EXPECTED_DATABASE_NAME}. Current database: {DATABASE_PATH}"
        )

    print(f"Target database: {DATABASE_PATH}")
    confirmation = input(
        "Type SEED-TEST to add demo students to this test database: "
    ).strip()
    if confirmation != "SEED-TEST":
        print("Cancelled. No accounts were added.")
        return

    create_tables()

    connection = connect_db()
    try:
        before_users = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]
        before_students = connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]
    finally:
        connection.close()

    # Import after the database safety check. add_student uses connect_db()
    # from DB_login, so it will write to the selected test database.
    from BE_AddStudent import add_student

    created = 0
    skipped = 0
    failed = 0
    failures = []

    for program, prefix in PROGRAMS.items():
        for year_number, year_level in YEAR_LEVELS.items():
            for number in range(1, 21):
                suffix = f"{number:03d}"
                student_id = f"DEMO-{prefix}-Y{year_number}-{suffix}"
                email = (
                    f"demo.{prefix.lower()}.y{year_number}."
                    f"{suffix}@mpes.test"
                )
                full_name = (
                    f"DEMO {prefix} Year {year_number} Student {suffix}"
                )

                success, message = add_student(
                    student_id=student_id,
                    full_name=full_name,
                    email=email,
                    program=program,
                    year_level=year_level,
                    password=TEMPORARY_PASSWORD,
                )

                if success:
                    created += 1
                    print(f"CREATED: {student_id}")
                elif "already exists" in message.casefold():
                    skipped += 1
                    print(f"SKIPPED: {student_id} ({message})")
                else:
                    failed += 1
                    failures.append((student_id, message))
                    print(f"FAILED: {student_id} ({message})")

    connection = connect_db()
    try:
        after_users = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]
        after_students = connection.execute(
            "SELECT COUNT(*) FROM students"
        ).fetchone()[0]
        demo_students = connection.execute(
            """
            SELECT COUNT(*)
            FROM students
            WHERE student_id LIKE 'DEMO-CPE-%'
               OR student_id LIKE 'DEMO-ECE-%'
            """
        ).fetchone()[0]
        breakdown = connection.execute(
            """
            SELECT program, year_level, COUNT(*)
            FROM students
            WHERE student_id LIKE 'DEMO-CPE-%'
               OR student_id LIKE 'DEMO-ECE-%'
            GROUP BY program, year_level
            ORDER BY program, year_level
            """
        ).fetchall()
    finally:
        connection.close()

    print("\n========== SEEDING SUMMARY ==========")
    print(f"Database: {DATABASE_PATH}")
    print(f"Users before: {before_users}")
    print(f"Students before: {before_students}")
    print(f"Created this run: {created}")
    print(f"Skipped existing accounts: {skipped}")
    print(f"Failed: {failed}")
    print(f"Demo students now in database: {demo_students}")
    print(f"Users now: {after_users}")
    print(f"Students now: {after_students}")
    print("Demo account breakdown:")
    for program, year_level, count in breakdown:
        print(f"  {program} / {year_level}: {count}")
    print(f"Temporary password for newly created accounts: {TEMPORARY_PASSWORD}")

    if failures:
        print("\nFailures:")
        for student_id, message in failures:
            print(f"  {student_id}: {message}")


if __name__ == "__main__":
    main()
