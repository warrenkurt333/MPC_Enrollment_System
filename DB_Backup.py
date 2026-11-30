"""Consistent SQLite backup and verified database recovery utilities."""

import os
import sqlite3
import tempfile


def _integrity_ok(connection):
    result = connection.execute("PRAGMA integrity_check").fetchone()
    return bool(result and result[0] == "ok")


def create_database_backup(source_path, backup_path):
    """Create a transactionally consistent SQLite backup and verify it."""
    source_path = os.path.abspath(source_path)
    backup_path = os.path.abspath(backup_path)
    if not os.path.isfile(source_path):
        return False, "Source database does not exist."
    if source_path == backup_path:
        return False, "Backup destination must differ from the source database."

    os.makedirs(os.path.dirname(backup_path) or ".", exist_ok=True)
    temp_path = backup_path + ".tmp"
    try:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        with sqlite3.connect(source_path) as source:
            with sqlite3.connect(temp_path) as destination:
                source.backup(destination)
                if not _integrity_ok(destination):
                    raise sqlite3.DatabaseError("Backup integrity check failed.")
        os.replace(temp_path, backup_path)
        return True, backup_path
    except (OSError, sqlite3.Error) as error:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return False, f"Database backup failed: {error}"


def restore_database_backup(backup_path, target_path):
    """Restore a verified backup via a temporary file and atomic replacement."""
    backup_path = os.path.abspath(backup_path)
    target_path = os.path.abspath(target_path)
    if not os.path.isfile(backup_path):
        return False, "Backup file does not exist."
    if backup_path == target_path:
        return False, "Backup and restore target must be different files."

    os.makedirs(os.path.dirname(target_path) or ".", exist_ok=True)
    temp_path = target_path + ".restore.tmp"
    try:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        with sqlite3.connect(backup_path) as source:
            if not _integrity_ok(source):
                raise sqlite3.DatabaseError("Backup failed integrity_check.")
            with sqlite3.connect(temp_path) as destination:
                source.backup(destination)
                if not _integrity_ok(destination):
                    raise sqlite3.DatabaseError("Restored database failed integrity_check.")
                fk_errors = destination.execute("PRAGMA foreign_key_check").fetchall()
                if fk_errors:
                    raise sqlite3.DatabaseError(
                        f"Restored database has foreign-key violations: {len(fk_errors)}"
                    )
        os.replace(temp_path, target_path)
        return True, target_path
    except (OSError, sqlite3.Error) as error:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return False, f"Database recovery failed: {error}"
