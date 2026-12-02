"""Tests for preserving enrollment request revisions before resubmission."""
import sqlite3
import unittest

import BE_EnrollmentRequests as workflow


class EnrollmentRequestRevisionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY
            );
        """)
        cursor = self.connection.cursor()
        workflow._ensure_request_tables(cursor)
        cursor.execute("""
            INSERT INTO students (student_record_id) VALUES (10)
        """)
        cursor.execute("""
            INSERT INTO academic_periods (academic_period_id) VALUES (20)
        """)
        cursor.execute("""
            INSERT INTO users (user_id, role) VALUES (7, 'Registrar')
        """)
        cursor.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, status, verified_by, verification_notes)
            VALUES (100, 10, 20, 'Regular', 'Pending Verification', 7,
                    'Please correct the instructor details.')
        """)
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'For Correction'
            WHERE request_id = 100
        """)
        cursor.execute("""
            INSERT INTO enrollment_request_subjects
                (request_id, subject_code, subject_title,
                 student_reported_instructor, previous_grade,
                 grade_encoded_by, grade_encoded_at, previous_grade_released)
            VALUES (100, 'MATH101', 'College Algebra', 'Prof. Santos',
                    '5.00', 7, '2026-11-20 10:00:00', 1)
        """)
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def test_archives_feedback_and_subject_grade_before_resubmission(self):
        cursor = self.connection.cursor()
        history_id = workflow._archive_enrollment_request_revision(cursor, 100)
        self.connection.commit()

        header = cursor.execute("""
            SELECT revision_number, student_type, status, verified_by,
                   verification_notes
            FROM enrollment_request_revision_history
            WHERE revision_history_id = ?
        """, (history_id,)).fetchone()
        subject = cursor.execute("""
            SELECT source_request_subject_id, subject_code, subject_title,
                   student_reported_instructor, previous_grade,
                   grade_encoded_by, previous_grade_released
            FROM enrollment_request_revision_subjects
            WHERE revision_history_id = ?
        """, (history_id,)).fetchone()

        self.assertEqual(
            header,
            (1, 'Regular', 'For Correction', 7,
             'Please correct the instructor details.')
        )
        self.assertEqual(
            subject,
            (1, 'MATH101', 'College Algebra', 'Prof. Santos',
             '5.00', 7, 1)
        )

    def test_revision_numbers_increase_for_each_snapshot(self):
        cursor = self.connection.cursor()
        first = workflow._archive_enrollment_request_revision(cursor, 100)
        second = workflow._archive_enrollment_request_revision(cursor, 100)
        self.connection.commit()

        numbers = cursor.execute("""
            SELECT revision_number
            FROM enrollment_request_revision_history
            WHERE request_id = 100
            ORDER BY revision_number
        """).fetchall()
        self.assertNotEqual(first, second)
        self.assertEqual(numbers, [(1,), (2,)])


if __name__ == "__main__":
    unittest.main()
