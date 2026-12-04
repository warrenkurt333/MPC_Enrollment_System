"""Regression tests for student account creation."""

import sqlite3
import unittest
from unittest.mock import patch

from BE_AddStudent import add_student, hash_password
from BE_Login import verify_password


class AddStudentTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:add_student_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.execute("PRAGMA foreign_keys = ON")
        self._create_schema()

        def connect_test_db():
            connection = sqlite3.connect(self.db_uri, uri=True)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        self.connect_patch = patch(
            "BE_AddStudent.connect_db", side_effect=connect_test_db
        )
        self.connect_patch.start()

    def _create_schema(self, include_students=True):
        self.anchor.executescript("""
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY AUTOINCREMENT,
                program_code TEXT NOT NULL UNIQUE,
                program_name TEXT NOT NULL
            );
            INSERT INTO programs (program_code, program_name)
            VALUES ('BSCpE', 'Computer Engineering'),
                   ('BSECE', 'Electronics Engineering');
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active',
                must_change_password INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users (full_name, email, password, role)
            VALUES ('Test Admin', 'admin@mpc.edu.ph', 'not-used', 'Admin');
        """)
        if include_students:
            self.anchor.executescript("""
                CREATE TABLE students (
                    student_record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER UNIQUE NOT NULL,
                    student_id TEXT UNIQUE NOT NULL,
                    program TEXT NOT NULL,
                    year_level TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                        ON DELETE CASCADE
                );
            """)
        self.anchor.commit()

    def tearDown(self):
        self.connect_patch.stop()
        self.anchor.close()

    def _add(self, student_id="100001", full_name="Demo Student",
             email="demo@mpc.edu.ph", program="BSCpE",
             year_level="1st Year", password="StrongPass2026"):
        return add_student(
            1, student_id, full_name, email, program, year_level, password
        )

    def test_rejects_non_admin_account_without_creating_student(self):
        self.anchor.execute("INSERT INTO users (full_name, email, password, role) VALUES ('Student', 'student@mpc.edu.ph', 'x', 'Student')")
        self.anchor.commit()
        success, message = add_student(2, '100002', 'Demo Student', 'demo@mpc.edu.ph', 'BSCpE', '1st Year', 'StrongPass2026')
        self.assertFalse(success)
        self.assertEqual(message, 'Admin authorization required.')
        self.assertEqual(self.anchor.execute("SELECT COUNT(*) FROM students").fetchone()[0], 0)

    def test_rejects_missing_admin_without_creating_student(self):
        success, message = add_student(999, '100003', 'Demo Student', 'demo@mpc.edu.ph', 'BSCpE', '1st Year', 'StrongPass2026')
        self.assertFalse(success)
        self.assertEqual(message, 'Admin authorization required.')
        self.assertEqual(self.anchor.execute("SELECT COUNT(*) FROM students").fetchone()[0], 0)

    def test_hash_password_creates_verifiable_salted_hash(self):
        stored_hash = hash_password("StrongPass2026")
        salt, digest = stored_hash.split("$", 1)

        self.assertEqual(len(bytes.fromhex(salt)), 16)
        self.assertEqual(len(bytes.fromhex(digest)), 32)
        self.assertTrue(verify_password("StrongPass2026", stored_hash))
        self.assertFalse(verify_password("DifferentPass2026", stored_hash))

    def test_creates_student_and_normalizes_saved_fields(self):
        success, message = self._add(
            student_id="  100001  ",
            full_name="  Demo Student  ",
            email="  DEMO@MPC.EDU.PH  ",
            program="CPE",
            year_level="2nd Year",
        )

        self.assertTrue(success, message)
        user = self.anchor.execute("""
            SELECT full_name, email, role, must_change_password, password
            FROM users WHERE email = ?
        """, ("demo@mpc.edu.ph",)).fetchone()
        student = self.anchor.execute("""
            SELECT student_id, program, year_level FROM students
            WHERE student_id = ?
        """, ("100001",)).fetchone()

        self.assertEqual(user[:4], (
            "Demo Student", "demo@mpc.edu.ph", "Student", 1
        ))
        self.assertTrue(verify_password("StrongPass2026", user[4]))
        self.assertEqual(student, ("100001", "BSCpE", "2nd Year"))

    def test_accepts_all_supported_program_aliases_and_year_levels(self):
        cases = (
            ("CPE", "1st Year", "BSCpE"),
            ("BSCPE", "2nd Year", "BSCpE"),
            ("ECE", "3rd Year", "BSECE"),
            ("BSECE", "4th Year", "BSECE"),
            ("CPE", "Irregular", "BSCpE"),
        )
        for index, (program, year_level, expected_program) in enumerate(cases):
            with self.subTest(program=program, year_level=year_level):
                success, message = self._add(
                    student_id=f"{100100 + index}",
                    email=f"demo{index}@mpc.edu.ph",
                    program=program,
                    year_level=year_level,
                )
                self.assertTrue(success, message)
                saved = self.anchor.execute(
                    "SELECT program, year_level FROM students "
                    "WHERE student_id = ?",
                    (f"{100100 + index}",),
                ).fetchone()
                self.assertEqual(saved, (expected_program, year_level))

    def test_rejects_each_missing_required_field_without_database_access(self):
        valid = {
            "student_id": "100001",
            "full_name": "Demo Student",
            "email": "demo@mpc.edu.ph",
            "program": "BSCpE",
            "year_level": "1st Year",
            "password": "StrongPass2026",
        }
        for field in valid:
            values = dict(valid)
            values[field] = "   " if field != "password" else ""
            with self.subTest(field=field):
                with patch("BE_AddStudent.connect_db") as connect:
                    success, message = add_student(1, **values)
                self.assertFalse(success)
                self.assertEqual(message, "Please complete all fields.")
                connect.assert_not_called()

    def test_rejects_non_numeric_student_id_without_database_access(self):
        with patch("BE_AddStudent.connect_db") as connect:
            success, message = self._add(student_id="ABC-123")
        self.assertFalse(success)
        self.assertEqual(message, "Student ID must contain numbers only.")
        connect.assert_not_called()

    def test_rejects_non_mpc_email_without_database_access(self):
        with patch("BE_AddStudent.connect_db") as connect:
            success, message = self._add(email="demo@example.com")
        self.assertFalse(success)
        self.assertIn("@mpc.edu.ph", message)
        connect.assert_not_called()

    def test_rejects_program_not_registered_in_database(self):
        success, message = self._add(program="BSED")
        self.assertFalse(success)
        self.assertIn("Selected program does not exist", message)
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1
        )

    def test_accepts_program_added_by_admin(self):
        self.anchor.execute(
            "INSERT INTO programs (program_code, program_name) VALUES (?, ?)",
            ("BSIT", "Information Technology"),
        )
        self.anchor.commit()
        success, message = self._add(program="BSIT")
        self.assertTrue(success, message)
        saved = self.anchor.execute(
            "SELECT program FROM students WHERE student_id = ?",
            ("100001",),
        ).fetchone()
        self.assertEqual(saved, ("BSIT",))

    def test_rejects_unsupported_year_level_without_database_access(self):
        with patch("BE_AddStudent.connect_db") as connect:
            success, message = self._add(year_level="5th Year")
        self.assertFalse(success)
        self.assertEqual(
            message, "Select a valid year level or classification."
        )
        connect.assert_not_called()

    def test_rejects_weak_password_without_database_access(self):
        with patch("BE_AddStudent.connect_db") as connect:
            success, message = self._add(password="weak")
        self.assertFalse(success)
        self.assertIn("at least 8 characters", message)
        connect.assert_not_called()

    def test_duplicate_email_returns_integrity_error_message(self):
        self.assertTrue(self._add()[0])
        success, message = self._add(
            student_id="100002", full_name="Another Student"
        )
        self.assertFalse(success)
        self.assertEqual(message, "Email or Student ID already exists.")
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0], 2
        )

    def test_duplicate_student_id_rolls_back_new_user(self):
        self.assertTrue(self._add()[0])
        success, message = self._add(
            student_id="100001",
            full_name="Another Student",
            email="another@mpc.edu.ph",
        )
        self.assertFalse(success)
        self.assertEqual(message, "Email or Student ID already exists.")
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0], 2
        )
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM students").fetchone()[0],
            1,
        )

    def test_database_error_rolls_back_partial_account_creation(self):
        self.anchor.execute("DROP TABLE students")
        self.anchor.commit()

        success, message = self._add()

        self.assertFalse(success)
        self.assertIn("Database error:", message)
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1
        )

    def test_inactive_admin_cannot_create_student_account(self):
        self.anchor.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 1"
        )
        self.anchor.commit()

        success, message = self._add()
        self.assertFalse(success)
        self.assertEqual(message, "Admin authorization required.")
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            1
        )
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM students").fetchone()[0],
            0
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
