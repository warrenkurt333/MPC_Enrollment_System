"""Regression tests for enrollment request workflow scenarios."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class StudentEnrollmentSubmissionScenarioTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:enrollment_scenarios_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL DEFAULT 'Student',
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                academic_status TEXT NOT NULL DEFAULT 'Continuing',
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT NOT NULL,
                semester TEXT NOT NULL
            );
            CREATE TABLE enrollment_control (
                control_id INTEGER PRIMARY KEY,
                is_open INTEGER NOT NULL,
                year_levels TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE document_requirements (
                requirement_id INTEGER PRIMARY KEY,
                is_active INTEGER NOT NULL DEFAULT 1,
                is_required INTEGER NOT NULL DEFAULT 1,
                program_id INTEGER,
                year_level TEXT,
                academic_period_id INTEGER
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                year_level TEXT,
                semester TEXT,
                display_order INTEGER
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                status TEXT,
                created_at TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                student_classification TEXT,
                status TEXT NOT NULL DEFAULT 'Pending Verification',
                submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                verified_by INTEGER,
                verified_at TEXT,
                verification_notes TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                previous_student_subject_id INTEGER,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                student_reported_instructor TEXT,
                previous_school_year TEXT,
                previous_semester TEXT,
                previous_grade TEXT,
                previous_grade_released INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users (user_id, role) VALUES (100, 'Student');
            INSERT INTO students (student_record_id, user_id, program, year_level)
            VALUES (10, 100, 'BSCpE', '1st Year');
            INSERT INTO academic_periods VALUES (20, '2026-2027', 'First Semester');
        """)

        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True)
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)

        for target in (
            "BE_EnrollmentRequests._ensure_request_tables",
            "BE_EnrollmentRequests._ensure_enrollment_control_table",
        ):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.student_context_patcher = patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(
                (10, "BSCpE", "1st Year"),
                (20, "2026-2027", "First Semester"),
                None,
            ),
        )
        self.student_context_patcher.start()
        self.addCleanup(self.student_context_patcher.stop)

        self.classification_patcher = patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("1st Year", False),
        )
        self.classification_patcher.start()
        self.addCleanup(self.classification_patcher.stop)

        self.curriculum_patcher = patch(
            "BE_EnrollmentRequests._find_student_curriculum_subject",
            return_value=(1, "MATH101", "College Algebra"),
        )
        self.curriculum_patcher.start()
        self.addCleanup(self.curriculum_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def _open_enrollment(self):
        self.connection.execute(
            "INSERT INTO enrollment_control VALUES (1, 1, '1st Year')"
        )
        self.connection.commit()

    def _subject_entry(self):
        return [{
            "subject_code": "MATH101",
            "instructor": "Instructor A",
            "school_year_start": "2024",
            "school_year_end": "2025",
            "semester": "First Semester",
        }]

    def test_student_cannot_submit_when_enrollment_is_closed(self):
        self.connection.execute(
            "INSERT INTO enrollment_control VALUES (1, 0, '')"
        )
        self.connection.commit()

        ok, message = workflow.submit_student_enrollment_request(
            100, "1st Year", self._subject_entry()
        )

        self.assertFalse(ok)
        self.assertIn("currently closed", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM enrollment_requests"
            ).fetchone()[0],
            0,
        )

    def test_student_cannot_submit_a_duplicate_request(self):
        self._open_enrollment()
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (student_record_id, academic_period_id, student_type,
                 student_classification, status)
            VALUES (10, 20, 'Regular', '1st Year', 'Pending Verification')
        """)
        self.connection.commit()

        ok, message = workflow.submit_student_enrollment_request(
            100, "1st Year", self._subject_entry()
        )

        self.assertFalse(ok)
        self.assertIn("already exists", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM enrollment_requests"
            ).fetchone()[0],
            1,
        )

    def test_rejected_request_cannot_be_resubmitted(self):
        self._open_enrollment()
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, student_classification, status,
                 verification_notes)
            VALUES (502, 10, 20, 'Regular', '1st Year', 'Rejected',
                    'Registrar rejected this request.')
        """)
        self.connection.execute("""
            INSERT INTO enrollment_request_subjects
                (request_id, subject_code, subject_title,
                 student_reported_instructor)
            VALUES (502, 'OLD101', 'Existing Subject', 'Original Instructor')
        """)
        self.connection.commit()

        ok, message = workflow.submit_student_enrollment_request(
            100, "1st Year", self._subject_entry()
        )

        self.assertFalse(ok)
        self.assertIn("already exists", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 502"
            ).fetchone()[0],
            "Rejected",
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT subject_code, student_reported_instructor "
                "FROM enrollment_request_subjects WHERE request_id = 502"
            ).fetchall(),
            [("OLD101", "Original Instructor")],
        )

    def test_correction_resubmission_does_not_overwrite_changed_status(self):
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, student_classification, status)
            VALUES (501, 10, 20, 'Regular', '1st Year', 'For Correction')
        """)
        self.connection.execute("""
            INSERT INTO enrollment_request_subjects
                (request_id, subject_code, subject_title,
                 student_reported_instructor)
            VALUES (501, 'OLD101', 'Existing Subject', 'Original Instructor')
        """)
        self.connection.commit()

        def change_request_status_during_archive(_cursor, _request_id):
            self.connection.execute("""
                UPDATE enrollment_requests
                SET status = 'Rejected'
                WHERE request_id = 501
            """)
            self.connection.commit()

        with patch(
            "BE_EnrollmentRequests._archive_enrollment_request_revision",
            side_effect=change_request_status_during_archive,
        ):
            ok, message = workflow.submit_student_enrollment_request(
                100, "1st Year", self._subject_entry()
            )

        self.assertFalse(ok)
        self.assertIn("no longer awaiting correction", message.lower())
        row = self.connection.execute("""
            SELECT status FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(row[0], "Rejected")
        subjects = self.connection.execute("""
            SELECT subject_code, student_reported_instructor
            FROM enrollment_request_subjects WHERE request_id = 501
        """).fetchall()
        self.assertEqual(subjects, [("OLD101", "Original Instructor")])

    def test_failed_subject_save_rolls_back_new_request(self):
        self._open_enrollment()
        self.connection.execute("""
            CREATE TRIGGER reject_subject_insert
            BEFORE INSERT ON enrollment_request_subjects
            BEGIN
                SELECT RAISE(ABORT, 'simulated subject save failure');
            END;
        """)
        self.connection.commit()

        ok, message = workflow.submit_student_enrollment_request(
            100, "1st Year", self._subject_entry()
        )

        self.assertFalse(ok)
        self.assertIn("Database error", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM enrollment_requests"
            ).fetchone()[0],
            0,
            "The request header must also be rolled back.",
        )


class RegistrarRequestReviewScenarioTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:registrar_review_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                verified_by INTEGER,
                verified_at TEXT,
                verification_notes TEXT
            );
            INSERT INTO users (user_id, role) VALUES (2, 'Registrar');
            INSERT INTO users (user_id, role) VALUES (3, 'Student');
            INSERT INTO enrollment_requests
                (request_id, student_record_id, status)
            VALUES (501, 10, 'Pending Verification');
        """)

        patcher = patch("BE_EnrollmentRequests.connect_db",
                        side_effect=lambda: sqlite3.connect(self.db_uri, uri=True))
        patcher.start()
        self.addCleanup(patcher.stop)

        patcher = patch("BE_EnrollmentRequests._ensure_request_tables")
        patcher.start()
        self.addCleanup(patcher.stop)

        patcher = patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(True, ""),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_registrar_can_approve_request_for_grade_processing(self):
        ok, message = workflow.review_enrollment_request(
            2, 501, "Pending Grades"
        )

        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT status, verified_by
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(row, ("Pending Grades", 2))

    def test_registrar_can_reject_request_with_reason(self):
        ok, message = workflow.review_enrollment_request(
            2, 501, "Rejected", "Submitted information needs review."
        )

        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT status, verification_notes
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(
            row, ("Rejected", "Submitted information needs review.")
        )

    def test_registrar_can_return_request_for_correction(self):
        ok, message = workflow.review_enrollment_request(
            2, 501, "For Correction", "Please correct the submitted details."
        )

        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT status, verification_notes
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(
            row, ("For Correction", "Please correct the submitted details.")
        )

    def test_registrar_cannot_review_request_outside_assigned_scope(self):
        with patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(False, "Access denied for this assignment."),
        ):
            ok, message = workflow.review_enrollment_request(
                2, 501, "Pending Grades"
            )

        self.assertFalse(ok)
        self.assertIn("Access denied", message)
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 501"
        ).fetchone()[0]
        self.assertEqual(status, "Pending Verification")

    def test_registrar_review_does_not_overwrite_a_concurrent_status_change(self):
        def change_status_before_update(_cursor, _user_id, _student_id, request_id=None):
            self.connection.execute("""
                UPDATE enrollment_requests
                SET status = 'Rejected'
                WHERE request_id = ?
            """, (request_id,))
            self.connection.commit()
            return True, ""

        with patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            side_effect=change_status_before_update,
        ):
            ok, message = workflow.review_enrollment_request(
                2, 501, "Pending Grades"
            )

        self.assertFalse(ok)
        self.assertIn("changed while it was being reviewed", message)
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 501"
        ).fetchone()[0]
        self.assertEqual(status, "Rejected")

    def test_non_registrar_cannot_review_request(self):
        ok, message = workflow.review_enrollment_request(
            3, 501, "Pending Grades"
        )

        self.assertFalse(ok)
        self.assertIn("Only Admin or Registrar", message)
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 501"
        ).fetchone()[0]
        self.assertEqual(status, "Pending Verification")


if __name__ == "__main__":
    unittest.main(verbosity=2)
