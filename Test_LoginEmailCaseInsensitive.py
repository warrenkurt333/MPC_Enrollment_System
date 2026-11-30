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
                    security_answer_hash TEXT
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
