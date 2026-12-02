"""Tests for prior subject attempts during Program Chair assignment."""

import sqlite3
import unittest

from BE_ProgramChairRules import _previously_passed_subject_violations


class PreviouslyPassedSubjectTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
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
                is_released INTEGER NOT NULL
            );
        """)
        self.subject = {
            "curriculum_subject_id": 101,
            "subject_code": "CPE101",
        }

    def tearDown(self):
        self.connection.close()

    def _add_attempt(self, grade, released=1, status="Enrolled"):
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

    def test_released_passing_grade_blocks_reenrollment(self):
        self._add_attempt("2.50")
        violations = _previously_passed_subject_violations(
            self.connection.cursor(), 10, [self.subject]
        )
        self.assertEqual(len(violations), 1)
        self.assertIn("already completed", violations[0])

    def test_failed_grade_remains_eligible_for_retake(self):
        self._add_attempt("5.00")
        self.assertEqual(
            _previously_passed_subject_violations(
                self.connection.cursor(), 10, [self.subject]
            ),
            []
        )

    def test_incomplete_grade_remains_eligible_for_completion(self):
        self._add_attempt("INC")
        self.assertEqual(
            _previously_passed_subject_violations(
                self.connection.cursor(), 10, [self.subject]
            ),
            []
        )

    def test_unreleased_passing_grade_does_not_count_as_completed(self):
        self._add_attempt("2.00", released=0)
        self.assertEqual(
            _previously_passed_subject_violations(
                self.connection.cursor(), 10, [self.subject]
            ),
            []
        )

    def test_dropped_passing_attempt_does_not_count_as_completed(self):
        self._add_attempt("2.00", status="DROP")
        self.assertEqual(
            _previously_passed_subject_violations(
                self.connection.cursor(), 10, [self.subject]
            ),
            []
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
