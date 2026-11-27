import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import get_student_curriculum_grades
from BE_Grades import set_student_subject_drop


class CurriculumGradeRetentionTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:curriculum_grade_retention_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                units INTEGER NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                semester TEXT NOT NULL,
                prerequisite TEXT,
                corequisite TEXT,
                display_order INTEGER
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Enrolled'
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                previous_grade_released INTEGER,
                subject_code TEXT NOT NULL,
                previous_grade TEXT
            );

            INSERT INTO students VALUES (10, 100, 'BSCpE');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES (1, 'CPE101', 'Intro to Computing', 3);
            INSERT INTO curriculum_subjects VALUES (
                101, 1, 1, '1st Year', 'First Semester', NULL, NULL, 1
            );
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_Curriculum.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_original_5_is_preserved_after_successful_retake(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at)
            VALUES
                (1001, 10, 101, 1, '2026-01-10 09:00:00'),
                (1002, 10, 101, 2, '2026-06-10 09:00:00');
            INSERT INTO grades VALUES
                (2001, 1001, '5.00', 1),
                (2002, 1002, '2.50', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][9], '5.00')

    def test_single_released_attempt_still_displays_its_grade(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at)
            VALUES (1001, 10, 101, 1, '2026-01-10 09:00:00');
            INSERT INTO grades VALUES (2001, 1001, '3.00', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][9], '3.00')


    def test_dropped_attempt_is_treated_as_empty(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at, status)
            VALUES (1001, 10, 101, 1, '2026-01-10 09:00:00', 'DROP');
            INSERT INTO grades VALUES (2001, 1001, '5.00', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0][9])

    def test_dropped_attempt_suppresses_previous_grade_fallback(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at, status)
            VALUES (1001, 10, 101, 1, '2026-01-10 09:00:00', 'DROP');
            INSERT INTO enrollment_requests VALUES (3001, 10, 'Grades Released');
            INSERT INTO enrollment_request_subjects VALUES
                (4001, 3001, 1, 'CPE101', '2.50');
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertIsNone(rows[0][9])

    def test_dropped_attempt_does_not_hide_a_separate_valid_attempt(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at, status)
            VALUES
                (1001, 10, 101, 1, '2026-01-10 09:00:00', 'DROP'),
                (1002, 10, 101, 2, '2026-06-10 09:00:00', 'Enrolled');
            INSERT INTO grades VALUES
                (2001, 1001, '5.00', 1),
                (2002, 1002, '2.50', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(rows[0][9], '2.50')


class SubjectDropBackendTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:subject_drop_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, role TEXT NOT NULL);
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT,
                year_level TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL
            );
            INSERT INTO users VALUES (7, 'Admin');
            INSERT INTO students VALUES (10, 'BSCpE', '1st Year');
            INSERT INTO student_subjects VALUES (100, 10, 101, 3, 'For Assessment');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch("BE_Grades.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_marks_only_the_selected_subject_as_drop(self):
        ok, message = set_student_subject_drop(100, 7)
        self.assertTrue(ok, message)
        row = self.connection.execute(
            "SELECT status FROM student_subjects WHERE student_subject_id = 100"
        ).fetchone()
        self.assertEqual(row[0], "DROP")

    def test_released_grade_cannot_be_marked_as_drop(self):
        self.connection.execute(
            "INSERT INTO grades VALUES (1, 100, '2.50', 1)"
        )
        self.connection.commit()
        ok, message = set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertIn("released grade", message.lower())
        row = self.connection.execute(
            "SELECT status FROM student_subjects WHERE student_subject_id = 100"
        ).fetchone()
        self.assertEqual(row[0], "For Assessment")


if __name__ == "__main__":
    unittest.main(verbosity=2)
