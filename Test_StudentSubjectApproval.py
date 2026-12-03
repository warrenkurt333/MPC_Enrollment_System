import sqlite3
import unittest
from unittest.mock import patch

from BE_StudentSubjectApproval import (
    get_enrollment_approval_status,
    get_student_subject_approval,
    send_enrollment_for_student_approval,
    submit_student_subject_approval,
)


class StudentSubjectApprovalTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:subject_approval_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL, program_id INTEGER NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT,
                program TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT, semester TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL
            );
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                section_name TEXT NOT NULL
            );
            CREATE TABLE student_section_assignments (
                assignment_id INTEGER PRIMARY KEY,
                section_id INTEGER NOT NULL,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                subject_id INTEGER NOT NULL,
                display_order INTEGER DEFAULT 0
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                units REAL NOT NULL
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Program Chair');
            INSERT INTO users(user_id, role) VALUES (8, 'Student');
            INSERT INTO users(user_id, role) VALUES (9, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO programs VALUES (2, 'BSECE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 8, 'S-101', 'BSCpE');
            INSERT INTO students VALUES (102, 9, 'S-102', 'BSECE');
            INSERT INTO academic_periods VALUES (3, '2026-2027', 'First Semester');
            INSERT INTO enrollments VALUES (301, 101, 3, 'For Assessment');
            INSERT INTO enrollments VALUES (302, 102, 3, 'For Assessment');
            INSERT INTO program_sections VALUES (401, '1-1');
            INSERT INTO student_section_assignments VALUES (1, 401, 101, 3);
            INSERT INTO student_subjects VALUES (501, 101, 1001, 3, 'For Assessment');
            INSERT INTO student_subjects VALUES (502, 101, 1002, 3, 'For Assessment');
            INSERT INTO curriculum_subjects VALUES (1001, 2001, 1);
            INSERT INTO curriculum_subjects VALUES (1002, 2002, 2);
            INSERT INTO subjects VALUES (2001, 'CS101', 'Introduction to Computing', 3);
            INSERT INTO subjects VALUES (2002, 'MATH101', 'College Algebra', 3);
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_StudentSubjectApproval.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_inactive_program_chair_cannot_view_approval_status(self):
        self.connection.execute("UPDATE users SET account_status='Inactive' WHERE user_id=7")
        self.connection.commit()
        ok, message = get_enrollment_approval_status(7, 301)
        self.assertFalse(ok)
        self.assertIn("not found", message.lower())

    def test_chair_can_send_subjects_for_approval(self):
        ok, result = send_enrollment_for_student_approval(7, 301)
        self.assertTrue(ok, result)
        self.assertEqual(result["subject_count"], 2)
        self.assertEqual(result["section_name"], "1-1")
        ok, status = get_enrollment_approval_status(7, 301)
        self.assertTrue(ok, status)
        self.assertEqual(status["status"], "Pending")

    def test_student_sees_only_their_own_pending_approval(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        self.assertTrue(ok, data)
        self.assertEqual(data["enrollment_id"], 301)
        self.assertEqual(len(data["items"]), 2)
        other_ok, other_data = get_student_subject_approval(9)
        self.assertTrue(other_ok, other_data)
        self.assertIsNone(other_data)

    def test_inactive_student_cannot_read_or_submit_subject_approval(self):
        sent, result = send_enrollment_for_student_approval(7, 301)
        self.assertTrue(sent, result)

        self.connection.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=8"
        )
        self.connection.commit()

        loaded, message = get_student_subject_approval(8)
        self.assertFalse(loaded)
        self.assertIn("account is not active", message)

        submitted, message = submit_student_subject_approval(
            8, {1: "Accepted", 2: "Accepted"}
        )
        self.assertFalse(submitted)
        self.assertIn("account is not active", message)

        status = self.connection.execute(
            "SELECT status FROM enrollment_subject_approvals WHERE enrollment_id=301"
        ).fetchone()[0]
        self.assertEqual(status, "Pending")

    def test_student_submission_persists_accept_and_reject(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        decisions = {
            data["items"][0][0]: "Accepted",
            data["items"][1][0]: "Rejected",
        }
        saved, result = submit_student_subject_approval(8, decisions)
        self.assertTrue(saved, result)
        self.assertEqual(result["accepted_count"], 1)
        self.assertEqual(result["rejected_count"], 1)
        ok, submitted = get_student_subject_approval(8)
        self.assertEqual(submitted["status"], "Submitted")
        self.assertEqual(
            [row[5] for row in submitted["items"]],
            ["Accepted", "Rejected"]
        )

    def test_student_cannot_submit_all_rejected(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        decisions = {row[0]: "Rejected" for row in data["items"]}
        saved, message = submit_student_subject_approval(8, decisions)
        self.assertFalse(saved)
        self.assertIn("at least one subject", message.lower())

    def test_student_cannot_submit_incomplete_decision_list(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        decisions = {data["items"][0][0]: "Accepted"}
        saved, message = submit_student_subject_approval(8, decisions)
        self.assertFalse(saved)
        self.assertIn("do not match", message.lower())
        ok, still_pending = get_student_subject_approval(8)
        self.assertEqual(still_pending["status"], "Pending")

    def test_student_cannot_submit_decisions_more_than_once(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        decisions = {row[0]: "Accepted" for row in data["items"]}
        saved, result = submit_student_subject_approval(8, decisions)
        self.assertTrue(saved, result)

        saved_again, message = submit_student_subject_approval(8, decisions)
        self.assertFalse(saved_again)
        self.assertIn("no pending subject approval", message.lower())

    def test_other_program_chair_cannot_send_enrollment(self):
        ok, message = send_enrollment_for_student_approval(7, 302)
        self.assertFalse(ok)
        self.assertIn("assigned program", message.lower())

    def test_duplicate_send_after_student_submission_is_blocked(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        decisions = {row[0]: "Accepted" for row in data["items"]}
        saved, result = submit_student_subject_approval(8, decisions)
        self.assertTrue(saved, result)
        sent, message = send_enrollment_for_student_approval(7, 301)
        self.assertFalse(sent)
        self.assertIn("already submitted", message.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
