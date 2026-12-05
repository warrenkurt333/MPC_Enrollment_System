"""Property-based tests for student profile validation using Hypothesis.

These tests exercise the real save_student_profile_details backend function
against an isolated temporary SQLite database.
"""

import os
import tempfile
import unittest
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

import DB_login
from BE_StudentProfile import save_student_profile_details


class HypothesisStudentProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "Enrollment.db")
        self.database_path_patch = patch.object(
            DB_login, "DATABASE_PATH", self.db_path
        )
        self.database_path_patch.start()

        DB_login.create_tables()

        connection = DB_login.connect_db()
        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO users(full_name, email, password, role)
                VALUES (?, ?, ?, ?)
                """,
                (
                    "Profile Student",
                    "profile@example.test",
                    "test-password-hash",
                    "Student",
                ),
            )
            self.user_id = cursor.lastrowid
            connection.commit()
        finally:
            connection.close()

    def tearDown(self):
        self.database_path_patch.stop()
        self.temp_dir.cleanup()

    @staticmethod
    def valid_details(lrn):
        return {
            "student_name": "PROFILE STUDENT",
            "gender": "Male",
            "lrn": lrn,
            "email_address": "profile@example.test",
            "home_address": "Pasig City",
            "contact_number": "09171234567",
            "civil_status": "Single",
            "birthdate": "15-05-2005",
            "birth_place": "Pasig City",
            "year_major": "1st Year - BSCpE",
            "guardian_name": "Parent Name",
            "guardian_relationship": "Parent",
            "guardian_contact_number": "09181234567",
            "guardian_occupation": "Employee",
        }

    @settings(max_examples=30, deadline=None)
    @given(
        lrn=st.text(
            alphabet="0123456789",
            min_size=12,
            max_size=12,
        )
    )
    def test_accepts_any_12_digit_lrn(self, lrn):
        saved, message = save_student_profile_details(
            self.user_id,
            self.valid_details(lrn),
        )

        self.assertTrue(saved, message)

        connection = DB_login.connect_db()
        try:
            row = connection.execute(
                "SELECT lrn FROM student_profile_details WHERE user_id = ?",
                (self.user_id,),
            ).fetchone()
            self.assertEqual(row[0], lrn)
        finally:
            connection.close()

    @settings(max_examples=30, deadline=None)
    @given(
        lrn=st.text(
            alphabet="0123456789ABCxyz-",
            min_size=1,
            max_size=20,
        ).filter(
            lambda value: not (
                len(value) == 12 and value.isdigit()
            )
        )
    )
    def test_rejects_lrn_unless_it_is_exactly_12_digits(self, lrn):
        saved, message = save_student_profile_details(
            self.user_id,
            self.valid_details(lrn),
        )

        self.assertFalse(saved)
        self.assertIn("LRN must contain exactly 12 digits", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
