"""Tests for Registrar enrollment-request listing and detail queries."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class RegistrarEnrollmentRequestQueryTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:registrar_request_queries_{id(self)}?mode=memory&cache=shared"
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
                program_code TEXT NOT NULL
            );
            CREATE TABLE registrar_assignments (
                assignment_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program_id INTEGER NOT NULL,
                slot TEXT NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                student_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                student_classification TEXT,
                status TEXT NOT NULL,
                submitted_at TEXT,
                verification_notes TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                previous_student_subject_id INTEGER,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                student_reported_instructor TEXT,
                previous_school_year TEXT,
                previous_semester TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                instructor_name TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            INSERT INTO users VALUES
                (1, 'Admin', 'Active', 'Admin User'),
                (2, 'Registrar', 'Active', 'Registrar User'),
                (3, 'Student', 'Active', 'Student User'),
                (4, 'Admin', 'Inactive', 'Inactive Admin');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO students VALUES
                (100, 'MPC-100', 3, 'BSCpE', '2nd Year'),
                (101, 'MPC-101', 3, 'BSCpE', '1st Year');
            INSERT INTO academic_periods VALUES
                (10, '2026-2027', 'First Semester');
            INSERT INTO enrollment_requests VALUES
                (500, 100, 10, 'Regular', '2nd Year',
                 'Pending Verification', '2026-12-01 10:00:00', NULL),
                (501, 101, 10, 'Irregular', 'Irregular',
                 'Rejected', '2026-12-02 10:00:00', 'Please review.');
            INSERT INTO student_subjects VALUES (900, 'Previous Instructor');
            INSERT INTO enrollment_request_subjects VALUES
                (1, 500, 900, 'MATH101', 'College Algebra',
                 'Reported Instructor', '2025-2026', 'First Semester');
            INSERT INTO enrollments VALUES
                (700, 100, 10, 'Pending');
        """)
        self.anchor.commit()

        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.ensure_patcher = patch("BE_EnrollmentRequests._ensure_request_tables")
        self.access_patcher = patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(True, ""),
        )
        for patcher in (
            self.connection_patcher, self.ensure_patcher, self.access_patcher
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_invalid_pagination_settings_are_rejected(self):
        for page, page_size in (("bad", 10), (1, "bad")):
            with self.subTest(page=page, page_size=page_size):
                ok, message = workflow.get_registrar_enrollment_requests(
                    1, page=page, page_size=page_size
                )
                self.assertFalse(ok)
                self.assertEqual(message, "Invalid page settings.")

    def test_inactive_or_non_admin_account_cannot_list_requests(self):
        for user_id in (3, 4, 999):
            with self.subTest(user_id=user_id):
                ok, message = workflow.get_registrar_enrollment_requests(user_id)
                self.assertFalse(ok)
                self.assertEqual(message, "Access denied.")

    def test_admin_can_list_requests_with_pagination(self):
        ok, result = workflow.get_registrar_enrollment_requests(
            1, page=1, page_size=1
        )
        self.assertTrue(ok, result)
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["page"], 1)
        self.assertEqual(result["page_size"], 1)
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(result["rows"][0][0], 501)

    def test_admin_status_filter_and_page_values_are_normalized(self):
        ok, result = workflow.get_registrar_enrollment_requests(
            1, status="Pending Verification", page=0, page_size=100
        )
        self.assertTrue(ok, result)
        self.assertEqual(result["page"], 1)
        self.assertEqual(result["page_size"], 50)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["rows"][0][0], 500)

    def test_request_details_include_enrollment_and_subject_information(self):
        ok, result = workflow.get_enrollment_request_details(1, 500)
        self.assertTrue(ok, result)
        self.assertEqual(result["request"][0], 500)
        self.assertEqual(result["request"][3], "2nd Year")
        self.assertEqual(result["request"][8], "Pending")
        self.assertEqual(
            result["subjects"],
            [(1, 900, "MATH101", "College Algebra",
              "Reported Instructor", "Previous Instructor",
              "2025-2026", "First Semester")],
        )

    def test_request_details_reject_inactive_account_and_missing_request(self):
        denied, denied_message = workflow.get_enrollment_request_details(4, 500)
        missing, missing_message = workflow.get_enrollment_request_details(1, 999)
        self.assertFalse(denied)
        self.assertEqual(denied_message, "Access denied.")
        self.assertFalse(missing)
        self.assertEqual(missing_message, "Enrollment request not found.")

    def test_request_details_respect_registrar_assignment(self):
        with patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(False, "Outside assigned route."),
        ):
            ok, message = workflow.get_enrollment_request_details(2, 500)
        self.assertFalse(ok)
        self.assertEqual(message, "Outside assigned route.")

    def test_request_details_report_database_errors(self):
        with patch(
            "BE_EnrollmentRequests._ensure_request_tables",
            side_effect=sqlite3.OperationalError("simulated query failure"),
        ):
            ok, message = workflow.get_enrollment_request_details(1, 500)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_registrar_without_assignment_cannot_list_enrollment_requests(self):
        ok, message = workflow.get_registrar_enrollment_requests(2)
        self.assertFalse(ok)
        self.assertEqual(
            message,
            "Access denied. No Registrar program and slot are assigned.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
