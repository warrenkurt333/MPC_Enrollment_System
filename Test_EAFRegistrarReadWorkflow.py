"""Tests for Registrar EAF queues and authorized EAF detail reads."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EAF as eaf


class EAFRegistrarReadWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:eaf_registrar_read_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT,
                full_name TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT, program_name TEXT
            );
            CREATE TABLE program_chairs (user_id INTEGER, program_id INTEGER);
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, user_id INTEGER,
                student_id TEXT, program TEXT, year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY, school_year TEXT, semester TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT, created_at TEXT
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY, enrollment_id INTEGER,
                status TEXT, upon_enrollment REAL, balance_payable REAL,
                released_at TEXT
            );
            CREATE TABLE enrollment_assessment_items (
                item_id INTEGER PRIMARY KEY, assessment_id INTEGER,
                fee_category TEXT, description TEXT, amount REAL, display_order INTEGER
            );
            CREATE TABLE enrollment_subject_approvals (
                approval_id INTEGER PRIMARY KEY, enrollment_id INTEGER,
                status TEXT, section_name TEXT
            );
            CREATE TABLE enrollment_subject_approval_items (
                approval_id INTEGER, student_subject_id INTEGER, decision TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, curriculum_subject_id INTEGER,
                status TEXT, instructor_name TEXT
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY, subject_id INTEGER,
                display_order INTEGER
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY, subject_code TEXT,
                subject_title TEXT, units INTEGER
            );
            CREATE TABLE student_section_assignments (
                student_record_id INTEGER, academic_period_id INTEGER, section_id INTEGER
            );
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY, section_name TEXT
            );

            INSERT INTO users VALUES
                (1, 'Admin', 'Active', 'Admin User'),
                (2, 'Registrar', 'Active', 'Registrar User'),
                (3, 'Program Chair', 'Active', 'Chair User'),
                (4, 'Student', 'Active', 'Student User'),
                (5, 'Student', 'Inactive', 'Inactive Student');
            INSERT INTO programs VALUES (10, 'BSCpE', 'Computer Engineering');
            INSERT INTO program_chairs VALUES (3, 10);
            INSERT INTO students VALUES
                (100, 4, '2026-0001', 'BSCpE', '1st Year'),
                (101, 5, '2026-0002', 'BSCpE', '1st Year');
            INSERT INTO academic_periods VALUES (20, '2026-2027', 'First Semester');
            INSERT INTO enrollments VALUES
                (30, 100, 20, 'For Assessment', '2026-12-01'),
                (31, 100, 20, 'Enrolled', '2026-11-01'),
                (32, 100, 20, 'For Assessment', '2026-12-02');
            INSERT INTO enrollment_assessments VALUES
                (40, 30, 'Draft', 100, 900, NULL),
                (41, 31, 'Released', 100, 900, '2026-12-03');
            INSERT INTO enrollment_assessment_items VALUES
                (50, 40, 'Tuition Fee', 'Tuition', 1000, 1),
                (51, 41, 'Tuition Fee', 'Tuition', 1000, 1);
            INSERT INTO enrollment_subject_approvals VALUES
                (60, 30, 'Submitted', '1-1'),
                (61, 31, 'Submitted', NULL),
                (62, 32, 'Submitted', '1-1');
            INSERT INTO subjects VALUES
                (70, 'CPE101', 'Introduction to CpE', 3),
                (71, 'CPE102', 'Programming', 3);
            INSERT INTO curriculum_subjects VALUES
                (80, 70, 1), (81, 71, 2);
            INSERT INTO student_subjects VALUES
                (90, 100, 20, 80, 'For Assessment', 'Instructor A'),
                (91, 100, 20, 81, 'DROP', 'Instructor B');
            INSERT INTO enrollment_subject_approval_items VALUES
                (60, 90, 'Accepted'), (60, 91, 'Accepted'),
                (61, 90, 'Accepted'), (62, 91, 'Accepted');
            INSERT INTO student_section_assignments VALUES (100, 20, 200);
            INSERT INTO program_sections VALUES (200, '1-1');
        """)
        self.anchor.commit()

        self.connection_patcher = patch.object(
            eaf, "connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.ensure_patcher = patch.object(eaf, "_ensure_eaf_tables")
        self.access_patcher = patch.object(
            eaf, "registrar_can_access_student", return_value=(True, "")
        )
        self.connection_patcher.start()
        self.ensure_patcher.start()
        self.access_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.addCleanup(self.ensure_patcher.stop)
        self.addCleanup(self.access_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_registrar_queue_includes_only_assessment_enrollments_with_accepted_subjects(self):
        ok, rows = eaf.get_registrar_eaf_queue(2)
        self.assertTrue(ok, rows)
        self.assertEqual([row[0] for row in rows], [30])

    def test_registrar_queue_rejects_non_registrar_and_inactive_accounts(self):
        self.anchor.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=2"
        )
        self.anchor.commit()
        ok, message = eaf.get_registrar_eaf_queue(2)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)

        ok, message = eaf.get_registrar_eaf_queue(4)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)

    def test_recent_released_eafs_returns_released_enrollments_and_clamps_limit(self):
        ok, rows = eaf.get_registrar_recent_released_eafs(2, limit=50)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 31)
        self.assertEqual(rows[0][8], "Released")

    def test_recent_released_eafs_rejects_invalid_limit_and_unauthorized_user(self):
        ok, message = eaf.get_registrar_recent_released_eafs(2, limit="invalid")
        self.assertFalse(ok)
        self.assertIn("Unable to load recent released EAFs", message)

        ok, message = eaf.get_registrar_recent_released_eafs(4)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)

    def test_eaf_details_returns_subjects_fee_items_and_section(self):
        ok, result = eaf.get_eaf_details(2, 30)
        self.assertTrue(ok, result)
        self.assertEqual(result["eaf_number"], "MPC-EAF-000040")
        self.assertEqual(result["section_name"], "1-1")
        self.assertEqual(len(result["subjects"]), 1)
        self.assertEqual(result["subjects"][0][1], "CPE101")
        self.assertEqual(result["fee_items"][0][1], "Tuition Fee")
        self.assertEqual(str(result["total_assessment"]), "1000.00")

    def test_eaf_details_uses_assigned_section_when_approval_has_no_section(self):
        self.anchor.execute(
            "UPDATE enrollment_subject_approvals SET section_name=NULL "
            "WHERE enrollment_id=30"
        )
        self.anchor.commit()
        ok, result = eaf.get_eaf_details(2, 30)
        self.assertTrue(ok, result)
        self.assertEqual(result["section_name"], "1-1")

    def test_eaf_details_reports_not_assigned_when_no_section_exists(self):
        self.anchor.execute(
            "UPDATE enrollment_subject_approvals SET section_name=NULL "
            "WHERE enrollment_id=30"
        )
        self.anchor.execute("DELETE FROM student_section_assignments")
        self.anchor.commit()
        ok, result = eaf.get_eaf_details(2, 30)
        self.assertTrue(ok, result)
        self.assertEqual(result["section_name"], "Not Assigned")

    def test_eaf_details_handles_missing_assessment_as_unsaved_draft(self):
        self.anchor.execute(
            "DELETE FROM enrollment_assessments WHERE enrollment_id=30"
        )
        self.anchor.commit()
        ok, result = eaf.get_eaf_details(2, 30)
        self.assertTrue(ok, result)
        self.assertEqual(result["eaf_number"], "Assigned on save")
        self.assertEqual(result["fee_items"], [])
        self.assertEqual(str(result["total_assessment"]), "0.00")

    def test_eaf_details_rejects_unknown_role_missing_enrollment_and_out_of_scope_access(self):
        ok, message = eaf.get_eaf_details(4, 30)
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

        ok, message = eaf.get_eaf_details(2, 999)
        self.assertFalse(ok)
        self.assertEqual(message, "Enrollment record not found.")

        with patch.object(
            eaf, "registrar_can_access_student",
            return_value=(False, "Not assigned."),
        ):
            ok, message = eaf.get_eaf_details(2, 30)
        self.assertFalse(ok)
        self.assertEqual(message, "Not assigned.")

    def test_program_chair_can_read_eaf_only_inside_assigned_program(self):
        ok, result = eaf.get_eaf_details(3, 30)
        self.assertTrue(ok, result)

        self.anchor.execute(
            "UPDATE students SET program='BSECE' WHERE student_record_id=100"
        )
        self.anchor.commit()
        ok, message = eaf.get_eaf_details(3, 30)
        self.assertFalse(ok)
        self.assertIn("outside your assigned program", message)


    def test_student_can_read_latest_released_eaf_with_subjects_and_fees(self):
        ok, result = eaf.get_student_released_eaf(4)
        self.assertTrue(ok, result)
        self.assertEqual(result["enrollment"][0], 31)
        self.assertEqual(result["eaf_number"], "MPC-EAF-000041")
        self.assertEqual(len(result["subjects"]), 1)
        self.assertEqual(result["subjects"][0][0], "CPE101")
        self.assertEqual(result["section_name"], "1-1")
        self.assertEqual(result["fee_items"][0][0], "Tuition Fee")

    def test_student_can_request_specific_released_eaf_or_receive_none(self):
        ok, result = eaf.get_student_released_eaf(4, enrollment_id=31)
        self.assertTrue(ok, result)
        self.assertEqual(result["enrollment"][0], 31)

        ok, result = eaf.get_student_released_eaf(4, enrollment_id=30)
        self.assertTrue(ok, result)
        self.assertIsNone(result)

    def test_student_eaf_read_rejects_unknown_or_inactive_account(self):
        ok, message = eaf.get_student_released_eaf(999)
        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found.")

        ok, message = eaf.get_student_released_eaf(5)
        self.assertFalse(ok)
        self.assertIn("inactive", message.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
