import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChairRecords import (
    get_enrollment_section_options,
    update_enrollment_section,
)


class ProgramChairEnrollmentSectionYearTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:program_chair_records_{id(self)}?mode=memory&cache=shared"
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
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL
            );
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                section_name TEXT NOT NULL
            );
            CREATE TABLE student_section_assignments (
                assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                section_id INTEGER NOT NULL,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                assigned_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_record_id, academic_period_id)
            );

            INSERT INTO users(user_id, role) VALUES (7, 'Program Chair');
            INSERT INTO users(user_id, role) VALUES (8, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 8, 'BSCpE', '1st Year');
            INSERT INTO enrollments VALUES (301, 101, 3);
            INSERT INTO program_sections VALUES
                (401, 1, 3, 'First Year', '1-1'),
                (402, 1, 3, 'Second Year', '2-1');
        """)

        def open_test_connection(*args, **kwargs):
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_ProgramChairRecords.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_inactive_program_chair_cannot_access_enrollment_options(self):
        self.connection.execute("UPDATE users SET account_status='Inactive' WHERE user_id=7")
        self.connection.commit()
        ok, message = get_enrollment_section_options(7, 301)
        self.assertFalse(ok)
        self.assertIn("not found", message.lower())

    def test_program_chair_cannot_access_another_program_enrollment(self):
        self.connection.executescript("""
            INSERT INTO programs VALUES (2, 'BSECE');
            INSERT INTO users(user_id, role) VALUES (9, 'Student');
            INSERT INTO students VALUES (102, 9, 'BSECE', '1st Year');
            INSERT INTO enrollments VALUES (302, 102, 3);
            INSERT INTO program_sections VALUES
                (403, 2, 3, '1st Year', 'ECE-1');
        """)
        ok, message = get_enrollment_section_options(7, 302)
        self.assertFalse(ok)
        self.assertIn("not in your assigned program", message)

        ok, message = update_enrollment_section(7, 302, 403)
        self.assertFalse(ok)
        self.assertIn("not in your assigned program", message)

    def test_section_options_only_include_student_year_level(self):
        ok, data = get_enrollment_section_options(7, 301)
        self.assertTrue(ok, data)
        self.assertEqual([row[0] for row in data["sections"]], [401])

    def test_section_update_rejects_wrong_year_level(self):
        ok, message = update_enrollment_section(7, 301, 402)
        self.assertFalse(ok)
        self.assertIn("year level does not match", message.lower())
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM student_section_assignments"
            ).fetchone()[0],
            0,
        )

    def test_section_update_accepts_matching_year_level_alias(self):
        ok, message = update_enrollment_section(7, 301, 401, "Verified roster")
        self.assertTrue(ok, message)
        assignment = self.connection.execute("""
            SELECT section_id, student_record_id, academic_period_id
            FROM student_section_assignments
        """).fetchone()
        self.assertEqual(assignment, (401, 101, 3))
        audit = self.connection.execute("""
            SELECT old_section_name, new_section_name, reason
            FROM program_chair_section_audit
        """).fetchone()
        self.assertEqual(audit, ("Not Assigned", "1-1", "Verified roster"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
