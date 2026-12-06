"""Tests for financial storage helpers and student data migrations."""
import os
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from unittest.mock import patch

import DB_login
from db_migrations import _migration_202612_student_data_management
from financial_types import to_minor_units, from_minor_units, format_minor_units


class FinancialTypeTests(unittest.TestCase):
    def test_money_uses_integer_minor_units(self):
        self.assertEqual(to_minor_units("125.50"), 12550)
        self.assertEqual(to_minor_units("0.105"), 11)
        self.assertEqual(from_minor_units(12550), Decimal("125.50"))
        self.assertEqual(format_minor_units(12550), "PHP 125.50")

    def test_float_inputs_are_rejected(self):
        with self.assertRaises(TypeError):
            to_minor_units(10.25)

    def test_non_integer_stored_money_is_rejected(self):
        with self.assertRaises(TypeError):
            from_minor_units(10.5)


    def test_invalid_and_non_finite_decimal_inputs_are_rejected(self):
        for value in ("not-money", "NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    to_minor_units(value)

    def test_minor_unit_conversion_supports_zero_and_custom_exponent(self):
        self.assertEqual(to_minor_units("12.345", exponent=3), 12345)
        self.assertEqual(from_minor_units(12345, exponent=3), Decimal("12.345"))
        self.assertEqual(format_minor_units(12345, currency="USD", exponent=3), "USD 12.345")

    def test_boolean_minor_units_are_rejected(self):
        with self.assertRaises(TypeError):
            from_minor_units(True)


class StudentDataMigrationTests(unittest.TestCase):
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
            ("Original Student", "student.data@example.test", "hash", "Student")
        )
        self.user_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO students(user_id,student_id,program,year_level) VALUES(?,?,?,?)",
            (self.user_id, "DATA-001", "BSCpE", "1st Year")
        )
        self.student_record_id = self.cursor.lastrowid
        self.period_id = self.cursor.execute(
            "SELECT academic_period_id FROM academic_periods LIMIT 1"
        ).fetchone()[0]
        self.subject_id = self.cursor.execute(
            "INSERT INTO subjects(subject_code,subject_title,units) VALUES(?,?,?)",
            ("DATA101", "Data Test", 3)
        ).lastrowid
        self.curriculum_id = self.cursor.execute(
            """INSERT INTO curriculum_subjects
               (program_id,subject_id,year_level,semester) VALUES(
                   (SELECT program_id FROM programs WHERE program_code='BSCpE'),
                   ?, '1st Year', 'First Semester')""",
            (self.subject_id,)
        ).lastrowid
        self.student_subject_id = self.cursor.execute(
            """INSERT INTO student_subjects
               (student_record_id,curriculum_subject_id,academic_period_id)
               VALUES(?,?,?)""",
            (self.student_record_id, self.curriculum_id, self.period_id)
        ).lastrowid
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.patch.stop()
        self.temp_dir.cleanup()

    def test_lrn_must_be_twelve_digits_and_unique(self):
        self.cursor.execute(
            "INSERT INTO student_profile_details(user_id,student_name,lrn) VALUES(?,?,?)",
            (self.user_id, "Original Student", "123456789012")
        )
        self.connection.commit()

        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Second Student", "student.data2@example.test", "hash", "Student")
        )
        second_user = self.cursor.lastrowid
        with self.assertRaisesRegex(sqlite3.IntegrityError, "LRN must be 12 digits and unique"):
            self.cursor.execute(
                "INSERT INTO student_profile_details(user_id,lrn) VALUES(?,?)",
                (second_user, "123456789012")
            )
        self.connection.rollback()

    def test_profile_upsert_can_retain_own_lrn(self):
        self.cursor.execute(
            "INSERT INTO student_profile_details(user_id,student_name,lrn,home_address) VALUES(?,?,?,?)",
            (self.user_id, "Original Student", "123456789012", "Old address")
        )
        self.connection.commit()

        # Match the production save path: INSERT ... ON CONFLICT DO UPDATE.
        self.cursor.execute("""
            INSERT INTO student_profile_details(user_id,student_name,lrn,home_address)
            VALUES(?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET
                student_name=excluded.student_name,
                lrn=excluded.lrn,
                home_address=excluded.home_address
        """, (
            self.user_id, "UPDATED STUDENT", "123456789012", "New address"
        ))
        self.connection.commit()

        saved = self.cursor.execute(
            "SELECT lrn,home_address FROM student_profile_details WHERE user_id=?",
            (self.user_id,)
        ).fetchone()
        self.assertEqual(saved, ("123456789012", "New address"))

    def test_profile_name_is_synchronized_with_account_name(self):
        self.cursor.execute(
            "INSERT INTO student_profile_details(user_id,student_name) VALUES(?,?)",
            (self.user_id, "UPDATED STUDENT")
        )
        self.connection.commit()
        self.assertEqual(
            self.cursor.execute(
                "SELECT full_name FROM users WHERE user_id=?", (self.user_id,)
            ).fetchone()[0],
            "UPDATED STUDENT"
        )
        self.cursor.execute(
            "UPDATE users SET full_name=? WHERE user_id=?",
            ("MASTER NAME", self.user_id)
        )
        self.connection.commit()
        self.assertEqual(
            self.cursor.execute(
                "SELECT student_name FROM student_profile_details WHERE user_id=?",
                (self.user_id,)
            ).fetchone()[0],
            "MASTER NAME"
        )

    def test_grade_migration_splits_numeric_and_symbolic_marks(self):
        self.cursor.execute(
            "INSERT INTO grades(student_subject_id,final_grade) VALUES(?,?)",
            (self.student_subject_id, "1.25")
        )
        grade_id = self.cursor.lastrowid
        _migration_202612_student_data_management(self.connection)
        self.connection.commit()
        row = self.cursor.execute(
            "SELECT final_grade_numeric,final_grade_symbol FROM grades WHERE grade_id=?",
            (grade_id,)
        ).fetchone()
        self.assertEqual(row[0], 1.25)
        self.assertIsNone(row[1])

    def test_grade_migration_preserves_non_numeric_marks_as_codes(self):
        self.cursor.execute(
            "INSERT INTO grades(student_subject_id,final_grade) VALUES(?,?)",
            (self.student_subject_id, "inc")
        )
        grade_id = self.cursor.lastrowid
        _migration_202612_student_data_management(self.connection)
        self.connection.commit()
        row = self.cursor.execute(
            "SELECT final_grade_numeric,final_grade_symbol FROM grades WHERE grade_id=?",
            (grade_id,)
        ).fetchone()
        self.assertIsNone(row[0])
        self.assertEqual(row[1], "INC")


if __name__ == "__main__":
    unittest.main(verbosity=2)
