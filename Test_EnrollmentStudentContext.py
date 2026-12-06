"""Student enrollment context and correction-request read tests."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class StudentEnrollmentContextReadTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:student_context_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program TEXT,
                year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollment_control (
                control_id INTEGER PRIMARY KEY,
                is_open INTEGER NOT NULL DEFAULT 0,
                updated_by INTEGER,
                updated_at TEXT,
                academic_period_id INTEGER,
                year_levels TEXT DEFAULT ''
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                status TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                student_type TEXT,
                student_classification TEXT,
                status TEXT,
                submitted_at TEXT,
                verification_notes TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                curriculum_subject_id INTEGER,
                instructor_name TEXT
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                subject_id INTEGER,
                display_order INTEGER
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT,
                subject_title TEXT
            );

            INSERT INTO users VALUES (100, 'Student', 'Active');
            INSERT INTO students VALUES (10, 100, 'BSCpE', '2nd Year');
            INSERT INTO academic_periods VALUES
                (20, '2026-2027', 'First Semester'),
                (19, '2025-2026', 'Second Semester');
            INSERT INTO enrollment_control
                (control_id, is_open, academic_period_id, year_levels)
            VALUES (1, 0, 20, '');
        """)
        self.patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.ensure_patcher = patch("BE_EnrollmentRequests._ensure_request_tables")
        self.ensure_patcher.start()
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def _add_previous_enrollment(self, with_subject=True, request_type="Regular"):
        self.anchor.execute("""
            INSERT INTO enrollments
                (enrollment_id, student_record_id, academic_period_id, status)
            VALUES (1, 10, 19, 'Enrolled')
        """)
        if request_type:
            self.anchor.execute("""
                INSERT INTO enrollment_requests
                    (request_id, student_record_id, academic_period_id,
                     student_type, status)
                VALUES (90, 10, 19, ?, 'Grades Released')
            """, (request_type,))
        if with_subject:
            self.anchor.executescript("""
                INSERT INTO curriculum_subjects
                    (curriculum_subject_id, subject_id, display_order)
                VALUES (30, 40, 1);
                INSERT INTO subjects VALUES (40, 'MATH101', 'College Algebra');
                INSERT INTO student_subjects
                    (student_subject_id, student_record_id, academic_period_id,
                     curriculum_subject_id, instructor_name)
                VALUES (50, 10, 19, 30, 'Instructor A');
            """)
        self.anchor.commit()

    def test_returns_student_and_current_period_when_no_prior_enrollment(self):
        with patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("2nd Year", False),
        ):
            ok, result = workflow.get_student_enrollment_context(100)

        self.assertTrue(ok, result)
        self.assertEqual(result["student_record_id"], 10)
        self.assertEqual(result["current_period"], (20, "2026-2027", "First Semester"))
        self.assertIsNone(result["previous_period"])
        self.assertEqual(result["required_student_type"], "Regular")
        self.assertEqual(result["allowed_student_types"], ("Regular",))
        self.assertFalse(result["enrollment_open"])
        self.assertEqual(result["previous_subjects"], [])

    def test_returns_student_not_found(self):
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(None, None, None),
        ):
            ok, message = workflow.get_student_enrollment_context(999)
        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found.")

    def test_returns_missing_current_period_message(self):
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=((10, "BSCpE", "2nd Year"), None, None),
        ):
            ok, message = workflow.get_student_enrollment_context(100)
        self.assertFalse(ok)
        self.assertEqual(message, "No academic period is configured.")

    def test_loads_previous_enrollment_type_and_subjects(self):
        self._add_previous_enrollment(with_subject=True)
        with patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("2nd Year", True),
        ):
            ok, result = workflow.get_student_enrollment_context(100)

        self.assertTrue(ok, result)
        self.assertEqual(result["previous_period"], (19, "2025-2026", "Second Semester"))
        self.assertEqual(result["previous_enrollment_type"], "Regular")
        self.assertTrue(result["has_previous_enrolled"])
        self.assertEqual(
            result["previous_subjects"],
            [(50, "MATH101", "College Algebra", "Instructor A")],
        )
        self.assertFalse(result["requires_manual_subject_history"])

    def test_previous_enrollment_without_subject_rows_requires_manual_history(self):
        self._add_previous_enrollment(with_subject=False, request_type="Irregular")
        with patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("Irregular", True),
        ):
            ok, result = workflow.get_student_enrollment_context(100)

        self.assertTrue(ok, result)
        self.assertEqual(result["previous_enrollment_type"], "Irregular")
        self.assertEqual(result["previous_subjects"], [])
        self.assertTrue(result["requires_manual_subject_history"])

    def test_correction_request_keeps_enrollment_open_even_when_control_is_closed(self):
        self.anchor.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, student_classification, status, submitted_at,
                 verification_notes)
            VALUES (70, 10, 20, 'Regular', '2nd Year', 'For Correction',
                    '2026-12-01', 'Please update the details.')
        """)
        self.anchor.commit()
        with patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("2nd Year", False),
        ):
            ok, result = workflow.get_student_enrollment_context(100)

        self.assertTrue(ok, result)
        self.assertTrue(result["enrollment_open"])
        self.assertEqual(
            result["existing_request"],
            (70, "Regular", "For Correction", "2026-12-01",
             "Please update the details.", "2nd Year"),
        )

    def test_open_control_returns_configured_year_levels(self):
        self.anchor.execute("""
            UPDATE enrollment_control
            SET is_open = 1, year_levels = '1st Year|2nd Year'
            WHERE control_id = 1
        """)
        self.anchor.commit()
        with patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("2nd Year", False),
        ):
            ok, result = workflow.get_student_enrollment_context(100)

        self.assertTrue(ok, result)
        self.assertTrue(result["enrollment_open"])
        self.assertEqual(result["open_year_levels"], ("1st Year", "2nd Year"))

    def test_irregular_classification_requires_irregular_student_type(self):
        with patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("Irregular", True),
        ):
            ok, result = workflow.get_student_enrollment_context(100)

        self.assertTrue(ok, result)
        self.assertEqual(result["required_student_type"], "Irregular")
        self.assertEqual(result["allowed_student_types"], ("Irregular",))


class StudentEnrollmentCorrectionReadTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:student_correction_read_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program TEXT,
                year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollment_control (
                control_id INTEGER PRIMARY KEY,
                is_open INTEGER DEFAULT 0,
                updated_by INTEGER,
                updated_at TEXT,
                academic_period_id INTEGER,
                year_levels TEXT DEFAULT ''
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                status TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                status TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER,
                previous_student_subject_id INTEGER,
                subject_code TEXT,
                subject_title TEXT,
                student_reported_instructor TEXT,
                previous_school_year TEXT,
                previous_semester TEXT
            );
            INSERT INTO users VALUES (100, 'Student', 'Active');
            INSERT INTO students VALUES (10, 100, 'BSCpE', '2nd Year');
            INSERT INTO academic_periods VALUES (20, '2026-2027', 'First Semester');
            INSERT INTO enrollment_control
                (control_id, is_open, academic_period_id, year_levels)
            VALUES (1, 0, 20, '');
        """)
        self.patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.ensure_patcher = patch("BE_EnrollmentRequests._ensure_request_tables")
        self.ensure_patcher.start()
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def _insert_request(self, status="For Correction"):
        self.anchor.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id, status)
            VALUES (80, 10, 20, ?)
        """, (status,))
        self.anchor.execute("""
            INSERT INTO enrollment_request_subjects
                (request_subject_id, request_id, previous_student_subject_id,
                 subject_code, subject_title, student_reported_instructor,
                 previous_school_year, previous_semester)
            VALUES (1, 80, 500, 'MATH101', 'College Algebra', 'Instructor A',
                    '2024-2025', 'First Semester')
        """)
        self.anchor.commit()

    def test_loads_saved_subject_entries_for_correction(self):
        self._insert_request()
        ok, result = workflow.get_student_enrollment_request_for_correction(100)
        self.assertTrue(ok, result)
        self.assertEqual(result["request_id"], 80)
        self.assertEqual(result["status"], "For Correction")
        self.assertEqual(
            result["subjects"],
            [(500, "MATH101", "College Algebra", "Instructor A",
              "2024-2025", "First Semester")],
        )

    def test_returns_not_found_when_student_or_period_is_missing(self):
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(None, None, None),
        ):
            ok, message = workflow.get_student_enrollment_request_for_correction(100)
        self.assertFalse(ok)
        self.assertEqual(
            message, "Student record or current academic period not found."
        )

    def test_returns_message_when_no_request_exists(self):
        ok, message = workflow.get_student_enrollment_request_for_correction(100)
        self.assertFalse(ok)
        self.assertEqual(message, "No enrollment request was found for correction.")

    def test_rejects_request_that_is_not_for_correction(self):
        self._insert_request(status="Pending Verification")
        ok, message = workflow.get_student_enrollment_request_for_correction(100)
        self.assertFalse(ok)
        self.assertEqual(
            message, "This enrollment request is not open for student correction."
        )


    def test_student_request_status_returns_current_request_and_handles_missing_context(self):
        self.anchor.execute("ALTER TABLE enrollment_requests ADD COLUMN student_type TEXT")
        self.anchor.execute("ALTER TABLE enrollment_requests ADD COLUMN submitted_at TEXT")
        self.anchor.execute("ALTER TABLE enrollment_requests ADD COLUMN verified_at TEXT")
        self.anchor.execute("ALTER TABLE enrollment_requests ADD COLUMN verification_notes TEXT")
        self.anchor.commit()
        self._insert_request(status="Pending Verification")
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(
                (10, "BSCpE", "2nd Year"),
                (20, "2026-2027", "First Semester"),
                None,
            ),
        ):
            result = workflow.get_student_enrollment_request_status(100)
        self.assertIsNotNone(result)
        self.assertEqual(result[0], 80)
        self.assertEqual(result[2], "Pending Verification")

        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(None, None, None),
        ):
            self.assertIsNone(workflow.get_student_enrollment_request_status(100))

    def test_student_request_status_returns_none_when_database_query_fails(self):
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=((10, "BSCpE", "2nd Year"), (20, "2026-2027", "First Semester"), None),
        ):
            self.anchor.execute("DROP TABLE enrollment_requests")
            self.anchor.commit()
            self.assertIsNone(workflow.get_student_enrollment_request_status(100))


if __name__ == "__main__":
    unittest.main(verbosity=2)
