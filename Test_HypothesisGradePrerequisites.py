"""Property-based tests for subject prerequisite validation."""

import sqlite3
import unittest
from decimal import Decimal
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

from BE_Grades import check_subject_prerequisites


class HypothesisGradePrerequisiteTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = (
            f"file:hypothesis_grade_prerequisites_{id(self)}"
            "?mode=memory&cache=shared"
        )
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
                (2, 'CPE201', 'Data Structures');
            INSERT INTO curriculum_subjects VALUES
                (101, 1, 1, NULL),
                (201, 1, 2, 'CPE101');
        """)

        self.connect_patch = patch(
            "BE_Grades.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.connect_patch.start()
        self.addCleanup(self.connect_patch.stop)

    def tearDown(self):
        self.connection.close()

    def _add_grade(self, grade, released, status):
        # Hypothesis reuses this unittest instance across generated examples.
        # Reset the attempt so each example starts with a clean database state.
        self.connection.execute("DELETE FROM grades")
        self.connection.execute("DELETE FROM student_subjects")
        self.connection.execute("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id,
                 curriculum_subject_id, status)
            VALUES (1, 10, 101, ?)
        """, (status,))
        self.connection.execute("""
            INSERT INTO grades
                (grade_id, student_subject_id, final_grade, is_released)
            VALUES (1, 1, ?, ?)
        """, (str(grade), released))
        self.connection.commit()

    def _check(self):
        return check_subject_prerequisites(10, 201)[0]["satisfied"]

    @settings(max_examples=80, deadline=None)
    @given(
        grade=st.decimals(
            min_value=Decimal("1.00"),
            max_value=Decimal("3.00"),
            places=2,
            allow_nan=False,
            allow_infinity=False,
        ),
        released=st.sampled_from([0, 1]),
        status=st.sampled_from([
            "Enrolled", "For Assessment", "DROP", "Withdrawn"
        ]),
    )
    def test_passing_grade_satisfies_only_when_released_and_not_dropped(
        self, grade, released, status
    ):
        self._add_grade(grade, released, status)
        expected = released == 1 and status.upper() != "DROP"
        self.assertEqual(self._check(), expected)

    @settings(max_examples=80, deadline=None)
    @given(
        grade=st.one_of(
            st.decimals(
                min_value=Decimal("0.00"),
                max_value=Decimal("0.99"),
                places=2,
                allow_nan=False,
                allow_infinity=False,
            ),
            st.decimals(
                min_value=Decimal("3.01"),
                max_value=Decimal("5.00"),
                places=2,
                allow_nan=False,
                allow_infinity=False,
            ),
            st.sampled_from(["INC", "N/A", "", "invalid"]),
        )
    )
    def test_non_passing_or_non_numeric_grade_never_satisfies(
        self, grade
    ):
        self._add_grade(grade, released=1, status="Enrolled")
        self.assertFalse(self._check())

    @settings(max_examples=60, deadline=None)
    @given(student_record_id=st.integers(min_value=11, max_value=100000))
    def test_unknown_student_ids_fail_closed(self, student_record_id):
        result = check_subject_prerequisites(student_record_id, 201)
        self.assertEqual(len(result), 1)
        self.assertFalse(result[0]["satisfied"])
        self.assertEqual(
            result[0]["prerequisite"], "Student or subject not found"
        )

    @settings(max_examples=60, deadline=None)
    @given(curriculum_subject_id=st.integers(min_value=202, max_value=100000))
    def test_unknown_curriculum_subject_ids_fail_closed(
        self, curriculum_subject_id
    ):
        result = check_subject_prerequisites(10, curriculum_subject_id)
        self.assertEqual(len(result), 1)
        self.assertFalse(result[0]["satisfied"])
        self.assertEqual(
            result[0]["prerequisite"], "Student or subject not found"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
