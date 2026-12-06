"""Authorization tests for Program Chair curriculum and prerequisite lookups."""

import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChair import get_curriculum_with_prerequisites


class ProgramChairCurriculumScopeTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:chair_curriculum_scope_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL,
                program_id INTEGER NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT NOT NULL
            );

            INSERT INTO users(user_id, role) VALUES (7, 'Program Chair');
            INSERT INTO users(user_id, role) VALUES (8, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO programs VALUES (2, 'BSECE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO program_chairs VALUES (8, 1);
            INSERT INTO students VALUES (101, 'BSCpE');
            INSERT INTO students VALUES (102, 'BSECE');
        """)
        self.connection.commit()

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        self.connection_patcher = patch(
            "BE_ProgramChair.connect_db",
            side_effect=open_test_connection
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)

    def tearDown(self):
        self.connection.close()

    @patch("BE_ProgramChair.get_program_chair_curriculum")
    @patch("BE_ProgramChair.check_subject_prerequisites")
    def test_chair_cannot_read_prerequisites_for_another_program(
        self, prerequisite_check, get_curriculum
    ):
        ok, message = get_curriculum_with_prerequisites(7, 102)
        self.assertFalse(ok)
        self.assertIn("outside your assigned program", message)
        get_curriculum.assert_not_called()
        prerequisite_check.assert_not_called()

    @patch("BE_ProgramChair.get_program_chair_curriculum")
    @patch("BE_ProgramChair.check_subject_prerequisites")
    def test_non_chair_role_is_denied_even_if_assignment_row_exists(
        self, prerequisite_check, get_curriculum
    ):
        ok, message = get_curriculum_with_prerequisites(8, 101)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)
        get_curriculum.assert_not_called()
        prerequisite_check.assert_not_called()

    @patch("BE_ProgramChair.get_program_chair_curriculum")
    @patch("BE_ProgramChair.check_subject_prerequisites")
    def test_chair_can_read_prerequisites_for_assigned_program(
        self, prerequisite_check, get_curriculum
    ):
        curriculum = [
            (11, "CPE101", "Intro to CpE", 3, "1st Year", "First Semester",
             "", "", 1)
        ]
        get_curriculum.return_value = (True, curriculum)
        prerequisite_check.return_value = []

        ok, result = get_curriculum_with_prerequisites(7, 101)

        self.assertTrue(ok)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["subject_code"], "CPE101")
        get_curriculum.assert_called_once_with(7)
        prerequisite_check.assert_called_once_with(101, 11)

    @patch("BE_ProgramChair.get_program_chair_curriculum")
    def test_missing_student_is_denied(self, get_curriculum):
        ok, message = get_curriculum_with_prerequisites(7, 999)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)
        get_curriculum.assert_not_called()


    def test_curriculum_lookup_reports_database_error_and_propagates_empty_curriculum(self):
        self.connection.execute("DROP TABLE students")
        self.connection.commit()
        ok, message = get_curriculum_with_prerequisites(7, 101)
        self.assertFalse(ok)
        self.assertIn("Unable to verify Program Chair access", message)

        self.connection.execute("CREATE TABLE students (student_record_id INTEGER PRIMARY KEY, program TEXT NOT NULL)")
        self.connection.execute("INSERT INTO students VALUES (101, 'BSCpE')")
        self.connection.commit()
        with patch(
            "BE_ProgramChair.get_program_chair_curriculum",
            return_value=(False, "Curriculum lookup failed."),
        ):
            ok, message = get_curriculum_with_prerequisites(7, 101)
        self.assertFalse(ok)
        self.assertEqual(message, "Curriculum lookup failed.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
