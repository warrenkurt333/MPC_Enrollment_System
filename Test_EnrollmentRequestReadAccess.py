"""Read-access tests for enrollment request history and grade review endpoints."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class EnrollmentRequestReadAccessTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:request_read_access_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL,
                program_id INTEGER NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                student_reported_instructor TEXT,
                previous_grade TEXT,
                grade_encoded_at TEXT,
                previous_school_year TEXT,
                previous_semester TEXT,
                previous_grade_released INTEGER NOT NULL DEFAULT 0
            );

            INSERT INTO users(user_id, role, account_status) VALUES
                (1, 'Admin', 'Active'),
                (2, 'Program Chair', 'Active'),
                (3, 'Registrar', 'Active'),
                (4, 'Student', 'Active'),
                (5, 'Program Chair', 'Inactive');
            INSERT INTO programs(program_id, program_code) VALUES
                (10, 'BSCpE'), (20, 'BSECE');
            INSERT INTO program_chairs(user_id, program_id) VALUES
                (2, 10), (5, 10);
            INSERT INTO students(student_record_id, user_id, program, year_level)
            VALUES
                (100, 4, 'BSCpE', '2nd Year'),
                (101, 4, 'BSECE', '1st Year');
            INSERT INTO academic_periods VALUES
                (30, '2026-2027', 'First Semester');
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id, student_type, status)
            VALUES
                (500, 100, 30, 'Regular', 'Pending Grades'),
                (501, 101, 30, 'Regular', 'Previous Grades Encoded');
            INSERT INTO enrollment_request_subjects
                (request_subject_id, request_id, subject_code, subject_title,
                 student_reported_instructor, previous_grade, grade_encoded_at,
                 previous_school_year, previous_semester, previous_grade_released)
            VALUES
                (1, 500, 'MATH101', 'College Algebra', 'Instructor A', '2.00',
                 '2026-12-01 10:00:00', '2024-2025', 'First Semester', 1),
                (2, 500, 'ENG101', 'Communication Skills', 'Instructor B', NULL,
                 NULL, '2024-2025', 'Second Semester', 0),
                (3, 501, 'ECE101', 'Circuit Analysis', 'Instructor C', '1.75',
                 '2026-12-02 10:00:00', '2024-2025', 'First Semester', 1);
        """)
        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.ensure_patcher = patch("BE_EnrollmentRequests._ensure_request_tables")
        self.ensure_patcher.start()
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_admin_can_read_request_grade_subjects(self):
        ok, rows = workflow.get_enrollment_request_grade_subjects(1, 500)
        self.assertTrue(ok, rows)
        self.assertEqual([row[1] for row in rows], ['MATH101', 'ENG101'])

    def test_program_chair_can_read_subjects_in_assigned_program(self):
        ok, rows = workflow.get_enrollment_request_grade_subjects(2, 500)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 2)

    def test_program_chair_cannot_read_subjects_outside_assigned_program(self):
        ok, message = workflow.get_enrollment_request_grade_subjects(2, 501)
        self.assertFalse(ok)
        self.assertIn("outside your assigned program", message)

    def test_registrar_can_read_subjects_when_assignment_allows_request(self):
        with patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(True, ""),
        ):
            ok, rows = workflow.get_enrollment_request_grade_subjects(3, 500)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 2)

    def test_registrar_cannot_read_subjects_outside_assignment(self):
        with patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(False, "Access denied. This request is outside your assignment."),
        ):
            ok, message = workflow.get_enrollment_request_grade_subjects(3, 500)
        self.assertFalse(ok)
        self.assertIn("outside your assignment", message)

    def test_student_role_cannot_read_registrar_grade_review_data(self):
        ok, message = workflow.get_enrollment_request_grade_subjects(4, 500)
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

    def test_inactive_account_cannot_read_grade_subjects(self):
        ok, message = workflow.get_enrollment_request_grade_subjects(5, 500)
        self.assertFalse(ok)
        self.assertIn("inactive or unavailable", message)

    def test_missing_request_returns_not_found(self):
        ok, message = workflow.get_enrollment_request_grade_subjects(1, 999)
        self.assertFalse(ok)
        self.assertEqual(message, "Enrollment request not found.")

    def test_student_history_returns_grade_and_release_fields(self):
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=((100, "BSCpE", "2nd Year"), (30, "2026-2027", "First Semester"), None),
        ):
            rows = workflow.get_student_enrollment_history_grades(4)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0:4], ("MATH101", "College Algebra", "Instructor A", "2.00"))
        self.assertEqual(rows[0][6], 1)
        self.assertIsNone(rows[1][3])
        self.assertEqual(rows[1][6], 0)

    def test_student_history_is_empty_without_student_or_current_period(self):
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(None, None, None),
        ):
            self.assertEqual(workflow.get_student_enrollment_history_grades(4), [])


if __name__ == "__main__":
    unittest.main()
