"""Role-specific login and first-login password setup tests."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_Login as auth


class LoginRoleAndFirstLoginTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:login_role_first_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, full_name TEXT, email TEXT,
                password TEXT, role TEXT, must_change_password INTEGER DEFAULT 0,
                security_question TEXT, security_answer_hash TEXT,
                account_status TEXT DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, user_id INTEGER,
                student_id TEXT, program TEXT, year_level TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT
            );
            CREATE TABLE program_chairs (user_id INTEGER, program_id INTEGER);
        """)
        self.password = "ValidPass2026"
        self.answer_hash = auth.hash_security_answer("Bluebird")
        self.anchor.executemany("""
            INSERT INTO users
                (user_id, full_name, email, password, role,
                 must_change_password, security_question,
                 security_answer_hash, account_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            (1, "Admin User", "admin@mpc.edu.ph", auth.hash_password(self.password),
             "Admin", 0, "Favorite bird?", self.answer_hash, "Active"),
            (2, "Student User", "student@mpc.edu.ph", auth.hash_password(self.password),
             "Student", 0, "Favorite bird?", self.answer_hash, "Active"),
            (3, "Chair User", "chair@mpc.edu.ph", auth.hash_password(self.password),
             "Program Chair", 0, "Favorite bird?", self.answer_hash, "Active"),
            (4, "Unassigned Chair", "unassigned@mpc.edu.ph", auth.hash_password(self.password),
             "Program Chair", 0, None, None, "Active"),
            (5, "Inactive Student", "inactive@mpc.edu.ph", auth.hash_password(self.password),
             "Student", 0, None, None, "Inactive"),
            (6, "First Login Student", "first@mpc.edu.ph", auth.hash_password(self.password),
             "Student", 1, "Old question?", self.answer_hash, "Active"),
            (7, "Guest User", "guest@mpc.edu.ph", auth.hash_password(self.password),
             "Guest", 0, None, None, "Active"),
        ])
        self.anchor.execute(
            "INSERT INTO students VALUES (20, 2, 'S-002', 'BSCpE', '1st Year')"
        )
        self.anchor.execute(
            "INSERT INTO students VALUES (21, 5, 'S-005', 'BSCpE', '1st Year')"
        )
        self.anchor.execute(
            "INSERT INTO students VALUES (22, 6, 'S-006', 'BSCpE', '1st Year')"
        )
        self.anchor.execute("INSERT INTO programs VALUES (30, 'BSCpE')")
        self.anchor.execute("INSERT INTO program_chairs VALUES (3, 30)")
        self.anchor.commit()

        self.connection_patcher = patch(
            "BE_Login.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_login_rejects_missing_credentials_inactive_and_unsupported_role(self):
        self.assertEqual(
            auth.login_user("", "password"),
            (False, "Please fill in all fields!"),
        )
        for email in ("inactive@mpc.edu.ph", "guest@mpc.edu.ph"):
            ok, message = auth.login_user(email, self.password)
            self.assertFalse(ok)
            self.assertTrue("inactive" in message.lower() or "invalid" in message.lower())

    def test_student_login_returns_student_academic_context(self):
        ok, data = auth.login_user("student@mpc.edu.ph", self.password)
        self.assertTrue(ok, data)
        self.assertEqual(data["student_id"], "S-002")
        self.assertEqual(data["program"], "BSCpE")
        self.assertEqual(data["year_level"], "1st Year")

    def test_student_login_rejects_missing_student_record(self):
        self.anchor.execute("DELETE FROM students WHERE user_id=2")
        self.anchor.commit()
        ok, message = auth.login_user("student@mpc.edu.ph", self.password)
        self.assertFalse(ok)
        self.assertEqual(message, "Student record not found!")

    def test_program_chair_login_requires_and_returns_program_assignment(self):
        ok, message = auth.login_user("unassigned@mpc.edu.ph", self.password)
        self.assertFalse(ok)
        self.assertIn("No program assigned", message)

        ok, data = auth.login_user("chair@mpc.edu.ph", self.password)
        self.assertTrue(ok, data)
        self.assertEqual(data["program_id"], 30)
        self.assertEqual(data["program_code"], "BSCpE")

    def test_first_login_setup_validates_fields_and_password(self):
        self.assertEqual(
            auth.complete_first_login(6, "", None, None),
            (False, "Please enter and confirm your new password."),
        )
        ok, message = auth.complete_first_login(6, "weak")
        self.assertFalse(ok)
        self.assertIn("8 characters", message)

    def test_first_login_setup_updates_password_and_clears_legacy_recovery_fields(self):
        ok, message = auth.complete_first_login(
            6, "NewSecurePass2026", "ignored", "ignored"
        )
        self.assertTrue(ok, message)
        row = self.anchor.execute("""
            SELECT password, must_change_password, security_question,
                   security_answer_hash
            FROM users WHERE user_id=6
        """).fetchone()
        self.assertTrue(auth.verify_password("NewSecurePass2026", row[0]))
        self.assertEqual(row[1:], (0, None, None))

    def test_first_login_setup_requires_pending_active_account(self):
        for user_id in (1, 5, 999):
            ok, message = auth.complete_first_login(user_id, "NewSecurePass2026")
            self.assertFalse(ok)
            self.assertIn("not pending", message.lower())

    def test_first_login_setup_database_failure_is_rolled_back(self):
        self.anchor.executescript("""
            CREATE TRIGGER reject_first_login_password
            BEFORE UPDATE OF password ON users
            WHEN NEW.user_id = 6
            BEGIN SELECT RAISE(ABORT, 'first login write blocked'); END;
        """)
        self.anchor.commit()
        ok, message = auth.complete_first_login(6, "NewSecurePass2026")
        self.assertFalse(ok)
        self.assertIn("Unable to complete", message)
        self.assertEqual(
            self.anchor.execute(
                "SELECT must_change_password FROM users WHERE user_id=6"
            ).fetchone()[0],
            1,
        )

    def test_security_answer_verification_handles_valid_invalid_and_malformed_hashes(self):
        self.assertTrue(auth.verify_security_answer("  BLUEBIRD ", self.answer_hash))
        self.assertFalse(auth.verify_security_answer("Robin", self.answer_hash))
        for answer, stored in ((None, self.answer_hash), ("Bird", None), ("Bird", "bad-hash")):
            self.assertFalse(auth.verify_security_answer(answer, stored))


if __name__ == "__main__":
    unittest.main(verbosity=2)
