"""Regression tests for automatic student classification from prior-term grades."""
import sqlite3
import unittest

import BE_EnrollmentRequests as workflow


class StudentClassificationTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL
            );
            INSERT INTO enrollments VALUES (1, 10, 20, 'Enrolled');
        """)

    def tearDown(self):
        self.connection.close()

    def add_subject(self, subject_id, status="Enrolled", grade="2.00", released=1):
        self.connection.execute(
            "INSERT INTO student_subjects VALUES (?, 10, 20, ?)",
            (subject_id, status),
        )
        if grade is not None:
            self.connection.execute(
                "INSERT INTO grades (student_subject_id, final_grade, is_released) "
                "VALUES (?, ?, ?)",
                (subject_id, grade, released),
            )

    def classify(self):
        return workflow._determine_previous_term_classification(
            self.connection.cursor(), 10, 20
        )

    def test_no_previous_enrollment_is_irregular_pending_history_verification(self):
        self.assertEqual(
            workflow._determine_previous_term_classification(
                self.connection.cursor(), 10, 99
            ),
            ("Irregular", False),
        )

    def test_transferee_is_rejected_as_a_new_classification(self):
        success, message = workflow.submit_student_enrollment_request(
            10, "Transferee", []
        )
        self.assertFalse(success)
        self.assertIn("Regular or Irregular", message)

    def test_request_subjects_store_reported_academic_term(self):
        workflow._ensure_request_tables(self.connection.cursor())
        columns = {
            row[1]
            for row in self.connection.execute(
                "PRAGMA table_info(enrollment_request_subjects)"
            )
        }
        self.assertIn("previous_school_year", columns)
        self.assertIn("previous_semester", columns)

    def test_subject_code_lookup_ignores_case(self):
        self.connection.execute("""
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL
            )
        """)
        self.connection.execute(
            "INSERT INTO subjects VALUES (1, 'CPE101', 'Introduction to Computing')"
        )
        found = workflow._find_catalog_subject(
            self.connection.cursor(),
            workflow._normalize_subject_code("cpe101")
        )
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "CPE101")

    def test_subject_code_lookup_trims_outer_spaces(self):
        self.connection.execute("""
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL
            )
        """)
        self.connection.execute(
            "INSERT INTO subjects VALUES (1, 'CPE101', 'Introduction to Computing')"
        )
        code = workflow._normalize_subject_code("  CPE101  ")
        found = workflow._find_catalog_subject(self.connection.cursor(), code)
        self.assertIsNotNone(found)
        self.assertEqual(found[2], "Introduction to Computing")

    def test_unknown_subject_code_is_not_found_in_catalog(self):
        self.connection.execute("""
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL
            )
        """)
        found = workflow._find_catalog_subject(
            self.connection.cursor(),
            workflow._normalize_subject_code("UNKNOWN999")
        )
        self.assertIsNone(found)

    def test_all_subjects_released_and_passed_means_regular(self):
        self.add_subject(101, grade="1.75")
        self.add_subject(102, grade="3.00")
        self.assertEqual(self.classify(), ("Regular", True))

    def test_failed_or_inc_grade_means_irregular(self):
        self.add_subject(101, grade="2.00")
        self.add_subject(102, grade="5.00")
        self.assertEqual(self.classify(), ("Irregular", True))

    def test_missing_or_unreleased_grade_means_irregular(self):
        self.add_subject(101, grade="2.00")
        self.add_subject(102, grade=None)
        self.assertEqual(self.classify(), ("Irregular", True))

        self.connection.execute("DELETE FROM student_subjects")
        self.connection.execute("DELETE FROM grades")
        self.add_subject(103, grade="2.00", released=0)
        self.assertEqual(self.classify(), ("Irregular", True))

    def test_dropped_subject_or_empty_load_means_irregular(self):
        self.add_subject(101, status="DROP", grade=None)
        self.assertEqual(self.classify(), ("Irregular", True))

        self.connection.execute("DELETE FROM student_subjects")
        self.connection.execute("DELETE FROM grades")
        self.assertEqual(self.classify(), ("Irregular", True))


if __name__ == "__main__":
    unittest.main()
