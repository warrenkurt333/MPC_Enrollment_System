"""Tests for first-time Admin account setup."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_AdminSetup as setup
from BE_Login import verify_password


class AdminSetupTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:admin_setup_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.execute("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL
            )
        """)
        self.anchor.commit()
        self.connection_patcher = patch(
            "BE_AdminSetup.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def _run_setup(self, name, email, password, confirmation):
        with patch("builtins.input", side_effect=[name, email]), patch(
            "BE_AdminSetup.getpass", side_effect=[password, confirmation]
        ):
            setup.create_default_admin()

    def test_existing_admin_prevents_duplicate_setup_and_prompts(self):
        self.anchor.execute(
            "INSERT INTO users(full_name,email,password,role) "
            "VALUES ('Existing Admin','existing@mpc.edu.ph','hash','Admin')"
        )
        self.anchor.commit()
        with patch("builtins.input") as prompt, patch("BE_AdminSetup.getpass") as secret:
            setup.create_default_admin()
        prompt.assert_not_called()
        secret.assert_not_called()
        self.assertEqual(
            self.anchor.execute(
                "SELECT COUNT(*) FROM users WHERE role='Admin'"
            ).fetchone()[0],
            1,
        )

    def test_setup_rejects_missing_fields(self):
        self._run_setup("", "admin@mpc.edu.ph", "ValidPass2026", "ValidPass2026")
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            0,
        )

    def test_setup_rejects_non_mpc_email(self):
        self._run_setup("Admin User", "admin@gmail.com", "ValidPass2026", "ValidPass2026")
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            0,
        )

    def test_setup_rejects_weak_password_and_password_mismatch(self):
        self._run_setup("Admin User", "admin@mpc.edu.ph", "weak", "weak")
        self._run_setup(
            "Admin User", "admin@mpc.edu.ph", "ValidPass2026", "DifferentPass2026"
        )
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            0,
        )

    def test_setup_creates_admin_with_normalized_email_and_hashed_password(self):
        self._run_setup(
            "Admin User", " ADMIN@MPC.EDU.PH ", "ValidPass2026", "ValidPass2026"
        )
        row = self.anchor.execute(
            "SELECT full_name,email,password,role FROM users"
        ).fetchone()
        self.assertEqual(row[0], "Admin User")
        self.assertEqual(row[1], "admin@mpc.edu.ph")
        self.assertEqual(row[3], "Admin")
        self.assertTrue(verify_password("ValidPass2026", row[2]))

    def test_setup_reports_duplicate_email_integrity_error(self):
        self.anchor.execute(
            "INSERT INTO users(full_name,email,password,role) "
            "VALUES ('Existing Student','admin@mpc.edu.ph','hash','Student')"
        )
        self.anchor.commit()
        self._run_setup(
            "Admin User", "admin@mpc.edu.ph", "ValidPass2026", "ValidPass2026"
        )
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            1,
        )


    def test_module_entry_point_runs_and_detects_existing_admin(self):
        import contextlib
        import io
        import runpy
        import DB_login

        def open_test_db():
            return sqlite3.connect(self.db_uri, uri=True)

        self.anchor.execute(
            "INSERT INTO users(full_name,email,password,role) "
            "VALUES ('Existing Admin','existing@mpc.edu.ph','hash','Admin')"
        )
        self.anchor.commit()
        with patch.object(DB_login, "connect_db", side_effect=open_test_db), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            runpy.run_module("BE_AdminSetup", run_name="__main__")
        self.assertIn("An Admin account already exists", output.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
