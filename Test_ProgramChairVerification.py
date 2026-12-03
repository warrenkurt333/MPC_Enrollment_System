import sqlite3
import unittest
from unittest.mock import patch

from BE_EnrollmentRequests import verify_enrollment_request_by_program_chair
from BE_ProgramChair import add_program_chair


class ProgramChairVerificationAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:chair_verification_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                full_name TEXT,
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
                student_id TEXT,
                user_id INTEGER,
                program TEXT NOT NULL,
                year_level TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER,
                student_type TEXT DEFAULT 'Regular',
                status TEXT NOT NULL,
                submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                verification_notes TEXT,
                verified_by INTEGER,
                verified_at TEXT,
                last_activity_at TEXT,
                program_chair_verified_by INTEGER,
                program_chair_verified_at TEXT,
                program_chair_decision TEXT,
                program_chair_reason TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                previous_grade TEXT
            );

            INSERT INTO users(user_id, role, full_name) VALUES (7, 'Program Chair', 'Chair A');
            INSERT INTO users(user_id, role, full_name) VALUES (8, 'Student', 'Student A');
            INSERT INTO users(user_id, role, full_name) VALUES (9, 'Registrar', 'Registrar A');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO programs VALUES (2, 'BSECE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO program_chairs VALUES (8, 1);
            INSERT INTO students VALUES (101, 'S101', 8, 'BSCpE', '1st Year');
            INSERT INTO students VALUES (102, 'S102', 8, 'BSECE', '1st Year');
            INSERT INTO academic_periods
                (academic_period_id, school_year, semester)
            VALUES (20, '2026-2027', 'First Semester');

            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, status, verification_notes)
            VALUES
                (501, 101, 20, 'Regular', 'Previous Grades Encoded', ''),
                (502, 102, 20, 'Regular', 'Previous Grades Encoded', ''),
                (503, 101, 20, 'Regular', 'Pending Grades', '');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=open_test_connection
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.ensure_patcher = patch(
            "BE_EnrollmentRequests._ensure_request_tables"
        )
        self.ensure_patcher.start()
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_non_program_chair_role_is_rejected_even_if_mapping_exists(self):
        ok, message = verify_enrollment_request_by_program_chair(8, 501)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 501"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

    def test_chair_cannot_verify_student_outside_assigned_program(self):
        ok, message = verify_enrollment_request_by_program_chair(7, 502)
        self.assertFalse(ok)
        self.assertIn("outside your assigned program", message)
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 502"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

    def test_chair_can_verify_request_in_assigned_program(self):
        ok, message = verify_enrollment_request_by_program_chair(
            7, 501, "Academic history reviewed"
        )
        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT status, verification_notes
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(row[0], "Program Chair Verified")
        self.assertEqual(row[1], "")  # Registrar verification notes stay separate.
        audit = self.connection.execute("""
            SELECT program_chair_verified_by, program_chair_verified_at,
                   program_chair_decision, program_chair_reason,
                   verified_by, verified_at, verification_notes
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(audit[0], 7)
        self.assertTrue(audit[1])
        self.assertEqual(audit[2], "Verified")
        self.assertEqual(audit[3], "Academic history reviewed")
        self.assertIsNone(audit[4])
        self.assertIsNone(audit[5])
        self.assertEqual(audit[6], "")

    def test_verified_request_leaves_pending_chair_queue(self):
        from BE_EnrollmentRequests import get_program_chair_verification_queue
        with patch("BE_EnrollmentRequests._mark_abandoned_enrollment_requests"):
            ok, rows = get_program_chair_verification_queue(7)
        self.assertTrue(ok, rows)
        self.assertEqual([row[0] for row in rows], [501])

        ok, message = verify_enrollment_request_by_program_chair(7, 501)
        self.assertTrue(ok, message)

        with patch("BE_EnrollmentRequests._mark_abandoned_enrollment_requests"):
            ok, rows = get_program_chair_verification_queue(7)
        self.assertTrue(ok)
        self.assertEqual(rows, [])
        retained = self.connection.execute("""
            SELECT request_id, status, program_chair_verified_by
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(retained, (501, "Program Chair Verified", 7))

    def test_completed_registrar_work_moves_request_to_chair_queue(self):
        from BE_EnrollmentRequests import (
            get_registrar_previous_grade_queue,
            get_program_chair_verification_queue,
        )
        with patch("BE_EnrollmentRequests._mark_abandoned_enrollment_requests"), \
             patch(
                 "BE_EnrollmentRequests.registrar_can_access_student",
                 side_effect=lambda cursor, user_id, student_id, request_id=None:
                     (request_id == 501, "")
             ):
            ok, registrar_rows = get_registrar_previous_grade_queue(9)
        self.assertTrue(ok, registrar_rows)
        self.assertEqual(registrar_rows, [])

        with patch("BE_EnrollmentRequests._mark_abandoned_enrollment_requests"):
            ok, chair_rows = get_program_chair_verification_queue(7)
        self.assertTrue(ok)
        self.assertEqual([row[0] for row in chair_rows], [501])

        ok, message = verify_enrollment_request_by_program_chair(7, 501)
        self.assertTrue(ok, message)
        with patch("BE_EnrollmentRequests._mark_abandoned_enrollment_requests"):
            ok, chair_rows = get_program_chair_verification_queue(7)
        self.assertTrue(ok)
        self.assertEqual(chair_rows, [])

        retained = self.connection.execute("""
            SELECT request_id, status, program_chair_verified_by
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(retained, (501, "Program Chair Verified", 7))

    def test_repeated_verification_is_idempotent_and_preserves_audit(self):
        ok, message = verify_enrollment_request_by_program_chair(
            7, 501, "Initial verification"
        )
        self.assertTrue(ok, message)
        before = self.connection.execute("""
            SELECT status, program_chair_verified_by, program_chair_verified_at,
                   program_chair_decision, program_chair_reason
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()

        ok, message = verify_enrollment_request_by_program_chair(
            7, 501, "Replacement note must not overwrite the audit"
        )
        self.assertTrue(ok, message)
        self.assertIn("already been verified", message.lower())

        after = self.connection.execute("""
            SELECT status, program_chair_verified_by, program_chair_verified_at,
                   program_chair_decision, program_chair_reason
            FROM enrollment_requests WHERE request_id = 501
        """).fetchone()
        self.assertEqual(after, before)
        self.assertEqual(after[4], "Initial verification")


    def test_inactive_program_chair_cannot_view_or_verify_requests(self):
        self.connection.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=7"
        )
        self.connection.commit()

        ok, message = verify_enrollment_request_by_program_chair(7, 501)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id=501"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

        from BE_EnrollmentRequests import get_program_chair_verification_queue
        with patch("BE_EnrollmentRequests._mark_abandoned_enrollment_requests"):
            ok, message = get_program_chair_verification_queue(7)
        self.assertFalse(ok)
        self.assertIn("Access denied", message)

    def test_request_not_ready_for_verification_is_rejected(self):
        ok, message = verify_enrollment_request_by_program_chair(7, 503)
        self.assertFalse(ok)
        self.assertIn("not ready", message.lower())
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 503"
        ).fetchone()[0]
        self.assertEqual(status, "Pending Grades")


class ProgramChairAccountCreationAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:chair_creation_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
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
            INSERT INTO users
                (user_id, full_name, email, password, role, account_status)
            VALUES
                (1, 'Inactive Admin', 'admin@mpc.edu.ph', 'x', 'Admin', 'Inactive'),
                (2, 'Active Admin', 'active@mpc.edu.ph', 'x', 'Admin', 'Active');
            INSERT INTO programs VALUES (1, 'BSCpE');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch("BE_ProgramChair.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_inactive_admin_cannot_create_program_chair(self):
        ok, message = add_program_chair(
            1, "New Chair", "chair@mpc.edu.ph",
            "TemporaryPass2026!", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            2
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM program_chairs").fetchone()[0],
            0
        )

    def test_active_admin_can_create_program_chair(self):
        ok, message = add_program_chair(
            2, "New Chair", "chair@mpc.edu.ph",
            "TemporaryPass2026!", "BSCpE"
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.connection.execute(
                "SELECT role FROM users WHERE email = 'chair@mpc.edu.ph'"
            ).fetchone()[0],
            "Program Chair"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
