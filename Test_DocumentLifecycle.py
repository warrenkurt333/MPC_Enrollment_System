"""Regression test for separate student account and academic lifecycle statuses."""
import os
import tempfile
import unittest

import DB_login
from BE_AccountLifecycle import (
    set_account_status,
    set_student_academic_status,
)
from BE_Login import login_user


class StudentAccountLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_database_path = DB_login.DATABASE_PATH
        DB_login.DATABASE_PATH = os.path.join(self.temp.name, "Enrollment.db")
        DB_login.create_tables()

        connection = DB_login.connect_db()
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES (?,?,?,?)",
            ("Test Admin", "admin@mpc.edu.ph", "test", "Admin")
        )
        self.admin_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO users(full_name,email,password,role) VALUES (?,?,?,?)",
            ("Test Student", "student@mpc.edu.ph", "test", "Student")
        )
        self.student_user_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO students(user_id,student_id,program,year_level) VALUES (?,?,?,?)",
            (self.student_user_id, "TEST-001", "BS CpE", "1st Year")
        )
        connection.commit()
        connection.close()

    def tearDown(self):
        DB_login.DATABASE_PATH = self.old_database_path
        self.temp.cleanup()

    def test_account_and_academic_status_are_separate(self):
        ok, message = set_student_academic_status(
            self.admin_id, self.student_user_id, "Graduated"
        )
        self.assertTrue(ok, message)
        ok, message = set_account_status(
            self.admin_id, self.student_user_id, "Inactive"
        )
        self.assertTrue(ok, message)

        connection = DB_login.connect_db()
        row = connection.execute("""
            SELECT u.account_status, st.academic_status
            FROM users u JOIN students st ON st.user_id=u.user_id
            WHERE u.user_id=?
        """, (self.student_user_id,)).fetchone()
        connection.close()
        self.assertEqual(row, ("Inactive", "Graduated"))

        ok, message = login_user("student@mpc.edu.ph", "any-password")
        self.assertFalse(ok)
        self.assertIn("inactive", str(message).lower())


if __name__ == "__main__":
    unittest.main()
