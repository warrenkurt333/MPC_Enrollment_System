import sqlite3
import unittest
from unittest.mock import patch

import BE_ProgramChair as chair


class ProgramChairAccountAndCurriculumTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:pc_account_curriculum_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active'
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT UNIQUE NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER UNIQUE,
                program_id INTEGER UNIQUE
            );
            INSERT INTO users(user_id, full_name, email, password, role)
            VALUES (1, 'Admin', 'admin@mpc.edu.ph', 'hash', 'Admin'),
                   (2, 'Registrar', 'registrar@mpc.edu.ph', 'hash', 'Registrar');
            INSERT INTO programs VALUES (10, 'BSCpE');
        """)
        self.connection.commit()
        self.db_patcher = patch.object(
            chair, "connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)
        self.hash_patcher = patch.object(chair, "hash_password", return_value="hashed-password")
        self.hash_patcher.start()
        self.addCleanup(self.hash_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_add_program_chair_validates_required_fields_before_database_access(self):
        with patch.object(chair, "connect_db") as connect:
            ok, message = chair.add_program_chair(1, "", "chair@mpc.edu.ph", "pw", "BSCpE")
        self.assertFalse(ok)
        self.assertIn("fill in all fields", message)
        connect.assert_not_called()

    def test_add_program_chair_requires_active_admin_and_existing_program(self):
        ok, message = chair.add_program_chair(
            2, "Chair", "chair@mpc.edu.ph", "password", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = chair.add_program_chair(
            1, "Chair", "chair@mpc.edu.ph", "password", "UNKNOWN"
        )
        self.assertFalse(ok)
        self.assertIn("Program not found", message)

        self.connection.execute(
            "UPDATE users SET account_status='Inactive' WHERE user_id=1"
        )
        self.connection.commit()
        ok, message = chair.add_program_chair(
            1, "Chair", "chair@mpc.edu.ph", "password", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_add_program_chair_creates_account_and_program_assignment(self):
        ok, message = chair.add_program_chair(
            1, "  Chair Person  ", " CHAIR@MPC.EDU.PH ",
            "secure-password", "bscpe"
        )
        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT u.full_name, u.email, u.password, u.role, pc.program_id
            FROM users u JOIN program_chairs pc ON pc.user_id=u.user_id
        """).fetchone()
        self.assertEqual(
            row,
            ("Chair Person", "chair@mpc.edu.ph", "hashed-password", "Program Chair", 10),
        )

    def test_add_program_chair_duplicate_email_or_assignment_is_rejected(self):
        self.connection.execute(
            "INSERT INTO program_chairs(user_id, program_id) VALUES (2, 10)"
        )
        self.connection.commit()
        ok, message = chair.add_program_chair(
            1, "Chair", "chair@mpc.edu.ph", "password", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("already exists", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM users WHERE role='Program Chair'"
            ).fetchone()[0],
            0,
        )

    def test_add_program_chair_reports_general_database_error(self):
        self.connection.execute("DROP TABLE program_chairs")
        self.connection.commit()
        ok, message = chair.add_program_chair(
            1, "Chair", "chair@mpc.edu.ph", "password", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_get_program_chair_curriculum_handles_missing_assignment_and_empty_curriculum(self):
        ok, message = chair.get_program_chair_curriculum(2)
        self.assertFalse(ok)
        self.assertIn("No program assigned", message)

        self.connection.execute("""
            INSERT INTO users(full_name,email,password,role)
            VALUES ('Chair', 'chair@mpc.edu.ph', 'hash', 'Program Chair')
        """)
        chair_id = self.connection.execute(
            "SELECT user_id FROM users WHERE email='chair@mpc.edu.ph'"
        ).fetchone()[0]
        self.connection.execute(
            "INSERT INTO program_chairs(user_id, program_id) VALUES (?, 10)",
            (chair_id,),
        )
        self.connection.commit()
        with patch.object(chair, "get_full_curriculum", return_value=[]):
            ok, message = chair.get_program_chair_curriculum(chair_id)
        self.assertFalse(ok)
        self.assertIn("No curriculum subjects", message)

    def test_get_program_chair_curriculum_returns_assigned_program_curriculum(self):
        self.connection.execute("""
            INSERT INTO users(full_name,email,password,role)
            VALUES ('Chair', 'chair@mpc.edu.ph', 'hash', 'Program Chair')
        """)
        chair_id = self.connection.execute(
            "SELECT user_id FROM users WHERE email='chair@mpc.edu.ph'"
        ).fetchone()[0]
        self.connection.execute(
            "INSERT INTO program_chairs(user_id, program_id) VALUES (?, 10)",
            (chair_id,),
        )
        self.connection.commit()
        curriculum = [(1, "CPE101", "Intro", 3, "1st Year", "First Semester", "", "", 1)]
        with patch.object(chair, "get_full_curriculum", return_value=curriculum) as lookup:
            ok, result = chair.get_program_chair_curriculum(chair_id)
        self.assertTrue(ok)
        self.assertEqual(result, curriculum)
        lookup.assert_called_once_with("BSCpE")

    def test_get_program_chair_curriculum_handles_database_error(self):
        self.connection.execute("DROP TABLE program_chairs")
        self.connection.commit()
        ok, message = chair.get_program_chair_curriculum(1)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_program_chair_module_entry_point_creates_account(self):
        import contextlib
        import io
        import runpy
        import DB_login

        def open_test_db():
            return sqlite3.connect(self.db_uri, uri=True)

        with patch.object(DB_login, "connect_db", side_effect=open_test_db), \
             patch("builtins.input", side_effect=[
                 "1", "CLI Chair", "cli.chair@mpc.edu.ph", "BSCpE"
             ]), \
             patch("getpass.getpass", return_value="ValidPass2026"), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            runpy.run_module("BE_ProgramChair", run_name="__main__")

        self.assertIn("SUCCESS:", output.getvalue())
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM users WHERE email='cli.chair@mpc.edu.ph'"
            ).fetchone()[0],
            1,
        )


    def test_program_chair_module_entry_point_reports_admin_authorization_failure(self):
        import contextlib
        import io
        import runpy
        import DB_login

        def open_test_db():
            return sqlite3.connect(self.db_uri, uri=True)

        with patch.object(DB_login, "connect_db", side_effect=open_test_db), \
             patch("builtins.input", side_effect=[
                 "2", "Unauthorized Chair", "unauthorized@mpc.edu.ph", "BSCpE"
             ]), \
             patch("getpass.getpass", return_value="ValidPass2026"), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            runpy.run_module("BE_ProgramChair", run_name="__main__")

        self.assertIn("ERROR:", output.getvalue())
        self.assertIn("Admin authorization", output.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
