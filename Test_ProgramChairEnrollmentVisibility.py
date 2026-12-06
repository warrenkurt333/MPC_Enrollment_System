import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChair import get_program_enrollment_records


class ProgramChairEnrollmentVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:pc_enrollment_visibility_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active',
                full_name TEXT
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
                student_id TEXT,
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                subject_id INTEGER NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT,
                subject_title TEXT
            );
            CREATE TABLE student_section_assignments (
                assignment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                section_id INTEGER NOT NULL
            );
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                section_name TEXT
            );

            INSERT INTO users VALUES (7, 'Program Chair', 'Active', 'Chair');
            INSERT INTO users VALUES (8, 'Student', 'Active', 'Student One');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 'S-101', 8, 'BSCpE');
            INSERT INTO academic_periods VALUES (3, '2026-2027', 'First Semester');
            INSERT INTO enrollments VALUES (301, 101, 3, 'For Assessment', CURRENT_TIMESTAMP);
            INSERT INTO student_subjects VALUES (501, 101, 1001, 3);
            INSERT INTO curriculum_subjects VALUES (1001, 2001);
            INSERT INTO subjects VALUES (2001, 'CS101', 'Introduction to Computing');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_ProgramChair.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def _visible_records(self):
        ok, records = get_program_enrollment_records(7)
        self.assertTrue(ok, records)
        return records

    def test_record_remains_visible_while_student_approval_is_pending(self):
        from BE_StudentSubjectApproval import _ensure_subject_approval_tables
        cursor = self.connection.cursor()
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            INSERT INTO enrollment_subject_approvals
                (enrollment_id, status, sent_by)
            VALUES (301, 'Pending', 7)
        """)
        approval_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO enrollment_subject_approval_items
                (approval_id, student_subject_id, curriculum_subject_id,
                 subject_code, subject_title, units, decision)
            VALUES (?, 501, 1001, 'CS101', 'Introduction to Computing', 3, 'Pending')
        """, (approval_id,))
        self.connection.commit()

        self.assertEqual(len(self._visible_records()), 1)

    def test_record_remains_visible_if_any_subject_was_rejected(self):
        from BE_StudentSubjectApproval import _ensure_subject_approval_tables
        cursor = self.connection.cursor()
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            INSERT INTO enrollment_subject_approvals
                (enrollment_id, status, sent_by)
            VALUES (301, 'Submitted', 7)
        """)
        approval_id = cursor.lastrowid
        cursor.executemany("""
            INSERT INTO enrollment_subject_approval_items
                (approval_id, student_subject_id, curriculum_subject_id,
                 subject_code, subject_title, units, decision)
            VALUES (?, ?, ?, ?, ?, 3, ?)
        """, [
            (approval_id, 501, 1001, 'CS101', 'Introduction to Computing', 'Accepted'),
            (approval_id, 502, 1002, 'MATH101', 'College Algebra', 'Rejected'),
        ])
        self.connection.commit()

        self.assertEqual(len(self._visible_records()), 1)

    def test_record_is_hidden_after_all_subjects_are_accepted(self):
        from BE_StudentSubjectApproval import _ensure_subject_approval_tables
        cursor = self.connection.cursor()
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            INSERT INTO enrollment_subject_approvals
                (enrollment_id, status, sent_by)
            VALUES (301, 'Submitted', 7)
        """)
        approval_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO enrollment_subject_approval_items
                (approval_id, student_subject_id, curriculum_subject_id,
                 subject_code, subject_title, units, decision)
            VALUES (?, 501, 1001, 'CS101', 'Introduction to Computing', 3, 'Accepted')
        """, (approval_id,))
        self.connection.commit()

        self.assertEqual(self._visible_records(), [])


    def test_program_enrollment_records_returns_database_error(self):
        self.connection.execute("DROP TABLE enrollments")
        self.connection.commit()
        ok, message = get_program_enrollment_records(7)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
