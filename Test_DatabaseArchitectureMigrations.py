"""Regression tests for centralized database architecture migrations."""
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import DB_login


class DatabaseArchitectureMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "Enrollment.db")
        self.patch = patch.object(DB_login, "DATABASE_PATH", self.db_path)
        self.patch.start()
        DB_login.create_tables()
        self.connection = DB_login.connect_db()
        self.cursor = self.connection.cursor()

        self.cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES(?,?,?,?)",
            ("Architecture Student", "architecture.student@example.test", "hash", "Student")
        )
        self.user_id = self.cursor.lastrowid
        self.cursor.execute(
            "INSERT INTO students(user_id,student_id,program,year_level) VALUES(?,?,?,?)",
            (self.user_id, "ARCH-001", "BSCpE", "1st Year")
        )
        self.student_id = self.cursor.lastrowid
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.patch.stop()
        self.temp_dir.cleanup()

    def test_connections_wait_for_short_sqlite_write_locks(self):
        self.assertEqual(
            self.connection.execute("PRAGMA busy_timeout").fetchone()[0],
            15000,
        )

    def test_audit_schema_is_not_rebuilt_on_every_commit(self):
        with patch.object(DB_login, "_install_audit_schema") as install:
            self.cursor.execute(
                "UPDATE users SET full_name=? WHERE user_id=?",
                ("Updated Architecture Student", self.user_id),
            )
            self.connection.commit()
            install.assert_not_called()

            self.cursor.execute(
                "CREATE TABLE concurrency_schema_probe (probe_id INTEGER PRIMARY KEY)"
            )
            self.connection.commit()
            install.assert_called_once_with(self.connection)

    def test_student_program_id_is_backfilled_and_synced(self):
        program_id = self.cursor.execute(
            "SELECT program_id FROM programs WHERE program_code='BSCpE'"
        ).fetchone()[0]
        stored_program_id = self.cursor.execute(
            "SELECT program_id FROM students WHERE student_record_id=?",
            (self.student_id,)
        ).fetchone()[0]
        self.assertEqual(stored_program_id, program_id)

        self.cursor.execute(
            "UPDATE students SET program='BSECE' WHERE student_record_id=?",
            (self.student_id,)
        )
        self.connection.commit()
        new_program_id = self.cursor.execute(
            "SELECT program_id FROM programs WHERE program_code='BSECE'"
        ).fetchone()[0]
        self.assertEqual(
            self.cursor.execute(
                "SELECT program_id FROM students WHERE student_record_id=?",
                (self.student_id,)
            ).fetchone()[0],
            new_program_id
        )

    def test_program_id_rejects_mismatch(self):
        bsece_id = self.cursor.execute(
            "SELECT program_id FROM programs WHERE program_code='BSECE'"
        ).fetchone()[0]
        with self.assertRaisesRegex(sqlite3.IntegrityError, "must match"):
            self.cursor.execute(
                "UPDATE students SET program_id=? WHERE student_record_id=?",
                (bsece_id, self.student_id)
            )
        self.connection.rollback()

    def test_prerequisite_and_corequisite_relationships_are_normalized(self):
        program_ids = {
            code: program_id for program_id, code in self.cursor.execute(
                "SELECT program_id, program_code FROM programs"
            )
        }
        curriculum_ids = {}
        for code, program_code in (
            ("ARCH101", "BSCpE"), ("ARCH102", "BSCpE"), ("ARCH201", "BSECE")
        ):
            self.cursor.execute(
                "INSERT INTO subjects(subject_code,subject_title,units) VALUES(?,?,?)",
                (code, code, 3)
            )
            subject_id = self.cursor.lastrowid
            self.cursor.execute(
                """INSERT INTO curriculum_subjects
                   (program_id,subject_id,year_level,semester)
                   VALUES(?,?,?,?)""",
                (program_ids[program_code], subject_id, "1st Year", "First Semester")
            )
            curriculum_ids[code] = self.cursor.lastrowid

        self.cursor.execute(
            """INSERT INTO curriculum_subject_relationships
               (curriculum_subject_id,related_curriculum_subject_id,relationship_type)
               VALUES(?,?,?)""",
            (curriculum_ids["ARCH102"], curriculum_ids["ARCH101"], "Prerequisite")
        )
        self.cursor.execute(
            """INSERT INTO curriculum_subject_relationships
               (curriculum_subject_id,related_curriculum_subject_id,relationship_type)
               VALUES(?,?,?)""",
            (curriculum_ids["ARCH102"], curriculum_ids["ARCH101"], "Corequisite")
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "same program"):
            self.cursor.execute(
                """INSERT INTO curriculum_subject_relationships
                   (curriculum_subject_id,related_curriculum_subject_id,relationship_type)
                   VALUES(?,?,?)""",
                (curriculum_ids["ARCH102"], curriculum_ids["ARCH201"], "Prerequisite")
            )


    def test_migration_batch_rolls_back_all_changes_when_a_migration_fails(self):
        import db_migrations

        self.connection.commit()

        def first_migration(connection):
            connection.execute(
                "CREATE TABLE migration_batch_probe (value TEXT NOT NULL)"
            )
            connection.execute(
                "INSERT INTO migration_batch_probe(value) VALUES ('created')"
            )

        def failing_migration(connection):
            connection.execute(
                "CREATE TABLE migration_batch_failure_probe (value TEXT NOT NULL)"
            )
            raise RuntimeError("simulated migration failure")

        with patch.object(
            db_migrations,
            "MIGRATIONS",
            (
                ("test_atomic_first", first_migration),
                ("test_atomic_failure", failing_migration),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "simulated migration failure"):
                db_migrations.apply_migrations(self.connection)

        for table_name in (
            "migration_batch_probe",
            "migration_batch_failure_probe",
        ):
            self.assertIsNone(self.cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table_name,),
            ).fetchone())

        applied_ids = {
            row[0] for row in self.cursor.execute(
                "SELECT migration_id FROM schema_migrations"
            )
        }
        self.assertNotIn("test_atomic_first", applied_ids)
        self.assertNotIn("test_atomic_failure", applied_ids)

        # The savepoint rollback must leave the caller's connection usable.
        self.cursor.execute("SELECT 1").fetchone()

    def test_central_migration_registry_records_applied_migrations(self):
        applied = {
            row[0] for row in self.cursor.execute(
                "SELECT migration_id FROM schema_migrations"
            )
        }
        self.assertIn("2026_11_central_security_setup", applied)
        self.assertIn("2026_12_relational_architecture", applied)
        self.assertIsNotNone(self.cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflow_status_catalog'"
        ).fetchone())


if __name__ == "__main__":
    unittest.main(verbosity=2)
