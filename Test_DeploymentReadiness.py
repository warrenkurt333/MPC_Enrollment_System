"""Deployment-readiness regression tests for database upgrades and contention.

Run with: python -m unittest Test_DeploymentReadiness -v
"""

import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import DB_login


class DeploymentReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "Enrollment.db")
        self.path_patch = patch.object(DB_login, "DATABASE_PATH", self.database_path)
        self.path_patch.start()
        DB_login.create_tables()

    def tearDown(self):
        self.path_patch.stop()
        self.temp_dir.cleanup()

    def _create_student(self, email="deployment.student@example.test"):
        connection = DB_login.connect_db()
        try:
            connection.execute(
                """INSERT INTO users(full_name, email, password, role)
                   VALUES (?, ?, ?, ?)""",
                ("Deployment Student", email, "test-hash", "Student"),
            )
            user_id = connection.execute(
                "SELECT user_id FROM users WHERE email = ?", (email,)
            ).fetchone()[0]
            connection.execute(
                """INSERT INTO students(user_id, student_id, program, year_level)
                   VALUES (?, ?, ?, ?)""",
                (user_id, "DEPLOY-001", "BSCpE", "1st Year"),
            )
            student_id = connection.execute(
                "SELECT student_record_id FROM students WHERE user_id = ?",
                (user_id,),
            ).fetchone()[0]
            connection.commit()
            return student_id
        finally:
            connection.close()

    def test_database_upgrade_is_repeatable_and_preserves_existing_records(self):
        student_record_id = self._create_student()

        # Re-running the application's schema setup simulates an upgrade/restart.
        DB_login.create_tables()
        DB_login.create_tables()

        connection = DB_login.connect_db()
        try:
            student = connection.execute(
                """SELECT st.student_id, u.email
                   FROM students st JOIN users u ON u.user_id = st.user_id
                   WHERE st.student_record_id = ?""",
                (student_record_id,),
            ).fetchone()
            migration_ids = {
                row[0] for row in connection.execute(
                    "SELECT migration_id FROM schema_migrations"
                )
            }
            self.assertEqual(
                student, ("DEPLOY-001", "deployment.student@example.test")
            )
            self.assertIn("2026_11_student_first_login_security_setup", migration_ids)
            self.assertIn("2026_11_staff_first_login_security_setup", migration_ids)
        finally:
            connection.close()

    def test_incomplete_student_submission_is_rejected_by_database(self):
        connection = DB_login.connect_db()
        try:
            connection.execute(
                """INSERT INTO users(full_name, email, password, role)
                   VALUES ('Incomplete Student', 'incomplete@example.test',
                           'test-hash', 'Student')"""
            )
            user_id = connection.execute(
                "SELECT user_id FROM users WHERE email = 'incomplete@example.test'"
            ).fetchone()[0]
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO students(user_id, student_id, program) VALUES (?, ?, ?)",
                    (user_id, "INCOMPLETE-1", "BSCpE"),
                )
        finally:
            connection.close()

    def test_two_connections_cannot_create_duplicate_enrollment_for_same_period(self):
        student_record_id = self._create_student()
        first = DB_login.connect_db()
        second = DB_login.connect_db()
        try:
            period_id = first.execute(
                """SELECT academic_period_id FROM academic_periods
                   WHERE school_year = '2026-2027'
                     AND semester = 'First Semester'"""
            ).fetchone()[0]

            first.execute(
                """INSERT INTO enrollments(student_record_id, academic_period_id)
                   VALUES (?, ?)""",
                (student_record_id, period_id),
            )
            first.commit()

            # A second session racing to submit the same student/period must lose
            # against the database UNIQUE constraint, not create a duplicate.
            with self.assertRaises(sqlite3.IntegrityError):
                second.execute(
                    """INSERT INTO enrollments(student_record_id, academic_period_id)
                       VALUES (?, ?)""",
                    (student_record_id, period_id),
                )
            second.rollback()

            count = first.execute(
                """SELECT COUNT(*) FROM enrollments
                   WHERE student_record_id = ? AND academic_period_id = ?""",
                (student_record_id, period_id),
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            first.close()
            second.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
