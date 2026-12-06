"""Tests for Admin-controlled student account and academic lifecycle operations."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_AccountLifecycle as lifecycle


class AccountLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:account_lifecycle_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active',
                full_name TEXT,
                email TEXT
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT,
                academic_status TEXT DEFAULT 'Continuing',
                program TEXT,
                year_level TEXT
            );
            INSERT INTO users VALUES
                (1, 'Admin', 'Active', 'Admin User', 'admin@mpc.edu.ph'),
                (2, 'Student', 'Active', 'Student One', 'one@mpc.edu.ph'),
                (3, 'Registrar', 'Active', 'Registrar User', 'registrar@mpc.edu.ph'),
                (4, 'Admin', 'Inactive', 'Inactive Admin', 'inactive@mpc.edu.ph');
            INSERT INTO students VALUES
                (10, 2, 'S-001', 'Continuing', 'BSCpE', '1st Year');
        """)
        self.anchor.commit()

        self.connection_patcher = patch(
            "BE_AccountLifecycle.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.audit_patcher = patch("BE_AccountLifecycle.set_audit_actor")
        self.audit_patcher.start()
        self.addCleanup(self.audit_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_invalid_account_status_is_rejected_before_database_access(self):
        with patch("BE_AccountLifecycle.connect_db") as connect:
            ok, message = lifecycle.set_account_status(1, 2, "Deleted")
        self.assertFalse(ok)
        self.assertEqual(message, "Invalid account status.")
        connect.assert_not_called()

    def test_account_status_requires_active_admin(self):
        for admin_id in (3, 4, 999):
            ok, message = lifecycle.set_account_status(admin_id, 2, "Inactive")
            self.assertFalse(ok)
            self.assertEqual(message, "Admin authorization required.")

    def test_account_status_only_targets_existing_student_accounts(self):
        for target_id in (3, 999):
            ok, message = lifecycle.set_account_status(1, target_id, "Inactive")
            self.assertFalse(ok)
            self.assertIn("Student account not found", message)

    def test_account_status_update_preserves_student_record(self):
        ok, message = lifecycle.set_account_status(1, 2, "Suspended")
        self.assertTrue(ok, message)
        self.assertEqual(
            self.anchor.execute(
                "SELECT account_status FROM users WHERE user_id=2"
            ).fetchone()[0],
            "Suspended",
        )
        self.assertEqual(
            self.anchor.execute(
                "SELECT student_id FROM students WHERE user_id=2"
            ).fetchone()[0],
            "S-001",
        )

    def test_account_status_database_failure_rolls_back(self):
        self.anchor.executescript("""
            CREATE TRIGGER block_account_status
            BEFORE UPDATE OF account_status ON users
            BEGIN SELECT RAISE(ABORT, 'account status write blocked'); END;
        """)
        self.anchor.commit()
        ok, message = lifecycle.set_account_status(1, 2, "Inactive")
        self.assertFalse(ok)
        self.assertIn("account status write blocked", message)
        self.assertEqual(
            self.anchor.execute(
                "SELECT account_status FROM users WHERE user_id=2"
            ).fetchone()[0],
            "Active",
        )

    def test_invalid_academic_status_is_rejected_before_database_access(self):
        with patch("BE_AccountLifecycle.connect_db") as connect:
            ok, message = lifecycle.set_student_academic_status(1, 2, "Expelled")
        self.assertFalse(ok)
        self.assertEqual(message, "Invalid academic status.")
        connect.assert_not_called()

    def test_academic_status_requires_active_admin(self):
        for admin_id in (3, 4, 999):
            ok, message = lifecycle.set_student_academic_status(
                admin_id, 2, "Graduated"
            )
            self.assertFalse(ok)
            self.assertEqual(message, "Admin authorization required.")

    def test_academic_status_requires_student_record(self):
        for student_user_id in (3, 999):
            ok, message = lifecycle.set_student_academic_status(
                1, student_user_id, "Transferred"
            )
            self.assertFalse(ok)
            self.assertEqual(message, "Student record not found.")

    def test_academic_status_update_is_independent_of_login_status(self):
        ok, message = lifecycle.set_student_academic_status(1, 2, "Leave of Absence")
        self.assertTrue(ok, message)
        row = self.anchor.execute("""
            SELECT u.account_status, st.academic_status
            FROM users u JOIN students st ON st.user_id=u.user_id
            WHERE u.user_id=2
        """).fetchone()
        self.assertEqual(row, ("Active", "Leave of Absence"))

    def test_academic_status_database_failure_rolls_back(self):
        self.anchor.executescript("""
            CREATE TRIGGER block_academic_status
            BEFORE UPDATE OF academic_status ON students
            BEGIN SELECT RAISE(ABORT, 'academic status write blocked'); END;
        """)
        self.anchor.commit()
        ok, message = lifecycle.set_student_academic_status(1, 2, "Graduated")
        self.assertFalse(ok)
        self.assertIn("academic status write blocked", message)
        self.assertEqual(
            self.anchor.execute(
                "SELECT academic_status FROM students WHERE user_id=2"
            ).fetchone()[0],
            "Continuing",
        )

    def test_lifecycle_query_requires_active_admin(self):
        for admin_id in (3, 4, 999):
            ok, message = lifecycle.get_student_lifecycle(admin_id)
            self.assertFalse(ok)
            self.assertEqual(message, "Admin authorization required.")

    def test_lifecycle_query_returns_searchable_student_records(self):
        ok, rows = lifecycle.get_student_lifecycle(1, "S-001")
        self.assertTrue(ok)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "S-001")
        self.assertEqual(rows[0][2], "Student One")

        ok, rows = lifecycle.get_student_lifecycle(1, "not-found")
        self.assertTrue(ok)
        self.assertEqual(rows, [])

    def test_lifecycle_query_database_failure_returns_safe_error(self):
        self.anchor.execute("DROP TABLE students")
        self.anchor.commit()
        ok, message = lifecycle.get_student_lifecycle(1)
        self.assertFalse(ok)
        self.assertIn("Unable to load student lifecycle records", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
