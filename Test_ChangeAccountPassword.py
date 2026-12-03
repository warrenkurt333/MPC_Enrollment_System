"""Tests for authenticated password changes across all dashboard roles."""

import contextlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import BE_Login


class ChangeAccountPasswordTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "change_password.db")
        self.current_password = "CurrentPass2026"
        self.roles = ("Admin", "Registrar", "Student", "Program Chair")

        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            db.execute("""
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    role TEXT NOT NULL,
                    account_status TEXT NOT NULL DEFAULT 'Active',
                    must_change_password INTEGER NOT NULL DEFAULT 0
                )
            """)
            for user_id, role in enumerate(self.roles, start=1):
                db.execute("""
                    INSERT INTO users (
                        user_id, full_name, email, password, role,
                        must_change_password
                    ) VALUES (?, ?, ?, ?, ?, 1)
                """, (
                    user_id, "Demo " + role, f"{role.lower().replace(' ', '.')}@mpc.edu.ph",
                    BE_Login.hash_password(self.current_password), role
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

    def _stored_account(self, user_id):
        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            return db.execute(
                "SELECT password, must_change_password FROM users WHERE user_id = ?",
                (user_id,)
            ).fetchone()

    def test_each_dashboard_role_can_change_its_own_password(self):
        for user_id, role in enumerate(self.roles, start=1):
            with self.subTest(role=role):
                new_password = f"New{role.replace(' ', '')}Pass2026"
                success, message = BE_Login.change_account_password(
                    user_id, self.current_password, new_password
                )
                self.assertTrue(success, message)
                stored_hash, must_change = self._stored_account(user_id)
                self.assertTrue(BE_Login.verify_password(new_password, stored_hash))
                self.assertEqual(must_change, 0)

    def test_wrong_current_password_does_not_change_password(self):
        before = self._stored_account(1)
        success, message = BE_Login.change_account_password(
            1, "WrongCurrentPass2026", "NewSecurePass2026"
        )
        self.assertFalse(success)
        self.assertIn("Current password is incorrect", message)
        self.assertEqual(self._stored_account(1), before)

    def test_weak_new_password_is_rejected_without_database_change(self):
        before = self._stored_account(1)
        success, message = BE_Login.change_account_password(
            1, self.current_password, "weak"
        )
        self.assertFalse(success)
        self.assertIn("8 characters", message)
        self.assertEqual(self._stored_account(1), before)

    def test_new_password_must_differ_from_current_password(self):
        before = self._stored_account(1)
        success, message = BE_Login.change_account_password(
            1, self.current_password, self.current_password
        )
        self.assertFalse(success)
        self.assertIn("different", message)
        self.assertEqual(self._stored_account(1), before)

    def test_unknown_user_is_rejected(self):
        success, message = BE_Login.change_account_password(
            999, self.current_password, "NewSecurePass2026"
        )
        self.assertFalse(success)
        self.assertIn("not found", message)

    def test_unsupported_role_is_rejected(self):
        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            db.execute(
                """
                INSERT INTO users (
                    user_id, full_name, email, password, role,
                    must_change_password
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (5, "Demo Other", "other@mpc.edu.ph",
                 BE_Login.hash_password(self.current_password), "Other", 0)
            )
            db.commit()

        success, message = BE_Login.change_account_password(
            5, self.current_password, "NewSecurePass2026"
        )
        self.assertFalse(success)
        self.assertIn("not found", message)

    def test_empty_fields_are_rejected(self):
        before = self._stored_account(1)
        for values in (
            (None, self.current_password, "NewSecurePass2026"),
            (1, "", "NewSecurePass2026"),
            (1, self.current_password, ""),
        ):
            with self.subTest(values=values):
                success, message = BE_Login.change_account_password(*values)
                self.assertFalse(success)
                self.assertIn("complete", message)
                self.assertEqual(self._stored_account(1), before)

    def test_inactive_account_cannot_change_its_password(self):
        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            db.execute(
                "UPDATE users SET account_status = 'Inactive' WHERE user_id = 1"
            )
            db.commit()

        before = self._stored_account(1)
        success, message = BE_Login.change_account_password(
            1, self.current_password, "NewInactiveAdminPass2026"
        )
        self.assertFalse(success)
        self.assertIn("not authorized", message.lower())
        self.assertEqual(self._stored_account(1), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
