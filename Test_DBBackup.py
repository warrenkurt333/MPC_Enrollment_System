import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from unittest.mock import patch

import DB_Backup


@contextmanager
def _database_connection(path):
    """Open a test database and always close its SQLite connection.

    sqlite3.Connection's context manager handles transactions, but does not
    close the connection. Windows cannot remove a temporary database while
    a connection still holds the file open, so pair transaction handling with
    contextlib.closing.
    """
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            yield connection


class DatabaseBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.source = os.path.join(self.temp_dir.name, "source.db")
        self.backup = os.path.join(self.temp_dir.name, "backup.db")
        self.target = os.path.join(self.temp_dir.name, "restored.db")
        with _database_connection(self.source) as connection:
            connection.execute("CREATE TABLE records (record_id INTEGER PRIMARY KEY, value TEXT)")
            connection.execute("INSERT INTO records(value) VALUES ('preserve me')")

    def test_create_backup_rejects_missing_source_and_same_destination(self):
        ok, message = DB_Backup.create_database_backup(
            os.path.join(self.temp_dir.name, "missing.db"), self.backup
        )
        self.assertFalse(ok)
        self.assertIn("does not exist", message)

        ok, message = DB_Backup.create_database_backup(self.source, self.source)
        self.assertFalse(ok)
        self.assertIn("must differ", message)

    def test_create_and_restore_backup_preserve_database_content(self):
        ok, result = DB_Backup.create_database_backup(self.source, self.backup)
        self.assertTrue(ok, result)
        self.assertTrue(os.path.isfile(self.backup))

        ok, result = DB_Backup.restore_database_backup(self.backup, self.target)
        self.assertTrue(ok, result)
        with _database_connection(self.target) as connection:
            row = connection.execute("SELECT value FROM records").fetchone()
        self.assertEqual(row, ("preserve me",))

    def test_create_backup_cleans_temp_file_after_integrity_failure(self):
        with patch.object(DB_Backup, "_integrity_ok", return_value=False):
            ok, message = DB_Backup.create_database_backup(self.source, self.backup)
        self.assertFalse(ok)
        self.assertIn("integrity check failed", message)
        self.assertFalse(os.path.exists(self.backup + ".tmp"))

    def test_create_backup_reports_replace_error_and_cleans_temp_file(self):
        with patch.object(DB_Backup.os, "replace", side_effect=OSError("replace denied")):
            ok, message = DB_Backup.create_database_backup(self.source, self.backup)
        self.assertFalse(ok)
        self.assertIn("replace denied", message)
        self.assertFalse(os.path.exists(self.backup + ".tmp"))

    def test_cleanup_temp_file_does_not_mask_cleanup_error(self):
        temp_path = self.backup + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            handle.write("temporary")
        with patch.object(DB_Backup.os, "remove", side_effect=PermissionError("locked")):
            message = DB_Backup._cleanup_temp_file(temp_path)
        self.assertIn("cleanup also failed", message)
        self.assertTrue(os.path.exists(temp_path))

    def test_restore_rejects_missing_backup_and_same_target(self):
        ok, message = DB_Backup.restore_database_backup(
            os.path.join(self.temp_dir.name, "missing.db"), self.target
        )
        self.assertFalse(ok)
        self.assertIn("does not exist", message)

        ok, message = DB_Backup.restore_database_backup(self.source, self.source)
        self.assertFalse(ok)
        self.assertIn("must be different", message)

    def test_restore_rejects_corrupt_backup_and_preserves_existing_target(self):
        with open(self.backup, "wb") as handle:
            handle.write(b"not a sqlite database")
        with open(self.target, "w", encoding="utf-8") as handle:
            handle.write("existing target")
        ok, message = DB_Backup.restore_database_backup(self.backup, self.target)
        self.assertFalse(ok)
        self.assertIn("recovery failed", message)
        with open(self.target, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "existing target")

    def test_restore_rejects_backup_with_foreign_key_violations(self):
        with _database_connection(self.backup) as connection:
            connection.execute("PRAGMA foreign_keys = OFF")
            connection.executescript("""
                CREATE TABLE parent (id INTEGER PRIMARY KEY);
                CREATE TABLE child (
                    id INTEGER PRIMARY KEY,
                    parent_id INTEGER REFERENCES parent(id)
                );
                INSERT INTO child VALUES (1, 999);
            """)
        ok, message = DB_Backup.restore_database_backup(self.backup, self.target)
        self.assertFalse(ok)
        self.assertIn("foreign-key violations", message)
        self.assertFalse(os.path.exists(self.target + ".restore.tmp"))

    def test_restore_cleans_temp_file_when_atomic_replace_fails(self):
        with patch.object(DB_Backup.os, "replace", side_effect=OSError("target locked")):
            ok, message = DB_Backup.restore_database_backup(self.source, self.target)
        self.assertFalse(ok)
        self.assertIn("target locked", message)
        self.assertFalse(os.path.exists(self.target + ".restore.tmp"))

    def test_create_backup_removes_stale_temporary_file_before_copying(self):
        temp_path = self.backup + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            handle.write("stale")
        ok, result = DB_Backup.create_database_backup(self.source, self.backup)
        self.assertTrue(ok, result)
        self.assertFalse(os.path.exists(temp_path))

    def test_restore_removes_stale_temporary_file_before_copying(self):
        DB_Backup.create_database_backup(self.source, self.backup)
        temp_path = self.target + ".restore.tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            handle.write("stale")
        ok, result = DB_Backup.restore_database_backup(self.backup, self.target)
        self.assertTrue(ok, result)
        self.assertFalse(os.path.exists(temp_path))

    def test_restore_rejects_backup_that_fails_initial_integrity_check(self):
        with patch.object(DB_Backup, "_integrity_ok", return_value=False):
            ok, message = DB_Backup.restore_database_backup(self.source, self.target)
        self.assertFalse(ok)
        self.assertIn("failed integrity_check", message)

    def test_restore_rejects_copy_that_fails_integrity_check(self):
        with patch.object(DB_Backup, "_integrity_ok", side_effect=[True, False]):
            ok, message = DB_Backup.restore_database_backup(self.source, self.target)
        self.assertFalse(ok)
        self.assertIn("Restored database failed integrity_check", message)
        self.assertFalse(os.path.exists(self.target + ".restore.tmp"))


if __name__ == "__main__":
    unittest.main()
