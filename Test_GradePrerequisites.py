"""Focused tests for prerequisite checks used during subject selection."""

import sqlite3
import unittest
from unittest.mock import patch

from BE_Grades import check_subject_prerequisites


class GradePrerequisiteTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:grade_prerequisites_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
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
                prerequisite TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                subject_code TEXT NOT NULL,
                previous_grade TEXT,
                previous_grade_released INTEGER NOT NULL DEFAULT 0
            );

            INSERT INTO students VALUES (10, 'BSCpE', '2nd Year');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES
                (1, 'CPE101', 'Introduction to Computing'),
                (2, 'CPE201', 'Data Structures'),
                (3, 'CPE202', 'Computer Organization');
            INSERT INTO curriculum_subjects VALUES
                (101, 1, 1, NULL),
                (201, 1, 2, 'CPE101'),
                (202, 1, 3, '1st year standing');
        """)

        def connect_test_db():
            return sqlite3.connect(self.db_uri, uri=True)

        self.connect_patch = patch(
            "BE_Grades.connect_db", side_effect=connect_test_db
        )
        self.connect_patch.start()
        self.addCleanup(self.connect_patch.stop)

    def tearDown(self):
        self.connection.close()

    def _check(self, curriculum_subject_id=201, student_record_id=10):
        return check_subject_prerequisites(
            student_record_id, curriculum_subject_id
        )

    def _add_current_attempt(self, grade, released=1, status="Enrolled"):
        self.connection.execute("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id, status)
            VALUES (1, 10, 101, ?)
        """, (status,))
        self.connection.execute("""
            INSERT INTO grades
                (grade_id, student_subject_id, final_grade, is_released)
            VALUES (1, 1, ?, ?)
        """, (grade, released))
        self.connection.commit()

    def test_missing_student_or_target_subject_fails_closed(self):
        result = self._check(student_record_id=999)
        self.assertFalse(result[0]["satisfied"])
        self.assertEqual(result[0]["prerequisite"], "Student or subject not found")

    def test_subject_without_prerequisites_returns_empty_list(self):
        self.assertEqual(self._check(curriculum_subject_id=101), [])

    def test_year_standing_requirement_uses_students_current_year(self):
        result = self._check(curriculum_subject_id=202)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["satisfied"])
        self.assertIn("Year standing requirement satisfied", result[0]["message"])

    def test_released_passing_current_grade_satisfies_prerequisite(self):
        self._add_current_attempt("3.00", released=1)
        result = self._check()
        self.assertTrue(result[0]["satisfied"])
        self.assertEqual(result[0]["message"], "Prerequisite completed.")

    def test_unreleased_passing_current_grade_does_not_satisfy_prerequisite(self):
        self._add_current_attempt("2.00", released=0)
        self.assertFalse(self._check()[0]["satisfied"])

    def test_dropped_current_attempt_does_not_satisfy_prerequisite(self):
        self._add_current_attempt("1.25", released=1, status="DROP")
        self.assertFalse(self._check()[0]["satisfied"])

    def test_released_historical_passing_grade_satisfies_prerequisite(self):
        self.connection.executescript("""
            INSERT INTO enrollment_requests VALUES (50, 10);
            INSERT INTO enrollment_request_subjects
                (request_subject_id, request_id, subject_code,
                 previous_grade, previous_grade_released)
            VALUES (60, 50, 'CPE101', '2.50', 1);
        """)
        self.connection.commit()
        self.assertTrue(self._check()[0]["satisfied"])

    def test_unreleased_or_failing_historical_grade_does_not_satisfy_prerequisite(self):
        self.connection.executescript("""
            INSERT INTO enrollment_requests VALUES (50, 10);
            INSERT INTO enrollment_request_subjects
                (request_subject_id, request_id, subject_code,
                 previous_grade, previous_grade_released)
            VALUES
                (60, 50, 'CPE101', '2.50', 0),
                (61, 50, 'CPE101', '5.00', 1);
        """)
        self.connection.commit()
        self.assertFalse(self._check()[0]["satisfied"])

    def test_ambiguous_subject_title_is_not_assumed_to_be_a_match(self):
        self.connection.execute("""
            UPDATE curriculum_subjects
            SET prerequisite = 'Shared Subject'
            WHERE curriculum_subject_id = 201
        """)
        self.connection.execute("""
            INSERT INTO subjects VALUES (4, 'CPE103', 'Shared Subject')
        """)
        self.connection.execute("""
            INSERT INTO subjects VALUES (5, 'CPE104', 'Shared Subject')
        """)
        self.connection.execute("""
            INSERT INTO curriculum_subjects VALUES
                (103, 1, 4, NULL),
                (104, 1, 5, NULL)
        """)
        self.connection.commit()

        result = self._check()
        self.assertFalse(result[0]["satisfied"])
        self.assertIn("Ambiguous prerequisite title", result[0]["message"])

    def test_unresolved_prerequisite_is_reported_for_curriculum_review(self):
        self.connection.execute("""
            UPDATE curriculum_subjects
            SET prerequisite = 'UNKNOWN999'
            WHERE curriculum_subject_id = 201
        """)
        self.connection.commit()

        result = self._check()
        self.assertFalse(result[0]["satisfied"])
        self.assertIn("Unresolved prerequisite", result[0]["message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
