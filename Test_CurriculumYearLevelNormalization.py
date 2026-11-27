import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import normalize_curriculum_year_level
from BE_Grades import assign_semester_subjects


class CurriculumYearLevelNormalizationTests(unittest.TestCase):
    def test_normalizes_ordinal_and_word_labels(self):
        cases = {
            "1st Year": "1st Year",
            "First Year": "1st Year",
            "2nd year": "2nd Year",
            "Second Year": "2nd Year",
            "3rd YEAR": "3rd Year",
            "Third Year": "3rd Year",
            "4th year": "4th Year",
            "Fourth Year": "4th Year",
            "Irregular": "Irregular",
            "Transferee": "Transferee",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(
                    normalize_curriculum_year_level(source),
                    expected
                )

    def test_preserves_unknown_labels_without_crashing(self):
        self.assertEqual(
            normalize_curriculum_year_level("Special Program"),
            "Special Program"
        )

    def test_handles_none_and_whitespace(self):
        self.assertEqual(normalize_curriculum_year_level(None), "")
        self.assertEqual(
            normalize_curriculum_year_level("  first year  "),
            "1st Year"
        )

    def test_semester_assignment_matches_legacy_curriculum_year_label(self):
        db_uri = f"file:curriculum_assignment_{id(self)}?mode=memory&cache=shared"
        anchor_connection = sqlite3.connect(db_uri, uri=True)
        anchor_connection.executescript("""
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT NOT NULL
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                semester TEXT NOT NULL,
                display_order INTEGER
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            INSERT INTO students VALUES (1, 'BS CpE');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO curriculum_subjects VALUES (
                101, 1, 'First Year', 'First Semester', 1
            );
        """)

        def open_test_connection():
            return sqlite3.connect(db_uri, uri=True)

        with patch("BE_Grades.connect_db", side_effect=open_test_connection):
            success, message = assign_semester_subjects(
                1, 20261, "1st Year", "First Semester"
            )

        self.assertTrue(success, message)
        assigned = anchor_connection.execute(
            "SELECT curriculum_subject_id FROM student_subjects WHERE student_record_id = 1"
        ).fetchall()
        self.assertEqual(assigned, [(101,)])
        anchor_connection.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
