import sqlite3
import unittest
from unittest.mock import patch

from BE_Student import delete_student, update_student, get_all_students, search_students


class StudentEditValidationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:student_edit_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER UNIQUE NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            INSERT INTO users(user_id, full_name, email, role)
            VALUES
                (1, 'Student One', 'one@mpc.edu.ph', 'Student'),
                (2, 'Student Two', 'two@mpc.edu.ph', 'Student'),
                (3, 'Staff Member', 'staff@mpc.edu.ph', 'Registrar'),
                (99, 'System Admin', 'admin@mpc.edu.ph', 'Admin');
            INSERT INTO students(student_record_id, user_id, program, year_level)
            VALUES
                (10, 1, 'BSCpE', '1st Year'),
                (20, 2, 'BSECE', '2nd Year');
        """)
        def open_test_connection():
            connection = sqlite3.connect(self.db_uri, uri=True)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        patcher = patch("BE_Student.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_student_list_returns_only_20_most_recent_records(self):
        self.connection.execute("ALTER TABLE students ADD COLUMN student_id TEXT")
        for user_id in range(4, 31):
            self.connection.execute(
                "INSERT INTO users(user_id, full_name, email, role) VALUES (?, ?, ?, 'Student')",
                (user_id, f"Student {user_id}", f"student{user_id}@mpc.edu.ph")
            )
            self.connection.execute(
                "INSERT INTO students(student_record_id, user_id, program, year_level, student_id) VALUES (?, ?, 'BSCpE', '1st Year', ?)",
                (user_id * 10, user_id, f"TEST-{user_id:03d}")
            )
        self.connection.commit()

        rows = get_all_students(99)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[0][0], 30)
        self.assertEqual(rows[-1][0], 11)

    def test_legacy_transferee_year_level_is_displayed_as_irregular(self):
        self.connection.execute(
            "ALTER TABLE students ADD COLUMN student_id TEXT"
        )
        self.connection.execute(
            "UPDATE students SET year_level = 'Transferee' WHERE user_id = 2"
        )
        self.connection.commit()
        rows = get_all_students(99)
        self.assertEqual(rows[0][0], 2)
        self.assertEqual(rows[0][5], "Irregular")

    def test_student_search_returns_all_matching_records(self):
        self.connection.execute("ALTER TABLE students ADD COLUMN student_id TEXT")
        for user_id in range(4, 31):
            self.connection.execute(
                "INSERT INTO users(user_id, full_name, email, role) VALUES (?, ?, ?, 'Student')",
                (user_id, f"Demo Student {user_id}", f"demo{user_id}@mpc.edu.ph")
            )
            self.connection.execute(
                "INSERT INTO students(student_record_id, user_id, program, year_level, student_id) VALUES (?, ?, 'BSCpE', '1st Year', ?)",
                (user_id * 10, user_id, f"DEMO-{user_id:03d}")
            )
        self.connection.commit()

        rows = search_students(99, "DEMO")
        self.assertEqual(len(rows), 27)
        self.assertEqual(rows[0][0], 30)
        self.assertEqual(rows[-1][0], 4)

        email_rows = search_students(99, "demo4@mpc.edu.ph")
        self.assertEqual(len(email_rows), 1)
        self.assertEqual(email_rows[0][0], 4)

    def test_updates_and_normalizes_valid_student_details(self):
        success, message = update_student(
            99, 1, "  Updated Student  ", "UPDATED@mpc.edu.ph",
            "CPE", "Irregular"
        )
        self.assertTrue(success, message)
        row = self.connection.execute("""
            SELECT u.full_name, u.email, s.program, s.year_level
            FROM users u JOIN students s ON s.user_id = u.user_id
            WHERE u.user_id = 1
        """).fetchone()
        self.assertEqual(
            row,
            ("Updated Student", "updated@mpc.edu.ph", "BSCpE", "Irregular")
        )

    def test_accepts_ece_alias_and_all_supported_classifications(self):
        for year_level in (
            "1st Year", "2nd Year", "3rd Year", "4th Year",
            "Irregular"
        ):
            success, message = update_student(
                99, 1, "Student One", "one@mpc.edu.ph", "ECE", year_level
            )
            self.assertTrue(success, message)
        row = self.connection.execute(
            "SELECT program, year_level FROM students WHERE user_id = 1"
        ).fetchone()
        self.assertEqual(row, ("BSECE", "Irregular"))

    def test_rejects_invalid_program(self):
        success, message = update_student(
            99, 1, "Student One", "one@mpc.edu.ph", "BSED", "1st Year"
        )
        self.assertFalse(success)
        self.assertIn("Only BSCpE and BSECE", message)

    def test_rejects_invalid_year_level(self):
        for invalid_year in ("5th Year", "Transferee"):
            success, message = update_student(
                99, 1, "Student One", "one@mpc.edu.ph", "BSCpE", invalid_year
            )
            self.assertFalse(success)
            self.assertIn("valid year level", message)

    def test_rejects_blank_name_and_invalid_email(self):
        success, _ = update_student(
            99, 1, "   ", "one@mpc.edu.ph", "BSCpE", "1st Year"
        )
        self.assertFalse(success)
        success, message = update_student(
            99, 1, "Student One", "not-an-email", "BSCpE", "1st Year"
        )
        self.assertFalse(success)
        self.assertIn("@mpc.edu.ph", message)

    def test_duplicate_email_rolls_back_both_updates(self):
        success, message = update_student(
            99, 1, "Changed Name", "two@mpc.edu.ph", "BSECE", "4th Year"
        )
        self.assertFalse(success)
        self.assertIn("Email already exists", message)
        row = self.connection.execute("""
            SELECT u.full_name, u.email, s.program, s.year_level
            FROM users u JOIN students s ON s.user_id = u.user_id
            WHERE u.user_id = 1
        """).fetchone()
        self.assertEqual(row, ("Student One", "one@mpc.edu.ph", "BSCpE", "1st Year"))

    def test_cannot_update_non_student_account(self):
        success, message = update_student(
            99, 3, "Changed Staff", "staff@mpc.edu.ph", "BSCpE", "1st Year"
        )
        self.assertFalse(success)
        self.assertEqual(message, "Student account not found.")

    def test_blocks_deletion_when_student_has_enrollment_history(self):
        self.connection.execute("""
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL
            )
        """)
        self.connection.execute(
            "INSERT INTO enrollment_requests(request_id, student_record_id) VALUES (10, 10)"
        )
        self.connection.commit()
        success, message = delete_student(99, 1)
        self.assertFalse(success)
        self.assertIn("Deletion is blocked", message)
        self.assertIsNotNone(
            self.connection.execute(
                "SELECT user_id FROM users WHERE user_id = 1"
            ).fetchone()
        )
        self.assertIsNotNone(
            self.connection.execute(
                "SELECT student_record_id FROM students WHERE user_id = 1"
            ).fetchone()
        )

    def test_allows_deletion_when_student_has_no_academic_history(self):
        success, message = delete_student(99, 1)
        self.assertTrue(success, message)
        self.assertIsNone(
            self.connection.execute(
                "SELECT user_id FROM users WHERE user_id = 1"
            ).fetchone()
        )


    def test_non_admin_cannot_list_or_search_students(self):
        self.assertEqual(get_all_students(3), [])
        self.assertEqual(search_students(3, "Student"), [])

    def test_non_admin_cannot_update_or_delete_students(self):
        success, message = update_student(
            3, 1, "Changed", "one@mpc.edu.ph", "BSCpE", "1st Year"
        )
        self.assertFalse(success)
        self.assertIn("Admin authorization", message)

        success, message = delete_student(3, 1)
        self.assertFalse(success)
        self.assertIn("Admin authorization", message)
        self.assertIsNotNone(
            self.connection.execute(
                "SELECT user_id FROM users WHERE user_id = 1"
            ).fetchone()
        )

    def test_inactive_admin_cannot_list_search_update_or_delete_students(self):
        self.connection.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 99"
        )
        self.connection.commit()

        self.assertEqual(get_all_students(99), [])
        self.assertEqual(search_students(99, "Student"), [])

        ok, message = update_student(
            99, 1, "Changed Name", "one@mpc.edu.ph", "BSCpE", "1st Year"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = delete_student(99, 1)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT full_name FROM users WHERE user_id = 1"
            ).fetchone()[0],
            "Student One"
        )


    def test_student_detail_validation_rejects_each_invalid_field(self):
        from BE_Student import _validate_student_details

        cases = [
            ((None, "student@mpc.edu.ph", "BSCpE", "1st Year"), "required"),
            (("Student", "invalid@gmail.com", "BSCpE", "1st Year"), "@mpc.edu.ph"),
            (("Student", "student@mpc.edu.ph", "BSIT", "1st Year"), "Only BSCpE"),
            (("Student", "student@mpc.edu.ph", "BSCpE", "5th Year"), "valid year level"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                valid, message, normalized = _validate_student_details(*args)
                self.assertFalse(valid)
                self.assertIn(expected.lower(), message.lower())
                self.assertIsNone(normalized)

    def test_student_list_and_search_handle_database_errors(self):
        self.connection.execute("DROP TABLE students")
        self.connection.commit()

        self.assertEqual(get_all_students(99), [])
        self.assertEqual(search_students(99, "student"), [])

    def test_update_reports_missing_student_record_without_partial_user_update(self):
        self.connection.execute(
            "INSERT INTO users(user_id, full_name, email, role) "
            "VALUES (4, 'Orphan Student', 'orphan@mpc.edu.ph', 'Student')"
        )
        self.connection.commit()

        ok, message = update_student(
            99, 4, "Changed Name", "changed@mpc.edu.ph", "BSCpE", "1st Year"
        )

        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found.")
        self.assertEqual(
            self.connection.execute(
                "SELECT full_name FROM users WHERE user_id=4"
            ).fetchone()[0],
            "Orphan Student",
        )

    def test_delete_reports_missing_student_account(self):
        ok, message = delete_student(99, 999)
        self.assertFalse(ok)
        self.assertEqual(message, "Student not found.")

    def test_delete_handles_database_error(self):
        self.connection.execute("DROP TABLE students")
        self.connection.commit()

        ok, message = delete_student(99, 1)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_student_update_returns_generic_database_error(self):
        self.connection.execute("""
            CREATE TRIGGER fail_student_update
            BEFORE UPDATE ON students
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        ok, message = update_student(
            99, 1, "Student One", "one@mpc.edu.ph", "BSCpE", "1st Year"
        )
        self.assertFalse(ok)
        self.assertIn("Database error", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
