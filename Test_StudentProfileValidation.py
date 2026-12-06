"""Tests for student profile validation and persistence."""

import os
import tempfile
import unittest
from unittest.mock import patch

import DB_login
from BE_StudentProfile import save_student_profile_details, get_student_profile_details


class StudentProfileValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "Enrollment.db")
        self.patch = patch.object(DB_login, "DATABASE_PATH", self.db_path)
        self.patch.start()
        DB_login.create_tables()
        self.connection = DB_login.connect_db()
        self.cursor = self.connection.cursor()
        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Profile Student", "profile.student@example.test", "hash", "Student")
        )
        self.user_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Second Student", "profile.second@example.test", "hash", "Student")
        )
        self.second_user_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Registrar User", "profile.registrar@example.test", "hash", "Registrar")
        )
        self.registrar_user_id = self.cursor.lastrowid
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.patch.stop()
        self.temp_dir.cleanup()

    def valid_details(self, **overrides):
        details = {
            "student_name": "PROFILE STUDENT",
            "gender": "Male",
            "lrn": "123456789012",
            "email_address": "profile.student@example.test",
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
        details.update(overrides)
        return details

    def test_saves_valid_profile_and_reads_it_back(self):
        saved, message = save_student_profile_details(
            self.user_id, self.valid_details()
        )
        self.assertTrue(saved, message)
        loaded, details = get_student_profile_details(self.user_id)
        self.assertTrue(loaded)
        self.assertEqual(details["lrn"], "123456789012")

    def test_rejects_missing_required_personal_information(self):
        details = self.valid_details(home_address="")
        saved, message = save_student_profile_details(self.user_id, details)
        self.assertFalse(saved)
        self.assertIn("Home address is required", message)

    def test_rejects_invalid_lrn_format(self):
        saved, message = save_student_profile_details(
            self.user_id, self.valid_details(lrn="12345ABC")
        )
        self.assertFalse(saved)
        self.assertIn("LRN must contain exactly 12 digits", message)

    def test_rejects_duplicate_lrn(self):
        first_saved, first_message = save_student_profile_details(
            self.user_id, self.valid_details()
        )
        self.assertTrue(first_saved, first_message)
        second_details = self.valid_details(
            student_name="SECOND STUDENT",
            email_address="profile.second@example.test",
        )
        saved, message = save_student_profile_details(
            self.second_user_id, second_details
        )
        self.assertFalse(saved)
        self.assertIn("already registered", message)

    def test_rejects_invalid_email(self):
        saved, message = save_student_profile_details(
            self.user_id,
            self.valid_details(email_address="not-an-email")
        )
        self.assertFalse(saved)
        self.assertIn("valid email address", message)

    def test_rejects_invalid_contact_number(self):
        saved, message = save_student_profile_details(
            self.user_id,
            self.valid_details(contact_number="call-me")
        )
        self.assertFalse(saved)
        self.assertIn("Contact number", message)

    def test_rejects_future_birthdate(self):
        saved, message = save_student_profile_details(
            self.user_id,
            self.valid_details(birthdate="01-01-2999")
        )
        self.assertFalse(saved)
        self.assertIn("cannot be in the future", message)

    def test_rejects_invalid_calendar_date(self):
        saved, message = save_student_profile_details(
            self.user_id,
            self.valid_details(birthdate="31-02-2005")
        )
        self.assertFalse(saved)
        self.assertIn("valid date", message)


    def test_inactive_student_cannot_read_or_modify_profile(self):
        self.cursor.execute(
            "INSERT INTO student_profile_details(user_id, student_name, home_address) "
            "VALUES(?,?,?)",
            (self.user_id, "PROFILE STUDENT", "Original address")
        )
        self.cursor.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=?",
            (self.user_id,)
        )
        self.connection.commit()

        loaded, message = get_student_profile_details(self.user_id)
        self.assertFalse(loaded)
        self.assertIn("account is not active", message)

        saved, message = save_student_profile_details(
            self.user_id, self.valid_details(home_address="Changed address")
        )
        self.assertFalse(saved)
        self.assertIn("account is not active", message)

        address = self.cursor.execute(
            "SELECT home_address FROM student_profile_details WHERE user_id=?",
            (self.user_id,)
        ).fetchone()[0]
        self.assertEqual(address, "Original address")

    def test_non_student_role_cannot_read_or_write_student_profile(self):
        loaded, message = get_student_profile_details(self.registrar_user_id)
        self.assertFalse(loaded)
        self.assertIn("Student account", message)

        saved, message = save_student_profile_details(
            self.registrar_user_id, self.valid_details()
        )
        self.assertFalse(saved)
        self.assertIn("Student account", message)

    def test_profile_read_returns_empty_details_before_first_save(self):
        loaded, details = get_student_profile_details(self.user_id)
        self.assertTrue(loaded)
        self.assertEqual(details, {})

    def test_profile_save_rejects_non_dictionary_input(self):
        saved, message = save_student_profile_details(self.user_id, ["not", "a", "dict"])
        self.assertFalse(saved)
        self.assertEqual(message, "Invalid profile details.")

    def test_profile_validation_rejects_invalid_name_gender_and_civil_status(self):
        cases = [
            ({"student_name": "Student 123"}, "letters"),
            ({"gender": "Other"}, "Gender must be Male or Female"),
            ({"civil_status": "Widowed"}, "Civil status must be Single or Married"),
        ]
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                saved, message = save_student_profile_details(
                    self.user_id, self.valid_details(**overrides)
                )
                self.assertFalse(saved)
                self.assertIn(expected, message)

    def test_profile_validation_rejects_bad_phone_lengths_and_characters(self):
        cases = [
            ({"contact_number": "12345"}, "7 to 15 digits"),
            ({"contact_number": "1234567890123456"}, "7 to 15 digits"),
            ({"contact_number": "0917ABC4567"}, "may contain digits"),
            ({"guardian_contact_number": "123"}, "7 to 15 digits"),
            ({"guardian_contact_number": "09#1234567"}, "may contain digits"),
        ]
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                saved, message = save_student_profile_details(
                    self.user_id, self.valid_details(**overrides)
                )
                self.assertFalse(saved)
                self.assertIn(expected, message)

    def test_profile_validation_rejects_select_as_required_value(self):
        saved, message = save_student_profile_details(
            self.user_id, self.valid_details(gender="Select")
        )
        self.assertFalse(saved)
        self.assertIn("Gender is required", message)

    def test_profile_storage_error_is_reported_without_saving(self):
        with patch("BE_StudentProfile._ensure_student_profile_table",
                   side_effect=RuntimeError("simulated profile storage error")):
            saved, message = save_student_profile_details(
                self.user_id, self.valid_details()
            )
        self.assertFalse(saved)
        self.assertIn("simulated profile storage error", message)

        with patch("BE_StudentProfile._ensure_student_profile_table",
                   side_effect=RuntimeError("simulated profile read error")):
            loaded, message = get_student_profile_details(self.user_id)
        self.assertFalse(loaded)
        self.assertIn("simulated profile read error", message)

    def test_profile_lrn_integrity_message_is_normalized(self):
        with patch("BE_StudentProfile._ensure_student_profile_table",
                   side_effect=RuntimeError("LRN must be 12 digits and unique")):
            saved, message = save_student_profile_details(
                self.user_id, self.valid_details()
            )
        self.assertFalse(saved)
        self.assertIn("invalid or is already registered", message)

        with patch("BE_StudentProfile._ensure_student_profile_table",
                   side_effect=RuntimeError("LRN must be 12 digits and unique")):
            loaded, message = get_student_profile_details(self.user_id)
        self.assertFalse(loaded)
        self.assertIn("invalid or is already registered", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
