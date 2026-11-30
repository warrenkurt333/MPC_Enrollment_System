import contextlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import DB_login
from BE_Login import initialize_login_database


class LoginDatabaseInitializationTests(unittest.TestCase):
    def test_first_run_creates_required_login_schema(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = os.path.join(temp_dir, "database", "Enrollment.db")
            with patch.object(DB_login, "DATABASE_PATH", database_path):
                initialize_login_database()

            self.assertTrue(os.path.isfile(database_path))
            with contextlib.closing(sqlite3.connect(database_path)) as connection:
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                self.assertIn("users", tables)
                columns = {
                    row[1] for row in connection.execute(
                        "PRAGMA table_info(users)"
                    )
                }
                self.assertTrue({
                    "user_id", "full_name", "email", "password", "role",
                    "must_change_password", "security_question",
                    "security_answer_hash",
                }.issubset(columns))

    def test_existing_zero_byte_database_is_not_silently_recreated(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = os.path.join(temp_dir, "Enrollment.db")
            with open(database_path, "wb"):
                pass

            with patch.object(DB_login, "DATABASE_PATH", database_path):
                with self.assertRaisesRegex(RuntimeError, "empty"):
                    initialize_login_database()

            self.assertEqual(os.path.getsize(database_path), 0)

    def test_existing_database_records_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = os.path.join(temp_dir, "Enrollment.db")
            with patch.object(DB_login, "DATABASE_PATH", database_path):
                DB_login.create_tables()
                with contextlib.closing(sqlite3.connect(database_path)) as connection:
                    connection.execute(
                        "INSERT INTO users(full_name, email, password, role) "
                        "VALUES (?, ?, ?, ?)",
                        ("Test Admin", "admin@example.test", "test-hash", "Admin"),
                    )
                    connection.commit()

                initialize_login_database()

            with contextlib.closing(sqlite3.connect(database_path)) as connection:
                row = connection.execute(
                    "SELECT full_name, email, role FROM users"
                ).fetchone()
            self.assertEqual(
                row, ("Test Admin", "admin@example.test", "Admin")
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
