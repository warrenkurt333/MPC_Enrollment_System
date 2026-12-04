import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from BE_PasswordResetRequests import (
    request_password_reset,
    get_password_reset_requests,
    process_password_reset_request,
    get_password_reset_button_state,
)
from BE_Login import verify_password


class PasswordResetInboxTests(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active',
                must_change_password INTEGER DEFAULT 0,
                security_question TEXT,
                security_answer_hash TEXT
            );
            INSERT INTO users VALUES
                (1, 'Admin', 'admin@mpc.edu.ph', 'adminhash', 'Admin', 'Active', 0, NULL, NULL),
                (2, 'Student One', 'student@mpc.edu.ph', 'oldhash', 'Student', 'Active', 0, NULL, NULL);
        """)
        connection.commit()
        connection.close()
        self.patch = patch(
            "BE_PasswordResetRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.path)
        )
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        if os.path.exists(self.path):
            os.remove(self.path)

    def test_student_can_submit_request_and_admin_can_see_it(self):
        ok, message = request_password_reset("STUDENT@MPC.EDU.PH")
        self.assertTrue(ok, message)
        ok, requests = get_password_reset_requests(1)
        self.assertTrue(ok, requests)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][3], "student@mpc.edu.ph")

    def test_duplicate_pending_requests_are_not_created(self):
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        connection = sqlite3.connect(self.path)
        count = connection.execute(
            "SELECT COUNT(*) FROM password_reset_requests"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(count, 1)

    def test_database_enforces_one_pending_request_per_user(self):
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        connection = sqlite3.connect(self.path)
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute("""
                INSERT INTO password_reset_requests (user_id, status)
                VALUES (2, 'Pending')
            """)
        connection.close()

    def test_admin_reset_completes_request_and_starts_cooldown(self):
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        ok, requests = get_password_reset_requests(1)
        self.assertTrue(ok, requests)
        request_id = requests[0][0]

        ok, message = process_password_reset_request(
            1, request_id, "TemporaryPass2026"
        )
        self.assertTrue(ok, message)

        connection = sqlite3.connect(self.path)
        row = connection.execute("""
            SELECT password, must_change_password
            FROM users WHERE user_id = 2
        """).fetchone()
        status = connection.execute("""
            SELECT status FROM password_reset_requests WHERE request_id = ?
        """, (request_id,)).fetchone()[0]
        connection.close()
        self.assertTrue(verify_password("TemporaryPass2026", row[0]))
        self.assertEqual(row[1], 1)
        self.assertEqual(status, "Completed")

        ok, message = request_password_reset("student@mpc.edu.ph")
        self.assertFalse(ok)
        self.assertIn("14 days", message)
        available, label = get_password_reset_button_state("student@mpc.edu.ph")
        self.assertFalse(available)
        self.assertIn("Available in", label)

    def test_non_admin_cannot_process_reset(self):
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        request_id = get_password_reset_requests(1)[1][0][0]
        ok, message = process_password_reset_request(
            2, request_id, "TemporaryPass2026"
        )
        self.assertFalse(ok)
        self.assertIn("Admin", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
