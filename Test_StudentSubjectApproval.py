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


    def test_approval_status_reports_not_sent_and_rejects_other_program(self):
        ok, status = get_enrollment_approval_status(7, 301)
        self.assertTrue(ok, status)
        self.assertEqual(status["status"], "Not Sent")

        ok, message = get_enrollment_approval_status(7, 302)
        self.assertFalse(ok)
        self.assertIn("assigned program", message.lower())

    def test_send_rejects_wrong_status_existing_eaf_missing_section_and_no_subjects(self):
        self.connection.execute(
            "UPDATE enrollments SET status='Enrolled' WHERE enrollment_id=301"
        )
        self.connection.commit()
        ok, message = send_enrollment_for_student_approval(7, 301)
        self.assertFalse(ok)
        self.assertIn("For Assessment", message)

        self.connection.execute(
            "UPDATE enrollments SET status='For Assessment' WHERE enrollment_id=301"
        )
        self.connection.execute(
            "INSERT INTO enrollment_assessments VALUES (1, 301)"
        )
        self.connection.commit()
        ok, message = send_enrollment_for_student_approval(7, 301)
        self.assertFalse(ok)
        self.assertIn("EAF assessment already exists", message)

        self.connection.execute("DELETE FROM enrollment_assessments")
        self.connection.execute("DELETE FROM student_section_assignments")
        self.connection.commit()
        ok, message = send_enrollment_for_student_approval(7, 301)
        self.assertFalse(ok)
        self.assertIn("Assign the student to a section", message)

        self.connection.execute(
            "INSERT INTO student_section_assignments VALUES (1, 401, 101, 3)"
        )
        self.connection.execute("DELETE FROM student_subjects")
        self.connection.commit()
        ok, message = send_enrollment_for_student_approval(7, 301)
        self.assertFalse(ok)
        self.assertIn("no eligible subjects", message)

    def test_resending_pending_approval_refreshes_subject_snapshot(self):
        first_ok, first = send_enrollment_for_student_approval(7, 301)
        self.assertTrue(first_ok, first)
        self.connection.execute(
            "INSERT INTO student_subjects VALUES (503, 101, 1001, 3, 'For Assessment')"
        )
        self.connection.commit()

        second_ok, second = send_enrollment_for_student_approval(7, 301)
        self.assertTrue(second_ok, second)
        self.assertEqual(second["approval_id"], first["approval_id"])
        self.assertEqual(second["subject_count"], 3)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM enrollment_subject_approval_items "
                "WHERE approval_id=?",
                (first["approval_id"],),
            ).fetchone()[0],
            3,
        )

    def test_student_approval_read_returns_none_for_unknown_student(self):
        ok, message = get_student_subject_approval(999)
        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found.")

    def test_submit_rejects_empty_malformed_and_unsupported_decisions(self):
        for decisions in (None, {}, {"bad": "Accepted"}, {1: "Maybe"}):
            ok, message = submit_student_subject_approval(8, decisions)
            self.assertFalse(ok)
            self.assertTrue(
                "Invalid subject approval decisions" in message
                or "Choose Accept or Reject" in message
            )

    def test_submit_rejects_when_no_pending_approval_exists(self):
        ok, message = submit_student_subject_approval(8, {1: "Accepted"})
        self.assertFalse(ok)
        self.assertIn("no pending subject approval", message.lower())

    def test_approval_status_returns_database_error_for_missing_schema(self):
        self.connection.execute("DROP TABLE program_chairs")
        self.connection.commit()
        ok, message = get_enrollment_approval_status(7, 301)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_unknown_program_chair_cannot_send_enrollment(self):
        ok, message = send_enrollment_for_student_approval(999, 301)
        self.assertFalse(ok)
        self.assertIn("Program Chair account not found", message)

    def test_submit_rejects_unknown_student_account(self):
        ok, message = submit_student_subject_approval(
            999, {1: "Accepted"}
        )
        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found.")

    def test_student_approval_read_and_send_report_database_errors(self):
        class BrokenCursor:
            def execute(self, *_args, **_kwargs):
                raise sqlite3.OperationalError("simulated read failure")

        class BrokenConnection:
            def cursor(self):
                return BrokenCursor()
            def rollback(self):
                pass
            def commit(self):
                pass
            def close(self):
                pass

        with patch("BE_StudentSubjectApproval.connect_db", return_value=BrokenConnection()):
            loaded, message = get_student_subject_approval(8)
            sent, send_message = send_enrollment_for_student_approval(7, 301)
        self.assertFalse(loaded)
        self.assertIn("Database error", message)
        self.assertFalse(sent)
        self.assertIn("Database error", send_message)

    def test_submit_handles_database_error_and_concurrent_submission(self):
        send_enrollment_for_student_approval(7, 301)
        ok, data = get_student_subject_approval(8)
        decisions = {row[0]: "Accepted" for row in data["items"]}

        self.connection.execute("""
            CREATE TRIGGER reject_subject_decision_update
            BEFORE UPDATE ON enrollment_subject_approval_items
            BEGIN
                SELECT RAISE(ABORT, 'simulated decision update error');
            END
        """)
        self.connection.commit()
        saved, message = submit_student_subject_approval(8, decisions)
        self.assertFalse(saved)
        self.assertIn("Database error", message)
        self.connection.execute("DROP TRIGGER reject_subject_decision_update")
        self.connection.execute("""
            CREATE TRIGGER ignore_approval_submit
            BEFORE UPDATE OF status ON enrollment_subject_approvals
            WHEN NEW.status='Submitted'
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)
        self.connection.commit()

        saved, message = submit_student_subject_approval(8, decisions)
        self.assertFalse(saved)
        self.assertIn("already submitted", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
