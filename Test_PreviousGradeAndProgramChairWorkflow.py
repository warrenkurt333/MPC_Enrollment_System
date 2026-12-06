"""Tests for previous-grade encoding and Program Chair verification."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class PreviousGradeWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:previous_grade_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT,
                full_name TEXT
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, user_id INTEGER,
                program TEXT, student_id TEXT, year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT, semester TEXT
            );
            CREATE TABLE program_chairs (
                user_id INTEGER, program_id INTEGER
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, student_type TEXT,
                status TEXT, submitted_at TEXT, program_chair_verified_by INTEGER,
                program_chair_verified_at TEXT, program_chair_decision TEXT,
                program_chair_reason TEXT, last_activity_at TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY, request_id INTEGER,
                subject_code TEXT, subject_title TEXT, previous_grade TEXT,
                grade_encoded_by INTEGER, grade_encoded_at TEXT,
                previous_grade_released INTEGER DEFAULT 0
            );
            INSERT INTO users (user_id, role, account_status, full_name)
                VALUES (1, 'Registrar', 'Active', 'Sample Registrar');
            INSERT INTO users (user_id, role, account_status, full_name)
                VALUES (2, 'Program Chair', 'Active', 'Sample Chair');
            INSERT INTO users (user_id, role, account_status, full_name)
                VALUES (3, 'Student', 'Active', 'Sample Student');
            INSERT INTO students VALUES (10, 3, 'BSCpE', '2026-0001', '2nd Year');
            INSERT INTO academic_periods VALUES (20, '2026-2027', 'First Semester');
            INSERT INTO programs VALUES (30, 'BSCpE');
            INSERT INTO program_chairs VALUES (2, 30);
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, status, submitted_at)
                VALUES (40, 10, 20, 'Regular', 'Pending Grades', '2026-01-01');
            INSERT INTO enrollment_request_subjects
                (request_subject_id, request_id, subject_code, subject_title)
                VALUES (100, 40, 'MATH101', 'College Algebra'),
                       (101, 40, 'ENG101', 'Communication');
        """)
        self.anchor.commit()
        self.db_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)
        self.audit_patcher = patch("BE_EnrollmentRequests.set_audit_actor")
        self.audit_patcher.start()
        self.addCleanup(self.audit_patcher.stop)
        self.access_patcher = patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(True, ""),
        )
        self.access_patcher.start()
        self.addCleanup(self.access_patcher.stop)
        self.ensure_patcher = patch(
            "BE_EnrollmentRequests._ensure_request_tables"
        )
        self.ensure_patcher.start()
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def _request_status(self, status):
        # Keep this fixture active: the real queue archives requests whose
        # last activity is older than the 30-day abandonment threshold.
        self.anchor.execute(
            "UPDATE enrollment_requests "
            "SET status = ?, submitted_at = CURRENT_TIMESTAMP, "
            "last_activity_at = CURRENT_TIMESTAMP WHERE request_id = 40",
            (status,),
        )
        self.anchor.commit()

    def test_rejects_non_registrar_role(self):
        self.anchor.execute("UPDATE users SET role='Student' WHERE user_id=1")
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)

    def test_rejects_inactive_registrar(self):
        self.anchor.execute("UPDATE users SET account_status='Inactive' WHERE user_id=1")
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)

    def test_rejects_missing_registrar(self):
        ok, message = workflow.save_previous_subject_grades(99, 40, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)

    def test_rejects_request_not_found(self):
        ok, message = workflow.save_previous_subject_grades(1, 999, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertIn("Only requests in Pending Grades", message)

    def test_rejects_request_in_wrong_status(self):
        self._request_status("Rejected")
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertIn("Only requests in Pending Grades", message)

    def test_rejects_registrar_without_assignment_access(self):
        with patch(
            "BE_EnrollmentRequests.registrar_can_access_student",
            return_value=(False, "Not assigned."),
        ):
            ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertEqual(message, "Not assigned.")

    def test_advances_request_when_no_previous_subjects_exist(self):
        self.anchor.execute("DELETE FROM enrollment_request_subjects")
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {})
        self.assertTrue(ok)
        self.assertIn("No previous subjects", message)
        status = self.anchor.execute(
            "SELECT status FROM enrollment_requests WHERE request_id=40"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

    def test_rejects_unknown_subject_id(self):
        ok, message = workflow.save_previous_subject_grades(1, 40, {"999": "2.00"})
        self.assertFalse(ok)
        self.assertIn("unknown subject", message)

    def test_rejects_empty_grade_submission(self):
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": " "})
        self.assertFalse(ok)
        self.assertIn("Enter at least one grade", message)

    def test_rejects_invalid_grade(self):
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.99"})
        self.assertFalse(ok)
        self.assertIn("grades are invalid", message)

    def test_saves_partial_grades_and_keeps_request_pending(self):
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": " 2.00 "})
        self.assertTrue(ok)
        self.assertIn("1 subject(s) remain", message)
        row = self.anchor.execute(
            "SELECT previous_grade, grade_encoded_by, previous_grade_released "
            "FROM enrollment_request_subjects WHERE request_subject_id=100"
        ).fetchone()
        self.assertEqual(row, ("2.00", 1, 1))
        status = self.anchor.execute(
            "SELECT status FROM enrollment_requests WHERE request_id=40"
        ).fetchone()[0]
        self.assertEqual(status, "Pending Grades")

    def test_all_grades_advance_request_to_program_chair(self):
        ok, message = workflow.save_previous_subject_grades(
            1, 40, {"100": "2.00", "101": "INC"}
        )
        self.assertTrue(ok)
        self.assertIn("All 2 previous-subject grade(s) saved and released", message)
        status = self.anchor.execute(
            "SELECT status FROM enrollment_requests WHERE request_id=40"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

    def test_same_grade_is_marked_released_without_counting_as_changed(self):
        self.anchor.execute(
            "UPDATE enrollment_request_subjects SET previous_grade='2.00' "
            "WHERE request_subject_id=100"
        )
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.00"})
        self.assertTrue(ok)
        self.assertIn("0 grade(s) saved", message)
        released = self.anchor.execute(
            "SELECT previous_grade_released FROM enrollment_request_subjects "
            "WHERE request_subject_id=100"
        ).fetchone()[0]
        self.assertEqual(released, 1)

    def test_completed_request_only_allows_drop_subject_changes(self):
        self._request_status("Previous Grades Encoded")
        self.anchor.execute(
            "UPDATE enrollment_request_subjects SET previous_grade='2.00' "
            "WHERE request_subject_id=100"
        )
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "3.00"})
        self.assertFalse(ok)
        self.assertIn("only subjects currently marked DROP", message)

    def test_completed_request_allows_drop_to_be_updated(self):
        self._request_status("Previous Grades Encoded")
        self.anchor.execute(
            "UPDATE enrollment_request_subjects SET previous_grade='DROP' "
            "WHERE request_subject_id=100"
        )
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.50"})
        self.assertTrue(ok)
        self.assertIn("1 DROP subject(s) updated", message)
        grade = self.anchor.execute(
            "SELECT previous_grade FROM enrollment_request_subjects "
            "WHERE request_subject_id=100"
        ).fetchone()[0]
        self.assertEqual(grade, "2.50")

    def test_completed_request_can_reaffirm_same_drop_grade(self):
        self._request_status("Previous Grades Encoded")
        self.anchor.execute(
            "UPDATE enrollment_request_subjects SET previous_grade='DROP' "
            "WHERE request_subject_id=100"
        )
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "DROP"})
        self.assertTrue(ok)
        self.assertIn("0 DROP subject(s) updated", message)

    def test_ignored_request_status_update_rolls_back_previous_grade_save(self):
        self.anchor.executescript("""
            CREATE TRIGGER ignore_previous_grade_status_update
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status = 'Previous Grades Encoded'
            BEGIN SELECT RAISE(IGNORE); END;
        """)
        self.anchor.commit()

        ok, message = workflow.save_previous_subject_grades(
            1, 40, {"100": "2.00", "101": "1.75"}
        )

        self.assertFalse(ok)
        self.assertIn("changed while previous grades were being saved", message)
        grades = self.anchor.execute("""
            SELECT previous_grade, previous_grade_released
            FROM enrollment_request_subjects
            WHERE request_id = 40 ORDER BY request_subject_id
        """).fetchall()
        self.assertEqual(grades, [(None, 0), (None, 0)])
        self.assertEqual(self._request_status_value(), "Pending Grades")

    def test_ignored_empty_request_status_update_is_rejected(self):
        self.anchor.execute(
            "DELETE FROM enrollment_request_subjects WHERE request_id = 40"
        )
        self.anchor.executescript("""
            CREATE TRIGGER ignore_empty_previous_grade_status_update
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status = 'Previous Grades Encoded'
            BEGIN SELECT RAISE(IGNORE); END;
        """)
        self.anchor.commit()

        ok, message = workflow.save_previous_subject_grades(1, 40, {})

        self.assertFalse(ok)
        self.assertIn("changed while previous grades were being saved", message)
        self.assertEqual(self._request_status_value(), "Pending Grades")

    def _request_status_value(self):
        return self.anchor.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 40"
        ).fetchone()[0]

    def test_database_error_rolls_back_grade_save(self):
        self.anchor.executescript("""
            CREATE TRIGGER fail_grade_update
            BEFORE UPDATE OF previous_grade ON enrollment_request_subjects
            BEGIN SELECT RAISE(ABORT, 'grade write blocked'); END;
        """)
        self.anchor.commit()
        ok, message = workflow.save_previous_subject_grades(1, 40, {"100": "2.00"})
        self.assertFalse(ok)
        self.assertIn("Database error:", message)
        grade = self.anchor.execute(
            "SELECT previous_grade FROM enrollment_request_subjects "
            "WHERE request_subject_id=100"
        ).fetchone()[0]
        self.assertIsNone(grade)

    def test_program_chair_queue_rejects_unassigned_user(self):
        self.anchor.execute("DELETE FROM program_chairs")
        self.anchor.commit()
        ok, message = workflow.get_program_chair_verification_queue(2)
        self.assertFalse(ok)
        self.assertIn("Program Chair account not found", message)

    def test_program_chair_queue_lists_matching_program_requests(self):
        self._request_status("Previous Grades Encoded")
        ok, rows = workflow.get_program_chair_verification_queue(2)
        self.assertTrue(ok)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 40)

    def test_program_chair_verification_rejects_unassigned_user(self):
        self.anchor.execute("DELETE FROM program_chairs")
        self.anchor.commit()
        ok, message = workflow.verify_enrollment_request_by_program_chair(2, 40)
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

    def test_program_chair_verification_rejects_request_not_ready(self):
        ok, message = workflow.verify_enrollment_request_by_program_chair(2, 40)
        self.assertFalse(ok)
        self.assertIn("not ready for Program Chair verification", message)

    def test_program_chair_verification_rejects_other_program(self):
        self._request_status("Previous Grades Encoded")
        self.anchor.execute(
            "UPDATE students SET program='BSIT' WHERE student_record_id=10"
        )
        self.anchor.commit()
        ok, message = workflow.verify_enrollment_request_by_program_chair(2, 40)
        self.assertFalse(ok)
        self.assertIn("outside your assigned program", message)

    def test_program_chair_verification_updates_status_and_audit_fields(self):
        self._request_status("Previous Grades Encoded")
        ok, message = workflow.verify_enrollment_request_by_program_chair(
            2, 40, "Checked prior grades"
        )
        self.assertTrue(ok)
        self.assertIn("Subject assignment is now available", message)
        row = self.anchor.execute(
            "SELECT status, program_chair_verified_by, "
            "program_chair_decision, program_chair_reason "
            "FROM enrollment_requests WHERE request_id=40"
        ).fetchone()
        self.assertEqual(
            row, ("Program Chair Verified", 2, "Verified", "Checked prior grades")
        )

    def test_program_chair_verification_is_idempotent(self):
        self._request_status("Program Chair Verified")
        ok, message = workflow.verify_enrollment_request_by_program_chair(2, 40)
        self.assertTrue(ok)
        self.assertIn("already been verified", message)


    def test_registrar_previous_grade_queue_enforces_role_and_filters_assigned_rows(self):
        denied, message = workflow.get_registrar_previous_grade_queue(3)
        self.assertFalse(denied)
        self.assertEqual(message, "Access denied.")

        self._request_status("Pending Grades")
        ok, rows = workflow.get_registrar_previous_grade_queue(1)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 40)

    def test_registrar_review_validates_decision_notes_and_current_status(self):
        invalid, message = workflow.review_enrollment_request(1, 40, "Approve")
        self.assertFalse(invalid)
        self.assertEqual(message, "Invalid review decision.")

        missing_note, message = workflow.review_enrollment_request(
            1, 40, "For Correction", "   "
        )
        self.assertFalse(missing_note)
        self.assertEqual(message, "Please provide a note for this decision.")

        not_ready, message = workflow.review_enrollment_request(
            1, 40, "Pending Grades"
        )
        self.assertFalse(not_ready)
        self.assertEqual(message, "This request is not awaiting Registrar review.")


    def test_program_chair_verification_handles_concurrent_status_change(self):
        self._request_status("Previous Grades Encoded")
        self.anchor.execute("""
            CREATE TRIGGER ignore_chair_verification
            BEFORE UPDATE OF status ON enrollment_requests
            WHEN NEW.status='Program Chair Verified'
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)
        self.anchor.commit()
        ok, message = workflow.verify_enrollment_request_by_program_chair(2, 40)
        self.assertFalse(ok)
        self.assertIn("changed during verification", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
