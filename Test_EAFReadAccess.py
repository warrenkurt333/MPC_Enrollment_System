"""Focused tests for EAF validation and student read-access endpoints."""

import sqlite3
import unittest
from decimal import Decimal
from unittest.mock import patch

import BE_EAF as eaf


class EAFValidationAndReadAccessTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:eaf_read_access_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active',
                full_name TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL,
                program_name TEXT
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL,
                program_id INTEGER NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT,
                program TEXT,
                year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                upon_enrollment REAL DEFAULT 0,
                balance_payable REAL DEFAULT 0,
                released_at TEXT
            );
            INSERT INTO users(user_id, role, account_status, full_name) VALUES
                (1, 'Admin', 'Active', 'Admin User'),
                (2, 'Registrar', 'Active', 'Registrar User'),
                (3, 'Program Chair', 'Active', 'Chair User'),
                (4, 'Student', 'Active', 'Student User'),
                (5, 'Student', 'Inactive', 'Inactive Student');
            INSERT INTO programs(program_id, program_code, program_name)
                VALUES (10, 'BSCpE', 'Computer Engineering');
            INSERT INTO program_chairs(user_id, program_id) VALUES (3, 10);
            INSERT INTO students
                (student_record_id, user_id, student_id, program, year_level)
            VALUES
                (100, 4, '2026-0001', 'BS CpE', '1st Year'),
                (101, 5, '2026-0002', 'BSCpE', '1st Year');
            INSERT INTO academic_periods VALUES
                (20, '2026-2027', 'First Semester');
            INSERT INTO enrollments VALUES
                (30, 100, 20, 'Enrolled'),
                (31, 100, 20, 'For Assessment');
            INSERT INTO enrollment_assessments
                (assessment_id, enrollment_id, status, released_at)
            VALUES
                (40, 30, 'Released', '2026-12-01 10:00:00'),
                (41, 31, 'Draft', NULL);
        """)

        self.connection_patcher = patch.object(
            eaf, "connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.ensure_patcher = patch.object(eaf, "_ensure_eaf_tables")
        self.connection_patcher.start()
        self.ensure_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_money_accepts_and_rounds_valid_amount(self):
        self.assertEqual(eaf._money("125.678", "Fee amount"), Decimal("125.68"))
        self.assertEqual(eaf._money("", "Fee amount"), Decimal("0.00"))

    def test_money_rejects_invalid_negative_and_non_finite_values(self):
        for value in ("not-a-number", "-1.00", "NaN", "Infinity"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    eaf._money(value, "Fee amount")

    def test_authorized_registrar_accepts_active_admin_and_registrar_only(self):
        cursor = self.anchor.cursor()
        self.assertTrue(eaf._authorized_registrar(cursor, 1))
        self.assertTrue(eaf._authorized_registrar(cursor, 2))
        self.assertFalse(eaf._authorized_registrar(cursor, 3))
        self.assertFalse(eaf._authorized_registrar(cursor, 999))

    def test_program_chair_can_view_matching_program_with_normalized_code(self):
        allowed, message = eaf._program_chair_can_view_enrollment(
            self.anchor.cursor(), 3, 100
        )
        self.assertTrue(allowed, message)

    def test_program_chair_cannot_view_student_outside_assigned_program(self):
        self.anchor.execute(
            "UPDATE students SET program = 'BSECE' WHERE student_record_id = 100"
        )
        allowed, message = eaf._program_chair_can_view_enrollment(
            self.anchor.cursor(), 3, 100
        )
        self.assertFalse(allowed)
        self.assertIn("outside your assigned program", message)

    def test_program_chair_scope_rejects_missing_assignment_and_student(self):
        allowed, message = eaf._program_chair_can_view_enrollment(
            self.anchor.cursor(), 999, 100
        )
        self.assertFalse(allowed)
        self.assertIn("account not found", message)

        allowed, message = eaf._program_chair_can_view_enrollment(
            self.anchor.cursor(), 3, 999
        )
        self.assertFalse(allowed)
        self.assertEqual(message, "Student record not found.")

    def test_student_recent_released_eafs_returns_only_released_enrollments(self):
        ok, rows = eaf.get_student_recent_released_eafs(4)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0:2], (30, 40))

    def test_student_recent_released_eafs_clamps_limit_to_ten(self):
        self.anchor.executemany(
            "INSERT INTO enrollments VALUES (?, 100, 20, 'Enrolled')",
            [(100 + index,) for index in range(12)],
        )
        self.anchor.executemany(
            """INSERT INTO enrollment_assessments
               (assessment_id, enrollment_id, status, released_at)
               VALUES (?, ?, 'Released', '2026-12-02 10:00:00')""",
            [(200 + index, 100 + index) for index in range(12)],
        )
        self.anchor.commit()

        ok, rows = eaf.get_student_recent_released_eafs(4, limit=50)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 10)

    def test_student_read_endpoints_reject_unknown_or_inactive_accounts(self):
        ok, message = eaf.get_student_recent_released_eafs(999)
        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found.")

        ok, message = eaf.get_student_recent_released_eafs(5)
        self.assertFalse(ok)
        self.assertIn("inactive", message.lower())

        ok, message = eaf.get_student_released_eaf(5)
        self.assertFalse(ok)
        self.assertIn("inactive", message.lower())

    def test_student_released_eaf_returns_none_when_no_released_enrollment_matches(self):
        ok, result = eaf.get_student_released_eaf(4, enrollment_id=31)
        self.assertTrue(ok, result)
        self.assertIsNone(result)

    def test_student_released_eaf_returns_none_when_student_has_no_released_eaf(self):
        self.anchor.execute(
            "UPDATE enrollment_assessments SET status = 'Draft' WHERE assessment_id = 40"
        )
        self.anchor.commit()

        ok, result = eaf.get_student_released_eaf(4)
        self.assertTrue(ok, result)
        self.assertIsNone(result)


    def test_money_rejects_amounts_that_cannot_be_quantized(self):
        with self.assertRaisesRegex(ValueError, "too large to process"):
            eaf._money("1e999999", "Fee amount")

    def test_student_recent_released_eafs_rejects_invalid_limit_and_database_error(self):
        ok, message = eaf.get_student_recent_released_eafs(4, limit="not-a-number")
        self.assertFalse(ok)
        self.assertIn("Unable to load recent released EAFs", message)

        self.anchor.execute("DROP TABLE enrollment_assessments")
        self.anchor.commit()
        ok, message = eaf.get_student_recent_released_eafs(4)
        self.assertFalse(ok)
        self.assertIn("Unable to load recent released EAFs", message)

    def test_eaf_details_returns_database_error_when_subject_tables_are_unavailable(self):
        self.anchor.execute("""
            CREATE TABLE enrollment_subject_approvals (
                approval_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER,
                status TEXT,
                section_name TEXT
            )
        """)
        self.anchor.commit()

        with patch.object(
            eaf, "registrar_can_access_student", return_value=(True, "")
        ):
            ok, message = eaf.get_eaf_details(2, 30)
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_student_released_eaf_reports_database_error_for_missing_assessment_table(self):
        self.anchor.execute("DROP TABLE enrollment_assessments")
        self.anchor.commit()

        ok, message = eaf.get_student_released_eaf(4)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_registrar_eaf_queue_reports_database_error(self):
        self.anchor.execute("DROP TABLE academic_periods")
        self.anchor.commit()
        ok, message = eaf.get_registrar_recent_released_eafs(2)
        self.assertFalse(ok)
        self.assertIn("Unable to load recent released EAFs", message)


    def test_registrar_eaf_queue_rolls_back_when_query_schema_is_missing(self):
        def create_invalid_queue_schema(cursor):
            cursor.execute("DROP TABLE enrollments")
        with patch.object(eaf, "_ensure_eaf_tables", side_effect=create_invalid_queue_schema):
            ok, message = eaf.get_registrar_eaf_queue(2)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


if __name__ == "__main__":
    unittest.main()
