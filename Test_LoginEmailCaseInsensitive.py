import contextlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import BE_Login


class CaseInsensitiveLoginEmailTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "login_test.db")
        self.password = "ValidPass2026"
        self.answer = "Bluebird"

        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            db.execute("""
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT,
                    role TEXT,
                    must_change_password INTEGER DEFAULT 0,
                    security_question TEXT,
                    security_answer_hash TEXT,
                    account_status TEXT NOT NULL DEFAULT 'Active'
                )
            """)
            db.execute("""
                INSERT INTO users (
                    user_id, full_name, email, password, role,
                    must_change_password, security_question,
                    security_answer_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                1,
                "Demo Admin",
                "Warren@mpc.edu.ph",
                BE_Login.hash_password(self.password),
                "Admin",
                0,
                "What is your favorite color?",
                BE_Login.hash_security_answer(self.answer),
            ))
            db.commit()

        self.connect_patcher = patch(
            "BE_Login.connect_db",
            side_effect=lambda: sqlite3.connect(self.database_path)
        )
        self.connect_patcher.start()

    def tearDown(self):
        self.connect_patcher.stop()
        self.temp_dir.cleanup()


    def test_login_uses_same_error_for_unknown_email_and_wrong_password(self):
        unknown_success, unknown_message = BE_Login.login_user(
            "unknown@mpc.edu.ph", "WrongPass2026"
        )
        wrong_success, wrong_message = BE_Login.login_user(
            "warren@mpc.edu.ph", "WrongPass2026"
        )

        self.assertFalse(unknown_success)
        self.assertFalse(wrong_success)
        self.assertEqual(unknown_message, wrong_message)
        self.assertNotIn("not found", unknown_message.lower())
        self.assertNotIn("incorrect password", unknown_message.lower())

    def test_recovery_lookup_uses_same_error_for_unknown_and_unconfigured_accounts(self):
        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            db.execute("""
                INSERT INTO users (
                    user_id, full_name, email, password, role,
                    must_change_password, security_question,
                    security_answer_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                2, "No Recovery Setup", "no-recovery@mpc.edu.ph",
                BE_Login.hash_password(self.password), "Student", 0, None, None
            ))
            db.commit()

        unknown_success, unknown_message = BE_Login.get_account_security_question(
            "unknown@mpc.edu.ph"
        )
        unconfigured_success, unconfigured_message = BE_Login.get_account_security_question(
            "no-recovery@mpc.edu.ph"
        )

        self.assertFalse(unknown_success)
        self.assertFalse(unconfigured_success)
        self.assertEqual(unknown_message, unconfigured_message)

    def test_password_reset_uses_same_error_for_unknown_email_and_wrong_answer(self):
        unknown_success, unknown_message = BE_Login.reset_account_password(
            "unknown@mpc.edu.ph", "WrongAnswer", "NewValidPass2026"
        )
        wrong_success, wrong_message = BE_Login.reset_account_password(
            "warren@mpc.edu.ph", "WrongAnswer", "NewValidPass2026"
        )

        self.assertFalse(unknown_success)
        self.assertFalse(wrong_success)
        self.assertEqual(unknown_message, wrong_message)

    def test_login_accepts_different_email_case(self):
        success, result = BE_Login.login_user(
            "  warren@MPC.EDU.PH  ", self.password
        )
        self.assertTrue(success, result)
        self.assertEqual(result["email"], "Warren@mpc.edu.ph")
        self.assertEqual(result["role"], "Admin")

    def test_security_question_lookup_accepts_different_email_case(self):
        success, question = BE_Login.get_account_security_question(
            "warren@MPC.EDU.PH"
        )
        self.assertTrue(success, question)
        self.assertEqual(question, "What is your favorite color?")

    def test_password_reset_accepts_different_email_case(self):
        success, message = BE_Login.reset_account_password(
            "warren@MPC.EDU.PH",
            self.answer,
            "NewValidPass2026",
        )
        self.assertTrue(success, message)

        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            stored_hash = db.execute(
                "SELECT password FROM users WHERE user_id = 1"
            ).fetchone()[0]

        self.assertTrue(
            BE_Login.verify_password("NewValidPass2026", stored_hash)
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
