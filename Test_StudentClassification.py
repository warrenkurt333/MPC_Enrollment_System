"""Regression tests for automatic student classification from prior-term grades."""
import sqlite3
import unittest

import BE_EnrollmentRequests as workflow
from BE_RegistrarAssignments import normalize_student_slot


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

    def classify(self, year_level="1st Year"):
        return workflow._determine_previous_term_classification(
            self.connection.cursor(), 10, 20, year_level
        )

    def test_no_previous_enrollment_preserves_profile_year_for_registrar_routing(self):
        # A 2nd Year student may report older 1st Year subjects. The absence
        # of a previous enrolled record must not route the request to 1st Year.
        classification = workflow._determine_previous_term_classification(
            self.connection.cursor(), 10, 99, "2nd Year"
        )
        self.assertEqual(classification, ("2nd Year", False))
        self.assertEqual(
            normalize_student_slot(classification[0], "2nd Year"),
            "2nd Year",
        )

        self.assertEqual(
            workflow._determine_previous_term_classification(
                self.connection.cursor(), 10, 99, "4th Year"
            ),
            ("4th Year", False),
        )

    def test_no_previous_period_preserves_profile_year(self):
        self.assertEqual(
            workflow._determine_previous_term_classification(
                self.connection.cursor(), 10, None, "2nd Year"
            ),
            ("2nd Year", False),
        )

    def test_latest_enrolled_term_uses_school_year_not_period_id(self):
        self.connection.executescript("""
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT NOT NULL,
                semester TEXT NOT NULL
            );
            INSERT INTO academic_periods VALUES
                (6, '2020-2021', 'First Semester'),
                (1, '2026-2027', 'First Semester'),
                (4, '2026-2027', 'Second Semester'),
                (5, '2027-2028', 'First Semester');
        """)
        self.connection.execute(
            "INSERT INTO enrollments VALUES (2, 10, 6, 'Enrolled')"
        )
        self.connection.execute(
            "INSERT INTO enrollments VALUES (3, 10, 1, 'Enrolled')"
        )
        found = workflow._get_latest_student_enrolled_period(
            self.connection.cursor(),
            10,
            (4, "2026-2027", "Second Semester"),
        )
        self.assertEqual(found, (1, "2026-2027", "First Semester"))

    def test_transferee_is_rejected_as_a_new_classification(self):
        success, message = workflow.submit_student_enrollment_request(
            10, "Transferee", []
        )
        self.assertFalse(success)
        self.assertIn("1st Year", message)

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
        request_columns = {
            row[1] for row in self.connection.execute(
                "PRAGMA table_info(enrollment_requests)"
            )
        }
        revision_columns = {
            row[1] for row in self.connection.execute(
                "PRAGMA table_info(enrollment_request_revision_history)"
            )
        }
        self.assertIn("student_classification", request_columns)
        self.assertIn("student_classification", revision_columns)

    def create_curriculum_catalog(self):
        self.connection.executescript("""
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL
            );
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES (1, 'MATH 1', 'Calculus 1');
            INSERT INTO subjects VALUES (2, 'CPE101', 'Introduction to Computing');
            INSERT INTO curriculum_subjects VALUES (1, 1, 1);
        """)

    def test_curriculum_subject_lookup_ignores_case(self):
        self.create_curriculum_catalog()
        found = workflow._find_student_curriculum_subject(
            self.connection.cursor(),
            "BSCpE",
            workflow._normalize_subject_code("math1")
        )
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "MATH 1")
        self.assertEqual(found[2], "Calculus 1")

    def test_curriculum_subject_lookup_trims_outer_spaces(self):
        self.create_curriculum_catalog()
        code = workflow._normalize_subject_code("  MATH 1  ")
        found = workflow._find_student_curriculum_subject(
            self.connection.cursor(), "BSCpE", code
        )
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "MATH 1")

    def test_curriculum_subject_lookup_ignores_internal_spaces(self):
        self.create_curriculum_catalog()
        code = workflow._normalize_subject_code("MATH1")
        found = workflow._find_student_curriculum_subject(
            self.connection.cursor(), "BSCpE", code
        )
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "MATH 1")

    def test_subject_outside_students_curriculum_is_not_valid(self):
        self.create_curriculum_catalog()
        # CPE101 exists in the master subject catalog, but is not in this
        # student's BSCpE curriculum checklist.
        found = workflow._find_student_curriculum_subject(
            self.connection.cursor(), "BSCpE", "CPE101"
        )
        self.assertIsNone(found)

    def test_unknown_subject_code_is_not_found_in_curriculum(self):
        self.create_curriculum_catalog()
        found = workflow._find_student_curriculum_subject(
            self.connection.cursor(), "BSCpE", "UNKNOWN999"
        )
        self.assertIsNone(found)

    def test_registrar_routing_accepts_each_year_level_classification(self):
        for year_level in ("1st Year", "2nd Year", "3rd Year", "4th Year"):
            self.assertEqual(
                normalize_student_slot(year_level, "1st Year"), year_level
            )
        self.assertEqual(
            normalize_student_slot("Irregular", "2nd Year"), "Irregular"
        )
        # Legacy requests still route through the student's saved year level.
        self.assertEqual(
            normalize_student_slot("Regular", "3rd Year"), "3rd Year"
        )

    def test_all_subjects_released_and_passed_uses_saved_profile_year_level(self):
        self.add_subject(101, grade="1.75")
        self.add_subject(102, grade="3.00")
        self.assertEqual(self.classify(), ("1st Year", True))
        self.assertEqual(
            workflow._determine_previous_term_classification(
                self.connection.cursor(), 10, 20, "2nd Year"
            ),
            ("2nd Year", True),
        )
        self.assertEqual(
            workflow._determine_previous_term_classification(
                self.connection.cursor(), 10, 20, "4th Year"
            ),
            ("4th Year", True),
        )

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
