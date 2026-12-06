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


    def test_ensure_request_tables_migrates_legacy_revision_and_grade_columns(self):
        legacy = sqlite3.connect(":memory:")
        legacy.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY);
            CREATE TABLE students (student_record_id INTEGER PRIMARY KEY);
            CREATE TABLE academic_periods (academic_period_id INTEGER PRIMARY KEY);
            CREATE TABLE student_subjects (student_subject_id INTEGER PRIMARY KEY);
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                student_type TEXT,
                status TEXT,
                submitted_at TEXT,
                verified_by INTEGER,
                verified_at TEXT,
                verification_notes TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER,
                subject_code TEXT,
                subject_title TEXT,
                student_reported_instructor TEXT
            );
            CREATE TABLE enrollment_request_revision_history (
                revision_history_id INTEGER PRIMARY KEY,
                request_id INTEGER,
                revision_number INTEGER,
                student_type TEXT,
                status TEXT
            );
            CREATE TABLE enrollment_request_revision_subjects (
                revision_subject_id INTEGER PRIMARY KEY,
                revision_history_id INTEGER,
                subject_code TEXT,
                subject_title TEXT
            );
            INSERT INTO enrollment_requests VALUES
                (1, 10, 20, 'Regular', 'Verified', '2026-01-01', NULL, NULL, NULL);
        """)
        workflow._ensure_request_tables(legacy.cursor())

        request_columns = {
            row[1] for row in legacy.execute("PRAGMA table_info(enrollment_requests)")
        }
        subject_columns = {
            row[1] for row in legacy.execute("PRAGMA table_info(enrollment_request_subjects)")
        }
        revision_columns = {
            row[1] for row in legacy.execute("PRAGMA table_info(enrollment_request_revision_history)")
        }
        revision_subject_columns = {
            row[1] for row in legacy.execute("PRAGMA table_info(enrollment_request_revision_subjects)")
        }

        self.assertTrue({
            "student_classification", "last_activity_at",
            "program_chair_verified_by", "program_chair_verified_at",
            "program_chair_decision", "program_chair_reason",
        }.issubset(request_columns))
        self.assertTrue({
            "previous_school_year", "previous_semester", "previous_grade",
            "grade_encoded_by", "grade_encoded_at", "previous_grade_released",
        }.issubset(subject_columns))
        self.assertTrue({
            "student_classification", "program_chair_verified_by",
            "program_chair_verified_at", "program_chair_decision",
            "program_chair_reason",
        }.issubset(revision_columns))
        self.assertTrue({
            "previous_school_year", "previous_semester",
        }.issubset(revision_subject_columns))
        self.assertEqual(
            legacy.execute(
                "SELECT status FROM enrollment_requests WHERE request_id=1"
            ).fetchone(),
            ("Pending Grades",),
        )
        self.assertIsNotNone(legacy.execute("""
            SELECT name FROM sqlite_master
            WHERE type='trigger' AND name='track_enrollment_request_status_activity'
        """).fetchone())
        legacy.close()


    def test_archive_rejects_a_missing_request(self):
        with self.assertRaisesRegex(
            ValueError, "Enrollment request to archive was not found"
        ):
            workflow._archive_enrollment_request_revision(
                self.connection.cursor(), 999
            )


if __name__ == "__main__":
    unittest.main()
