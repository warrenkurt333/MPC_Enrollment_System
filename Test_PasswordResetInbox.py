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


    def _insert_request_for(self, user_id):
        from BE_PasswordResetRequests import _ensure_reset_tables
        connection = sqlite3.connect(self.path)
        cursor = connection.cursor()
        _ensure_reset_tables(cursor)
        cursor.execute(
            "INSERT INTO password_reset_requests(user_id, status) VALUES (?, 'Pending')",
            (user_id,),
        )
        request_id = cursor.lastrowid
        connection.commit()
        connection.close()
        return request_id

    def test_invalid_email_and_ineligible_accounts_do_not_reveal_account_existence(self):
        ok, message = request_password_reset("not-an-email")
        self.assertFalse(ok)
        self.assertIn("registered school email", message)

        connection = sqlite3.connect(self.path)
        connection.execute("""
            INSERT INTO users VALUES
                (3, 'Admin', 'other-admin@mpc.edu.ph', 'hash', 'Admin', 'Active', 0, NULL, NULL),
                (4, 'Inactive Student', 'inactive@mpc.edu.ph', 'hash', 'Student', 'Inactive', 0, NULL, NULL)
        """)
        connection.commit()
        connection.close()

        for email in (
            "unknown@mpc.edu.ph",
            "other-admin@mpc.edu.ph",
            "inactive@mpc.edu.ph",
        ):
            ok, message = request_password_reset(email)
            self.assertTrue(ok)
            self.assertIn("If this email belongs", message)

        connection = sqlite3.connect(self.path)
        count = connection.execute(
            "SELECT COUNT(*) FROM password_reset_requests"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(count, 0)

    def test_request_after_expired_cooldown_is_allowed_again(self):
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        connection = sqlite3.connect(self.path)
        connection.execute(
            "UPDATE password_reset_requests SET status='Completed' WHERE user_id=2"
        )
        connection.execute("""
            INSERT INTO password_reset_cooldowns(user_id, last_reset_at)
            VALUES (2, datetime('now', '-30 days'))
        """)
        connection.commit()
        connection.close()

        ok, message = request_password_reset("student@mpc.edu.ph")
        self.assertTrue(ok, message)
        self.assertIn("sent to the Admin Inbox", message)

    def test_button_state_fails_open_for_invalid_unknown_and_missing_cooldown_table(self):
        self.assertEqual(
            get_password_reset_button_state("bad-email"),
            (True, "Forgot Password?"),
        )
        self.assertEqual(
            get_password_reset_button_state("unknown@mpc.edu.ph"),
            (True, "Forgot Password?"),
        )

        connection = sqlite3.connect(self.path)
        connection.execute("DROP TABLE IF EXISTS password_reset_cooldowns")
        connection.commit()
        connection.close()
        available, label = get_password_reset_button_state("student@mpc.edu.ph")
        self.assertTrue(available)
        self.assertEqual(label, "Forgot Password?")

    def test_admin_inbox_rejects_non_admin_and_inactive_admin(self):
        ok, message = get_password_reset_requests(2)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        connection = sqlite3.connect(self.path)
        connection.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=1"
        )
        connection.commit()
        connection.close()
        ok, message = get_password_reset_requests(1)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_admin_inbox_database_error_is_reported(self):
        connection = sqlite3.connect(self.path)
        connection.execute("DROP TABLE users")
        connection.commit()
        connection.close()
        ok, message = get_password_reset_requests(1)
        self.assertFalse(ok)
        self.assertIn("Unable to load password reset inbox", message)

    def test_processing_rejects_weak_password_invalid_id_and_missing_request(self):
        self.assertTrue(request_password_reset("student@mpc.edu.ph")[0])
        request_id = get_password_reset_requests(1)[1][0][0]

        ok, message = process_password_reset_request(1, request_id, "weak")
        self.assertFalse(ok)
        self.assertIn("8 characters", message)

        ok, message = process_password_reset_request(1, "not-an-id", "TemporaryPass2026")
        self.assertFalse(ok)
        self.assertIn("Invalid password reset request", message)

        ok, message = process_password_reset_request(1, 9999, "TemporaryPass2026")
        self.assertFalse(ok)
        self.assertIn("no longer pending", message)

    def test_processing_rejects_non_admin_inactive_admin_and_ineligible_target(self):
        request_id = self._insert_request_for(2)
        ok, message = process_password_reset_request(2, request_id, "TemporaryPass2026")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        connection = sqlite3.connect(self.path)
        connection.execute("""
            INSERT INTO users VALUES
                (3, 'Admin Target', 'target-admin@mpc.edu.ph', 'hash', 'Admin', 'Active', 0, NULL, NULL)
        """)
        connection.commit()
        connection.close()
        admin_target_request = self._insert_request_for(3)
        ok, message = process_password_reset_request(1, admin_target_request, "TemporaryPass2026")
        self.assertFalse(ok)
        self.assertIn("not eligible", message)

        connection = sqlite3.connect(self.path)
        connection.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=1"
        )
        connection.commit()
        connection.close()
        ok, message = process_password_reset_request(1, request_id, "TemporaryPass2026")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_processing_rolls_back_when_target_account_update_fails(self):
        request_id = self._insert_request_for(2)
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TRIGGER block_password_reset
            BEFORE UPDATE OF password ON users
            WHEN NEW.user_id = 2
            BEGIN SELECT RAISE(ABORT, 'password update blocked'); END;
        """)
        connection.commit()
        connection.close()

        ok, message = process_password_reset_request(
            1, request_id, "TemporaryPass2026"
        )
        self.assertFalse(ok)
        self.assertIn("password update blocked", message)

        connection = sqlite3.connect(self.path)
        status = connection.execute(
            "SELECT status FROM password_reset_requests WHERE request_id=?",
            (request_id,),
        ).fetchone()[0]
        password = connection.execute(
            "SELECT password FROM users WHERE user_id=2"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(status, "Pending")
        self.assertEqual(password, "oldhash")

    def test_request_database_error_returns_safe_failure(self):
        connection = sqlite3.connect(self.path)
        connection.execute("DROP TABLE users")
        connection.commit()
        connection.close()
        ok, message = request_password_reset("student@mpc.edu.ph")
        self.assertFalse(ok)
        self.assertIn("Unable to submit password reset request", message)


    def test_request_insert_integrity_conflict_returns_safe_message(self):
        connection = sqlite3.connect(self.path)
        from BE_PasswordResetRequests import _ensure_reset_tables
        _ensure_reset_tables(connection.cursor())
        connection.execute("""
            CREATE TRIGGER reject_reset_request
            BEFORE INSERT ON password_reset_requests
            BEGIN
                SELECT RAISE(ABORT, 'simulated integrity conflict');
            END
        """)
        connection.commit()
        connection.close()

        ok, message = request_password_reset("student@mpc.edu.ph")
        self.assertFalse(ok)
        self.assertIn("database integrity conflict", message)

    def test_button_state_for_account_without_cooldown_and_expired_cooldown(self):
        self.assertEqual(
            get_password_reset_button_state("student@mpc.edu.ph"),
            (True, "Forgot Password?"),
        )
        connection = sqlite3.connect(self.path)
        from BE_PasswordResetRequests import _ensure_reset_tables
        _ensure_reset_tables(connection.cursor())
        connection.execute("""
            INSERT INTO password_reset_cooldowns(user_id, last_reset_at)
            VALUES (2, datetime('now', '-20 days'))
        """)
        connection.commit()
        connection.close()
        self.assertEqual(
            get_password_reset_button_state("student@mpc.edu.ph"),
            (True, "Forgot Password?"),
        )

    def test_processing_rejects_target_update_and_request_completion_rowcount_races(self):
        request_id = self._insert_request_for(2)
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TRIGGER ignore_reset_target_update
            BEFORE UPDATE OF password ON users
            WHEN OLD.user_id = 2
            BEGIN SELECT RAISE(IGNORE); END;
        """)
        connection.commit()
        connection.close()
        ok, message = process_password_reset_request(
            1, request_id, "TemporaryPass2026"
        )
        self.assertFalse(ok)
        self.assertIn("target account is inactive or unavailable", message)

        connection = sqlite3.connect(self.path)
        connection.execute("DROP TRIGGER ignore_reset_target_update")
        connection.execute("""
            CREATE TRIGGER ignore_reset_request_completion
            BEFORE UPDATE OF status ON password_reset_requests
            WHEN OLD.request_id = 1 AND NEW.status = 'Completed'
            BEGIN SELECT RAISE(IGNORE); END;
        """)
        connection.commit()
        connection.close()
        ok, message = process_password_reset_request(
            1, request_id, "TemporaryPass2026"
        )
        self.assertFalse(ok)
        self.assertIn("already processed", message)


    def test_button_state_returns_available_when_cooldown_row_is_absent(self):
        connection = sqlite3.connect(self.path)
        connection.execute("""
            CREATE TABLE password_reset_cooldowns (
                user_id INTEGER PRIMARY KEY,
                last_reset_at TEXT
            )
        """)
        connection.commit()
        connection.close()

        self.assertEqual(
            get_password_reset_button_state("student@mpc.edu.ph"),
            (True, "Forgot Password?"),
        )

    def test_integrity_race_rechecks_pending_request_and_handles_failed_recheck(self):
        class FakeCursor:
            def __init__(self):
                self.result = None
                self.pending_selects = 0
            def execute(self, sql, _params=()):
                if "FROM users" in sql:
                    self.result = (2, "Student", "Active")
                elif "FROM password_reset_cooldowns" in sql:
                    self.result = None
                elif "SELECT request_id FROM password_reset_requests" in sql:
                    self.pending_selects += 1
                    if self.pending_selects == 1:
                        self.result = None
                    else:
                        raise sqlite3.OperationalError("simulated recheck failure")
                elif "INSERT INTO password_reset_requests" in sql:
                    raise sqlite3.IntegrityError("simulated insert race")
                return self
            def fetchone(self):
                return self.result

        class FakeConnection:
            def __init__(self):
                self.fake_cursor = FakeCursor()
            def cursor(self):
                return self.fake_cursor
            def commit(self):
                pass
            def rollback(self):
                pass
            def close(self):
                pass

        with patch(
            "BE_PasswordResetRequests.connect_db",
            return_value=FakeConnection(),
        ), patch("BE_PasswordResetRequests._ensure_reset_tables"):
            ok, message = request_password_reset("student@mpc.edu.ph")

        self.assertFalse(ok)
        self.assertIn("database integrity conflict", message)


    def test_integrity_race_returns_existing_pending_request_message(self):
        class FakeCursor:
            def __init__(self):
                self.result = None
                self.pending_selects = 0
            def execute(self, sql, _params=()):
                if "FROM users" in sql:
                    self.result = (2, "Student", "Active")
                elif "FROM password_reset_cooldowns" in sql:
                    self.result = None
                elif "SELECT request_id FROM password_reset_requests" in sql:
                    self.pending_selects += 1
                    self.result = None if self.pending_selects == 1 else (99,)
                elif "INSERT INTO password_reset_requests" in sql:
                    raise sqlite3.IntegrityError("simulated insert race")
                return self
            def fetchone(self):
                return self.result

        class FakeConnection:
            def __init__(self):
                self.fake_cursor = FakeCursor()
            def cursor(self):
                return self.fake_cursor
            def commit(self):
                pass
            def rollback(self):
                pass
            def close(self):
                pass

        with patch(
            "BE_PasswordResetRequests.connect_db",
            return_value=FakeConnection(),
        ), patch("BE_PasswordResetRequests._ensure_reset_tables"):
            ok, message = request_password_reset("student@mpc.edu.ph")
        self.assertTrue(ok)
        self.assertEqual(
            message,
            "Your password reset request is already in the Admin Inbox.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
