import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import BE_UserManagement
from BE_Login import verify_password


class TestAdminPasswordReset(unittest.TestCase):
    def setUp(self):
        handle, self.database_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.execute("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active',
                must_change_password INTEGER DEFAULT 0,
                security_question TEXT,
                security_answer_hash TEXT
            )
        """)
        self.connection.executemany("""
            INSERT INTO users (
                user_id, full_name, email, password, role,
                must_change_password, security_question, security_answer_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            (1, "Admin", "admin@example.test", "old-admin", "Admin", 0, "Q", "A"),
            (2, "Student", "student@example.test", "old-student", "Student", 0, "Q", "A"),
            (3, "Registrar", "registrar@example.test", "old-registrar", "Registrar", 0, "Q", "A"),
            (4, "Chair", "chair@example.test", "old-chair", "Program Chair", 0, "Q", "A"),
            (5, "Former Staff", "former@example.test", "old-former", "Former Registrar", 0, "Q", "A"),
        ])
        self.connection.commit()
        self.connection.close()

        self.connect_patch = patch(
            "BE_UserManagement.connect_db",
            side_effect=lambda: sqlite3.connect(self.database_path)
        )
        self.connect_patch.start()

    def tearDown(self):
        self.connect_patch.stop()
        if os.path.exists(self.database_path):
            os.remove(self.database_path)

    def test_admin_can_reset_student_and_force_account_setup(self):
        ok, message = BE_UserManagement.reset_user_password(
            1, 2, "NewStudent2026"
        )
        self.assertTrue(ok, message)

        connection = sqlite3.connect(self.database_path)
        row = connection.execute("""
            SELECT password, must_change_password,
                   security_question, security_answer_hash
            FROM users WHERE user_id = 2
        """).fetchone()
        connection.close()

        self.assertTrue(verify_password("NewStudent2026", row[0]))
        self.assertEqual(row[1], 1)
        self.assertIsNone(row[2])
        self.assertIsNone(row[3])

    def test_admin_can_reset_registrar_and_program_chair(self):
        for user_id in (3, 4):
            ok, message = BE_UserManagement.reset_user_password(
                1, user_id, "NewStaff2026"
            )
            self.assertTrue(ok, message)

            connection = sqlite3.connect(self.database_path)
            row = connection.execute(
                "SELECT password, must_change_password FROM users WHERE user_id = ?",
                (user_id,)
            ).fetchone()
            connection.close()
            self.assertTrue(verify_password("NewStaff2026", row[0]))
            self.assertEqual(row[1], 1)

    def test_inactive_admin_cannot_reset_user_password(self):
        connection = sqlite3.connect(self.database_path)
        connection.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 1"
        )
        connection.commit()
        connection.close()

        ok, message = BE_UserManagement.reset_user_password(
            1, 2, "NewStudent2026"
        )
        self.assertFalse(ok)
        self.assertIn("Admin", message)

        connection = sqlite3.connect(self.database_path)
        row = connection.execute(
            "SELECT password, must_change_password FROM users WHERE user_id = 2"
        ).fetchone()
        connection.close()
        self.assertEqual(row, ("old-student", 0))

    def test_non_admin_cannot_reset_password(self):
        ok, message = BE_UserManagement.reset_user_password(
            2, 3, "NewStaff2026"
        )
        self.assertFalse(ok)
        self.assertIn("Admin", message)

    def test_former_staff_or_unknown_account_cannot_be_reset(self):
        for user_id in (5, 999):
            ok, _message = BE_UserManagement.reset_user_password(
                1, user_id, "NewStaff2026"
            )
            self.assertFalse(ok)

    def test_weak_password_is_rejected_without_database_change(self):
        ok, _message = BE_UserManagement.reset_user_password(
            1, 2, "weak"
        )
        self.assertFalse(ok)

        connection = sqlite3.connect(self.database_path)
        row = connection.execute(
            "SELECT password, must_change_password FROM users WHERE user_id = 2"
        ).fetchone()
        connection.close()
        self.assertEqual(row, ("old-student", 0))


if __name__ == "__main__":
    unittest.main()
