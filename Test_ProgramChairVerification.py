import sqlite3
import unittest
from unittest.mock import patch

from BE_EnrollmentRequests import verify_enrollment_request_by_program_chair


class ProgramChairVerificationAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:chair_verification_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL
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
                program TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                verification_notes TEXT
            );

            INSERT INTO users VALUES (7, 'Program Chair');
            INSERT INTO users VALUES (8, 'Student');
            INSERT INTO users VALUES (9, 'Registrar');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO programs VALUES (2, 'BSECE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO program_chairs VALUES (8, 1);
            INSERT INTO students VALUES (101, 'BSCpE');
            INSERT INTO students VALUES (102, 'BSECE');
            INSERT INTO enrollment_requests VALUES
                (501, 101, 'Previous Grades Encoded', ''),
                (502, 102, 'Previous Grades Encoded', ''),
                (503, 101, 'Pending Grades', '');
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
        self.assertIn("Academic history reviewed", row[1])

    def test_request_not_ready_for_verification_is_rejected(self):
        ok, message = verify_enrollment_request_by_program_chair(7, 503)
        self.assertFalse(ok)
        self.assertIn("not ready", message.lower())
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 503"
        ).fetchone()[0]
        self.assertEqual(status, "Pending Grades")


if __name__ == "__main__":
    unittest.main(verbosity=2)
