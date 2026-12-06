import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import BE_Login


class LoginAccountRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "account_recovery.db")
        self.answer_hash = BE_Login.hash_security_answer("Blue River")
        self.connection = sqlite3.connect(self.path)
        self.connection.execute("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT,
                email TEXT UNIQUE,
                password TEXT,
                role TEXT,
                must_change_password INTEGER DEFAULT 0,
                security_question TEXT,
                security_answer_hash TEXT
            )
        """)
        self.connection.execute("""
            INSERT INTO users VALUES
                (1, 'Student', 'student@mpc.edu.ph', 'old-hash', 'Student',
                 0, 'What is your favorite color?', ?)
        """, (self.answer_hash,))
        self.connection.commit()
        self.patcher = patch(
            "BE_Login.connect_db",
            side_effect=lambda: sqlite3.connect(self.path),
        )
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.connection.close()
        self.temp_dir.cleanup()

    def test_get_security_question_validates_blank_unknown_and_missing_question(self):
        self.assertEqual(
            BE_Login.get_account_security_question(""),
            (False, "Please enter your school email."),
        )
        ok, message = BE_Login.get_account_security_question("unknown@mpc.edu.ph")
        self.assertFalse(ok)
        self.assertIn("Unable to verify", message)

        self.connection.execute(
            "UPDATE users SET security_question=NULL WHERE user_id=1"
        )
        self.connection.commit()
        ok, message = BE_Login.get_account_security_question("student@mpc.edu.ph")
        self.assertFalse(ok)
        self.assertIn("Unable to verify", message)

    def test_get_security_question_returns_saved_question_case_insensitively(self):
        ok, question = BE_Login.get_account_security_question("STUDENT@MPC.EDU.PH")
        self.assertTrue(ok)
        self.assertEqual(question, "What is your favorite color?")

    def test_password_recovery_validates_required_fields_strength_and_answer(self):
        for args in (
            ("", "Blue River", "NewPassword2026"),
            ("student@mpc.edu.ph", "", "NewPassword2026"),
            ("student@mpc.edu.ph", "Blue River", ""),
        ):
            ok, message = BE_Login.reset_account_password(*args)
            self.assertFalse(ok)
            self.assertIn("complete", message)

        ok, message = BE_Login.reset_account_password(
            "student@mpc.edu.ph", "Blue River", "weak"
        )
        self.assertFalse(ok)
        self.assertIn("8 characters", message)

        ok, message = BE_Login.reset_account_password(
            "unknown@mpc.edu.ph", "Blue River", "NewPassword2026"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to verify", message)

        ok, message = BE_Login.reset_account_password(
            "student@mpc.edu.ph", "Wrong Answer", "NewPassword2026"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to verify", message)

    def test_password_recovery_successfully_updates_account(self):
        ok, message = BE_Login.reset_account_password(
            "STUDENT@MPC.EDU.PH", " blue RIVER ", "NewPassword2026"
        )
        self.assertTrue(ok, message)
        stored = self.connection.execute(
            "SELECT password, must_change_password FROM users WHERE user_id=1"
        ).fetchone()
        self.assertTrue(BE_Login.verify_password("NewPassword2026", stored[0]))
        self.assertEqual(stored[1], 0)

    def test_password_recovery_handles_ignored_update_and_sql_error(self):
        self.connection.execute("""
            CREATE TRIGGER ignore_recovery_update
            BEFORE UPDATE OF password ON users
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)
        self.connection.commit()
        ok, message = BE_Login.reset_account_password(
            "student@mpc.edu.ph", "Blue River", "NewPassword2026"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to update the password", message)

        self.connection.execute("DROP TRIGGER ignore_recovery_update")
        self.connection.execute("""
            CREATE TRIGGER fail_recovery_update
            BEFORE UPDATE OF password ON users
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        ok, message = BE_Login.reset_account_password(
            "student@mpc.edu.ph", "Blue River", "NewPassword2026"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to reset password", message)


    def test_authenticated_password_change_handles_zero_rowcount_and_exception(self):
        class FakeCursor:
            def __init__(self, fail_update=False):
                self.rowcount = 0
                self.fail_update = fail_update
                self.calls = 0
            def execute(self, query, _params=()):
                self.calls += 1
                if self.calls == 1:
                    return
                if self.fail_update:
                    raise RuntimeError("simulated update failure")
                self.rowcount = 0
            def fetchone(self):
                return (BE_Login.hash_password("CurrentPass2026"), "Student")

        class FakeConnection:
            def __init__(self, fail_update=False):
                self.fake_cursor = FakeCursor(fail_update)
            def cursor(self):
                return self.fake_cursor
            def rollback(self):
                pass
            def commit(self):
                pass
            def close(self):
                pass

        with patch("BE_Login.connect_db", return_value=FakeConnection()):
            ok, message = BE_Login.change_account_password(
                1, "CurrentPass2026", "NewPassword2026"
            )
        self.assertFalse(ok)
        self.assertIn("Unable to change password", message)

        with patch("BE_Login.connect_db", return_value=FakeConnection(True)):
            ok, message = BE_Login.change_account_password(
                1, "CurrentPass2026", "NewPassword2026"
            )
        self.assertFalse(ok)
        self.assertIn("Unable to change password", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
