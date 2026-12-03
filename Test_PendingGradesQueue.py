"""Focused tests for partial previous-grade encoding and queue status."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class PendingGradesTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:pending_grades_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.execute("PRAGMA foreign_keys = ON")
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL,
                academic_status TEXT NOT NULL DEFAULT 'Continuing'
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT NOT NULL,
                semester TEXT NOT NULL
            );
            -- Minimal referenced table required by the production foreign key.
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY
            );
        """)
        self.anchor.execute(
            "INSERT INTO users (user_id, role) VALUES (1, 'Admin')"
        )
        self.anchor.execute("""
            INSERT INTO students
                (student_record_id, user_id, student_id, program, year_level)
            VALUES (10, 1, 'TEST-001', 'BSCpE', '1st Year')
        """)
        self.anchor.execute("""
            INSERT INTO academic_periods
                (academic_period_id, school_year, semester)
            VALUES (20, '2026-2027', 'First Semester')
        """)
        self.anchor.commit()

        def connect_test_db():
            connection = sqlite3.connect(self.db_uri, uri=True)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        self.connect_patch = patch.object(
            workflow, "connect_db", side_effect=connect_test_db
        )
        self.connect_patch.start()

        connection = connect_test_db()
        cursor = connection.cursor()
        workflow._ensure_request_tables(cursor)
        cursor.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, status)
            VALUES (100, 10, 20, 'Regular', 'Pending Verification')
        """)
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Pending Grades'
            WHERE request_id = 100
        """)
        cursor.executemany("""
            INSERT INTO enrollment_request_subjects
                (request_id, subject_code, subject_title)
            VALUES (100, ?, ?)
        """, [
            ("MATH101", "College Algebra"),
            ("ENG101", "Communication"),
        ])
        connection.commit()
        connection.close()

    def tearDown(self):
        self.connect_patch.stop()
        self.anchor.close()

    def test_partial_grade_keeps_request_in_pending_grades(self):
        saved, message = workflow.save_previous_subject_grades(
            1, 100, {"1": "2.50", "2": ""}
        )
        self.assertTrue(saved, message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        status = connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 100"
        ).fetchone()[0]
        grades = connection.execute("""
            SELECT previous_grade
            FROM enrollment_request_subjects
            WHERE request_id = 100 ORDER BY request_subject_id
        """).fetchall()
        connection.close()

        self.assertEqual(status, "Pending Grades")
        self.assertEqual(grades, [("2.50",), (None,)])

    def test_completed_grades_advance_and_cannot_be_overwritten(self):
        saved, message = workflow.save_previous_subject_grades(
            1, 100, {"1": "2.50", "2": "3.00"}
        )
        self.assertTrue(saved, message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        status = connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 100"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(status, "Previous Grades Encoded")

        changed, message = workflow.save_previous_subject_grades(
            1, 100, {"1": "5.00", "2": "3.00"}
        )
        self.assertFalse(changed)
        self.assertIn("Pending Grades", message)

        connection = sqlite3.connect(self.db_uri, uri=True)
        first_grade = connection.execute("""
            SELECT previous_grade FROM enrollment_request_subjects
            WHERE request_id = 100 AND request_subject_id = 1
        """).fetchone()[0]
        connection.close()
        self.assertEqual(first_grade, "2.50")


if __name__ == "__main__":
    unittest.main()
