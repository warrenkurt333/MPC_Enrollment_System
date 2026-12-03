import os
import sqlite3
from contextlib import closing
import tempfile
import unittest
from unittest.mock import patch

import DB_login
from DB_Backup import create_database_backup, restore_database_backup


class DatabaseSecurityControlsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "Enrollment.db")
        self.path_patch = patch.object(DB_login, "DATABASE_PATH", self.database_path)
        self.path_patch.start()
        DB_login.create_tables()

    def tearDown(self):
        self.path_patch.stop()
        self.temp_dir.cleanup()

    def test_foreign_keys_are_enabled_on_every_application_connection(self):
        first = DB_login.connect_db()
        second = DB_login.connect_db()
        try:
            self.assertEqual(first.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(second.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        finally:
            first.close()
            second.close()

    def test_audit_log_captures_insert_update_delete_and_actor(self):
        connection = DB_login.connect_db(actor_user_id=1)
        try:
            connection.execute(
                "INSERT INTO users(full_name, email, password, role) "
                "VALUES (?, ?, ?, ?)",
                ("Audit Test", "audit@example.test", "hash", "Admin"),
            )
            user_id = connection.execute(
                "SELECT user_id FROM users WHERE email = ?",
                ("audit@example.test",),
            ).fetchone()[0]
            connection.execute(
                "UPDATE users SET full_name = ? WHERE user_id = ?",
                ("Updated Audit Test", user_id),
            )
            connection.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
            rows = connection.execute("""
                SELECT actor_user_id, action, entity_type, old_values, new_values
                FROM audit_log
                WHERE entity_type = 'users'
                ORDER BY audit_id
            """).fetchall()
            self.assertEqual([row[1] for row in rows], ["INSERT", "UPDATE", "DELETE"])
            self.assertTrue(all(row[0] == 1 for row in rows))
            self.assertIn("Audit Test", rows[0][4])
            self.assertIn("Updated Audit Test", rows[1][4])
            self.assertIn("Updated Audit Test", rows[2][3])
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Audit records are immutable"):
                connection.execute("DELETE FROM audit_log WHERE audit_id = ?", (1,))
        finally:
            connection.close()

    def test_released_grade_cannot_be_changed_or_deleted_without_correction_flow(self):
        connection = DB_login.connect_db()
        try:
            connection.executescript("""
                INSERT INTO users(full_name, email, password, role)
                VALUES ('Test Student', 'student@example.test', 'hash', 'Student');
                INSERT INTO students(user_id, student_id, program, year_level)
                VALUES (1, 'ST-1', 'BSCpE', '1st Year');
                INSERT INTO academic_periods(school_year, semester)
                VALUES ('2099-2100', 'First Semester');
                INSERT INTO programs(program_code, program_name)
                VALUES ('TEST', 'Test Program');
                INSERT INTO subjects(subject_code, subject_title, units)
                VALUES ('TEST101', 'Test Subject', 3);
                INSERT INTO curriculum_subjects(
                    program_id, subject_id, year_level, semester
                ) VALUES (1, 1, '1st Year', 'First Semester');
                INSERT INTO student_subjects(
                    student_record_id, curriculum_subject_id, academic_period_id
                ) VALUES (1, 1, 1);
                INSERT INTO grades(student_subject_id, final_grade, is_released)
                VALUES (1, '2.00', 1);
            """)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "correction workflow"):
                connection.execute(
                    "UPDATE grades SET final_grade = '1.00' WHERE grade_id = 1"
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "cannot be deleted"):
                connection.execute("DELETE FROM grades WHERE grade_id = 1")

            DB_login.authorize_released_grade_correction(connection)
            connection.execute(
                "UPDATE grades SET final_grade = '1.00' WHERE grade_id = 1"
            )
            self.assertEqual(
                connection.execute(
                    "SELECT final_grade FROM grades WHERE grade_id = 1"
                ).fetchone()[0],
                "1.00",
            )
        finally:
            connection.close()

    def test_finalized_enrollment_history_cannot_be_deleted(self):
        connection = DB_login.connect_db()
        try:
            connection.executescript("""
                INSERT INTO users(full_name, email, password, role)
                VALUES ('Test Student', 'student2@example.test', 'hash', 'Student');
                INSERT INTO students(user_id, student_id, program, year_level)
                VALUES (1, 'ST-2', 'BSCpE', '1st Year');
                INSERT INTO academic_periods(school_year, semester)
                VALUES ('2098-2099', 'First Semester');
                INSERT INTO enrollments(student_record_id, academic_period_id, status)
                VALUES (1, 1, 'Enrolled');
            """)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "history cannot be deleted"):
                connection.execute("DELETE FROM enrollments WHERE enrollment_id = 1")
        finally:
            connection.close()

    def test_backup_and_restore_preserve_records_and_pass_integrity_check(self):
        backup_path = os.path.join(self.temp_dir.name, "backups", "Enrollment.bak")
        restored_path = os.path.join(self.temp_dir.name, "restored.db")
        connection = DB_login.connect_db()
        connection.execute(
            "INSERT INTO users(full_name, email, password, role) "
            "VALUES (?, ?, ?, ?)",
            ("Backup User", "backup@example.test", "hash", "Admin"),
        )
        connection.commit()
        connection.close()

        ok, result = create_database_backup(self.database_path, backup_path)
        self.assertTrue(ok, result)
        ok, result = restore_database_backup(backup_path, restored_path)
        self.assertTrue(ok, result)

        with closing(sqlite3.connect(restored_path)) as restored:
            self.assertEqual(
                restored.execute(
                    "SELECT full_name FROM users WHERE email = ?",
                    ("backup@example.test",),
                ).fetchone()[0],
                "Backup User",
            )
            self.assertEqual(
                restored.execute("PRAGMA integrity_check").fetchone()[0], "ok"
            )


    def test_corrupt_backup_does_not_overwrite_existing_restore_target(self):
        backup_path = os.path.join(self.temp_dir.name, "corrupt.bak")
        target_path = os.path.join(self.temp_dir.name, "existing-target.db")
        with open(backup_path, "wb") as backup_file:
            backup_file.write(b"not a valid sqlite database")

        with closing(sqlite3.connect(target_path)) as target:
            target.execute("CREATE TABLE preserve_me(value TEXT)")
            target.execute("INSERT INTO preserve_me(value) VALUES ('keep-this')")
            target.commit()

        ok, message = restore_database_backup(backup_path, target_path)

        self.assertFalse(ok)
        self.assertIn("Database recovery failed", message)
        with closing(sqlite3.connect(target_path)) as target:
            self.assertEqual(
                target.execute("SELECT value FROM preserve_me").fetchone()[0],
                "keep-this",
            )
        self.assertFalse(os.path.exists(target_path + ".restore.tmp"))

    def test_backup_with_foreign_key_violations_does_not_replace_target(self):
        backup_path = os.path.join(self.temp_dir.name, "invalid-relations.bak")
        target_path = os.path.join(self.temp_dir.name, "existing-target.db")
        with closing(sqlite3.connect(backup_path)) as backup:
            backup.execute("PRAGMA foreign_keys = OFF")
            backup.execute("CREATE TABLE parent(id INTEGER PRIMARY KEY)")
            backup.execute("""
                CREATE TABLE child(
                    parent_id INTEGER REFERENCES parent(id)
                )
            """)
            backup.execute("INSERT INTO child(parent_id) VALUES (999)")
            backup.commit()

        with closing(sqlite3.connect(target_path)) as target:
            target.execute("CREATE TABLE preserve_me(value TEXT)")
            target.execute("INSERT INTO preserve_me(value) VALUES ('keep-this')")
            target.commit()

        ok, message = restore_database_backup(backup_path, target_path)

        self.assertFalse(ok)
        self.assertIn("foreign-key violations", message)
        with closing(sqlite3.connect(target_path)) as target:
            self.assertEqual(
                target.execute("SELECT value FROM preserve_me").fetchone()[0],
                "keep-this",
            )
        self.assertFalse(os.path.exists(target_path + ".restore.tmp"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
