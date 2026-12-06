"""Regression tests for curriculum-based student classification eligibility."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class ClassificationEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT);
            CREATE TABLE students (student_record_id INTEGER PRIMARY KEY, user_id INTEGER, program TEXT);
            CREATE TABLE programs (program_id INTEGER PRIMARY KEY, program_code TEXT);
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY, program_id INTEGER,
                subject_id INTEGER, year_level TEXT, semester TEXT,
                display_order INTEGER, is_active INTEGER, is_required INTEGER
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY, subject_code TEXT, subject_title TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                curriculum_subject_id INTEGER, status TEXT, created_at TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY, student_subject_id INTEGER,
                final_grade TEXT, is_released INTEGER
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY, student_record_id INTEGER, status TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY, request_id INTEGER,
                subject_code TEXT, previous_grade TEXT, previous_grade_released INTEGER
            );
            INSERT INTO users VALUES (7, 'Student', 'Active');
            INSERT INTO students VALUES (70, 7, 'BSCpE');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES
                (1, 'MATH101', 'Mathematics 1'),
                (2, 'ENG101', 'English 1'),
                (3, 'MATH201', 'Mathematics 2'),
                (4, 'ENG201', 'English 2'),
                (5, 'OPTIONAL', 'Optional Subject'),
                (6, 'CPE301', 'Computer Engineering 3');
            INSERT INTO curriculum_subjects VALUES
                (101, 1, 1, 'First Year', 'First Semester', 1, 1, 1),
                (102, 1, 2, 'First Year', 'Second Semester', 2, 1, 1),
                (201, 1, 3, 'Second Year', 'First Semester', 3, 1, 1),
                (202, 1, 4, 'Second Year', 'Second Semester', 4, 1, 1),
                (301, 1, 6, 'Third Year', 'First Semester', 5, 1, 1),
                (999, 1, 5, 'First Year', 'First Semester', 6, 1, 0);
        """)

    def tearDown(self):
        self.db.close()

    def add_grade(self, curriculum_id, grade='2.00', released=1, status='Enrolled'):
        subject_id = self.db.execute(
            "SELECT COALESCE(MAX(student_subject_id), 0) + 1 FROM student_subjects"
        ).fetchone()[0]
        self.db.execute(
            "INSERT INTO student_subjects VALUES (?, 70, ?, ?, CURRENT_TIMESTAMP)",
            (subject_id, curriculum_id, status),
        )
        self.db.execute(
            "INSERT INTO grades VALUES (NULL, ?, ?, ?)",
            (subject_id, grade, released),
        )

    def eligibility(self, classification):
        return workflow._get_classification_missing_subjects(
            self.db.cursor(), 7, classification
        )

    def test_second_year_requires_first_year_first_and_second_semester(self):
        self.add_grade(101)
        result = self.eligibility('2nd Year')
        self.assertEqual(result['total'], 2)
        self.assertEqual([row['subject_code'] for row in result['missing']], ['ENG101'])
        self.add_grade(102)
        self.assertEqual(self.eligibility('2nd Year')['missing'], [])

    def test_third_year_requires_all_first_and_second_year_subjects(self):
        for curriculum_id in (101, 102, 201):
            self.add_grade(curriculum_id)
        result = self.eligibility('3rd Year')
        self.assertEqual(result['total'], 4)
        self.assertEqual([row['subject_code'] for row in result['missing']], ['ENG201'])

    def test_fourth_year_requires_all_first_second_and_third_year_subjects(self):
        for curriculum_id in (101, 102, 201, 202):
            self.add_grade(curriculum_id)
        result = self.eligibility('4th Year')
        self.assertEqual(result['total'], 5)
        self.assertEqual(
            [row['subject_code'] for row in result['missing']],
            ['CPE301'],
        )

    def test_unreleased_failed_and_dropped_subjects_do_not_qualify(self):
        self.add_grade(101)
        self.add_grade(102, grade='5.00')
        self.assertEqual(
            [row['subject_code'] for row in self.eligibility('2nd Year')['missing']],
            ['ENG101'],
        )
        self.db.execute("DELETE FROM grades")
        self.db.execute("DELETE FROM student_subjects")
        self.add_grade(101)
        self.add_grade(102, released=0)
        self.assertEqual(
            [row['subject_code'] for row in self.eligibility('2nd Year')['missing']],
            ['ENG101'],
        )


    def test_dropped_required_subject_does_not_qualify(self):
        self.add_grade(101)
        self.add_grade(102, status='DROP')
        result = self.eligibility('2nd Year')
        self.assertEqual(
            [row['subject_code'] for row in result['missing']],
            ['ENG101'],
        )

    def test_optional_subject_is_not_required_for_progression(self):
        self.add_grade(101)
        self.add_grade(102)
        result = self.eligibility('2nd Year')
        self.assertEqual(result['missing'], [])
        self.assertEqual(result['total'], 2)

    def test_first_year_and_irregular_have_no_prior_year_requirements(self):
        self.assertEqual(self.eligibility('1st Year')['total'], 0)
        self.assertEqual(self.eligibility('Irregular')['missing'], [])

    def test_first_year_is_blocked_but_irregular_is_allowed_when_released_grades_exist(self):
        self.add_grade(101, grade='5.00', released=1)

        first_year = self.eligibility('1st Year')
        self.assertIn('released grades', first_year['error'])
        self.assertEqual(first_year['existing_released_grades'], 1)

        irregular = self.eligibility('Irregular')
        self.assertIsNone(irregular['error'])
        self.assertEqual(irregular['missing'], [])

    def test_unreleased_grade_does_not_block_first_year_or_irregular(self):
        self.add_grade(101, released=0)
        self.assertIsNone(self.eligibility('1st Year')['error'])
        self.assertIsNone(self.eligibility('Irregular')['error'])


if __name__ == '__main__':
    unittest.main()
