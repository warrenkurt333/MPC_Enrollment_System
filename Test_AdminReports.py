import sqlite3
import unittest
from unittest.mock import patch

from BE_AdminReports import (
    get_admin_enrollment_export_rows,
    get_admin_report_data,
    get_admin_student_export_rows,
)


class AdminReportsTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:TestAdminReportspy_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL,
                program_name TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT NOT NULL,
                semester TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                status TEXT NOT NULL,
                submitted_at TEXT
            );
            INSERT INTO users(user_id, full_name, email, role) VALUES
                (1, 'Admin User', 'admin@example.com', 'Admin'),
                (2, 'Student User', 'student@example.com', 'Student'),
                (3, 'Registrar User', 'registrar@example.com', 'Registrar');
            INSERT INTO programs VALUES
                (1, 'BSCpE', 'Computer Engineering'),
                (2, 'BSECE', 'Electronics Engineering');
            INSERT INTO students VALUES
                (10, 2, 'S-001', 'BSCpE', '1st Year');
            INSERT INTO academic_periods VALUES
                (1, '2026-2027', 'First Semester');
            INSERT INTO enrollment_requests VALUES
                (100, 10, 1, 'Regular', 'Pending Verification', '2026-11-01');
        """)
        def open_test_connection():
            connection = sqlite3.connect(self.db_uri, uri=True)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        patcher = patch("BE_AdminReports.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_rejects_non_admin_report_access(self):
        ok, message = get_admin_report_data(3)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)
        ok, message = get_admin_student_export_rows(3)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_returns_summary_and_student_export_rows(self):
        ok, data = get_admin_report_data(1)
        self.assertTrue(ok, data)
        self.assertEqual(data["total_students"], 1)
        self.assertEqual(data["total_programs"], 2)
        self.assertEqual(data["by_program"], [("BSCpE", 1)])
        self.assertEqual(data["request_statuses"], [("Pending Verification", 1)])

        ok, rows = get_admin_student_export_rows(1)
        self.assertTrue(ok, rows)
        self.assertEqual(
            rows,
            [("S-001", "Student User", "student@example.com", "BSCpE", "1st Year")]
        )

    def test_returns_enrollment_export_rows(self):
        ok, rows = get_admin_enrollment_export_rows(1)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0:6], (
            "S-001", "Student User", "BSCpE", "1st Year",
            "Regular", "Pending Verification"
        ))

    def test_groups_legacy_program_aliases_together(self):
        self.connection.execute(
            "INSERT INTO users(user_id, full_name, email, role) "
            "VALUES (4, 'Second Student', 'second@example.com', 'Student')"
        )
        self.connection.execute(
            "INSERT INTO students VALUES (11, 4, 'S-002', 'BS CpE', '2nd Year')"
        )
        self.connection.commit()
        ok, data = get_admin_report_data(1)
        self.assertTrue(ok, data)
        self.assertEqual(data["by_program"], [("BSCpE", 2)])

    def test_inactive_admin_cannot_view_reports_or_export_data(self):
        self.connection.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 1"
        )
        self.connection.commit()

        for operation in (
            get_admin_report_data,
            get_admin_student_export_rows,
            get_admin_enrollment_export_rows,
        ):
            ok, message = operation(1)
            self.assertFalse(ok)
            self.assertIn("Admin authorization", message)


    def test_reports_include_enrollment_and_eaf_statuses_when_tables_exist(self):
        self.connection.executescript("""
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL
            );
            INSERT INTO enrollments VALUES (1, 'For Assessment');
            INSERT INTO enrollments VALUES (2, 'Enrolled');
            INSERT INTO enrollment_assessments VALUES (1, 'Released');
        """)
        self.connection.commit()

        ok, data = get_admin_report_data(1)

        self.assertTrue(ok, data)
        self.assertEqual(data["enrollment_statuses"], [
            ("Enrolled", 1), ("For Assessment", 1)
        ])
        self.assertEqual(data["eaf_statuses"], [("Released", 1)])
        self.assertEqual(data["by_year_level"], [("1st Year", 1)])

    def test_report_handles_absent_optional_status_tables(self):
        ok, data = get_admin_report_data(1)
        self.assertTrue(ok, data)
        self.assertEqual(data["enrollment_statuses"], [])
        self.assertEqual(data["eaf_statuses"], [])

    def test_enrollment_export_returns_empty_when_request_table_is_absent(self):
        self.connection.execute("DROP TABLE enrollment_requests")
        self.connection.commit()

        ok, rows = get_admin_enrollment_export_rows(1)

        self.assertTrue(ok, rows)
        self.assertEqual(rows, [])

    def test_student_export_returns_database_error_for_missing_student_table(self):
        self.connection.execute("DROP TABLE students")
        self.connection.commit()

        ok, message = get_admin_student_export_rows(1)

        self.assertFalse(ok)
        self.assertIn("Unable to export student records", message)

    def test_enrollment_export_returns_database_error_for_broken_join(self):
        self.connection.execute("DROP TABLE academic_periods")
        self.connection.commit()

        ok, message = get_admin_enrollment_export_rows(1)

        self.assertFalse(ok)
        self.assertIn("Unable to export enrollment records", message)

    def test_report_returns_database_error_when_required_table_is_missing(self):
        self.connection.execute("DROP TABLE students")
        self.connection.commit()

        ok, message = get_admin_report_data(1)

        self.assertFalse(ok)
        self.assertIn("Unable to generate reports", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
