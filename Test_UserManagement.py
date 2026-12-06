"""Focused tests for Admin staff-account management workflows."""

import contextlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import BE_Login
import BE_UserManagement as user_management


class UserManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "user_management.db")
        self.connection = sqlite3.connect(self.database_path)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active',
                must_change_password INTEGER NOT NULL DEFAULT 0,
                security_question TEXT,
                security_answer_hash TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL UNIQUE,
                program_name TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                program_chair_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                program_id INTEGER NOT NULL UNIQUE
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                student_classification TEXT,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
        """)
        self.connection.executemany(
            "INSERT INTO programs VALUES (?, ?, ?)",
            [
                (1, "BSCpE", "Computer Engineering"),
                (2, "BSECE", "Electronics Engineering"),
            ],
        )
        self.connection.executemany("""
            INSERT INTO users(
                user_id, full_name, email, password, role, account_status,
                must_change_password, security_question, security_answer_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            (1, "System Admin", "admin@mpc.edu.ph", "admin-hash",
             "Admin", "Active", 0, "Question", "AnswerHash"),
            (2, "Inactive Admin", "inactive@mpc.edu.ph", "hash",
             "Admin", "Inactive", 0, None, None),
            (3, "Registrar One", "registrar1@mpc.edu.ph", "old-hash",
             "Registrar", "Active", 0, "Question", "AnswerHash"),
            (4, "Chair One", "chair1@mpc.edu.ph", "old-hash",
             "Program Chair", "Active", 0, "Question", "AnswerHash"),
            (5, "Student One", "student1@mpc.edu.ph", "old-hash",
             "Student", "Active", 0, "Question", "AnswerHash"),
            (6, "Other User", "other@mpc.edu.ph", "hash",
             "Program Chair", "Active", 0, None, None),
            (7, "Registrar Two", "registrar2@mpc.edu.ph", "hash",
             "Registrar", "Active", 0, None, None),
        ])
        self.connection.execute(
            "INSERT INTO program_chairs(user_id, program_id) VALUES (4, 1)"
        )
        user_management.ensure_registrar_assignment_table(self.connection.cursor())
        self.connection.executemany("""
            INSERT INTO registrar_assignments(user_id, program_id, slot)
            VALUES (?, 1, ?)
        """, [(3, "1st Year"), (7, "2nd Year")])
        self.connection.commit()

        self.connect_patcher = patch(
            "BE_UserManagement.connect_db",
            side_effect=lambda: sqlite3.connect(self.database_path),
        )
        self.connect_patcher.start()
        self.actor_patcher = patch("BE_UserManagement.set_audit_actor")
        self.actor_patcher.start()

    def tearDown(self):
        self.connect_patcher.stop()
        self.actor_patcher.stop()
        self.connection.close()
        self.temp_dir.cleanup()

    def rows(self, query, parameters=()):
        with contextlib.closing(sqlite3.connect(self.database_path)) as db:
            return db.execute(query, parameters).fetchall()

    def test_management_role_allows_active_admin_and_registrar(self):
        self.assertEqual(user_management.get_management_user_role(1), (True, "Admin"))
        self.assertEqual(user_management.get_management_user_role(3), (True, "Registrar"))

    def test_management_role_rejects_missing_inactive_and_non_management_users(self):
        self.assertEqual(user_management.get_management_user_role(999),
                         (False, "Account not found."))
        self.assertEqual(user_management.get_management_user_role(2),
                         (False, "This account is inactive or suspended."))
        allowed, message = user_management.get_management_user_role(5)
        self.assertFalse(allowed)
        self.assertIn("access denied", message.lower())

    def test_admin_can_list_programs_and_staff_accounts(self):
        ok, programs = user_management.get_staff_programs(1)
        self.assertTrue(ok)
        self.assertEqual([row[0] for row in programs], ["BSCpE", "BSECE"])

        ok, accounts = user_management.get_staff_accounts(1)
        self.assertTrue(ok)
        self.assertEqual({row[3] for row in accounts}, {"Registrar", "Program Chair"})

        ok, chairs = user_management.get_program_chair_accounts(1)
        self.assertTrue(ok)
        self.assertEqual(chairs[0][0], 4)

    def test_staff_listing_requires_active_admin(self):
        for function, args in (
            (user_management.get_staff_programs, (2,)),
            (user_management.get_staff_accounts, (2,)),
            (user_management.get_program_chair_accounts, (999,)),
        ):
            with self.subTest(function=function.__name__):
                ok, message = function(*args)
                self.assertFalse(ok)
                self.assertIn("Admin authorization", message)

    def test_list_staff_by_role_includes_assignment_details(self):
        ok, registrars = user_management.get_staff_accounts_by_role(1, "Registrar")
        self.assertTrue(ok)
        self.assertEqual(registrars[0][0], 3)
        self.assertEqual(registrars[0][3:], ("BSCpE", "1st Year"))

        ok, chairs = user_management.get_staff_accounts_by_role(1, "Program Chair")
        self.assertTrue(ok)
        self.assertEqual(chairs[0][0], 4)
        self.assertEqual(chairs[0][3:], ("BSCpE", ""))

    def test_list_staff_by_role_rejects_invalid_role_and_non_admin(self):
        self.assertEqual(
            user_management.get_staff_accounts_by_role(1, "Student"),
            (False, "Invalid staff role."),
        )
        ok, message = user_management.get_staff_accounts_by_role(3, "Registrar")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_create_registrar_normalizes_email_and_creates_assignment(self):
        ok, message = user_management.create_staff_account(
            1, "  New Registrar ", " NEW.REGISTRAR@MPC.EDU.PH ",
            "StrongPass2026", "Registrar", "BSCpE", "3rd Year",
        )
        self.assertTrue(ok, message)
        user = self.rows(
            "SELECT full_name, email, role, must_change_password FROM users WHERE email=?",
            ("new.registrar@mpc.edu.ph",),
        )[0]
        self.assertEqual(user, ("New Registrar", "new.registrar@mpc.edu.ph", "Registrar", 1))
        assignment = self.rows(
            "SELECT program_id, slot FROM registrar_assignments WHERE user_id=("
            "SELECT user_id FROM users WHERE email=?)",
            ("new.registrar@mpc.edu.ph",),
        )
        self.assertEqual(assignment, [(1, "3rd Year")])

    def test_create_program_chair_creates_program_assignment(self):
        ok, message = user_management.create_staff_account(
            1, "New Chair", "new.chair@mpc.edu.ph",
            "StrongPass2026", "Program Chair", "BSECE",
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("""
                SELECT p.program_code FROM program_chairs pc
                JOIN programs p ON p.program_id=pc.program_id
                JOIN users u ON u.user_id=pc.user_id
                WHERE u.email='new.chair@mpc.edu.ph'
            """),
            [("BSECE",)],
        )

    def test_create_staff_rejects_missing_fields_invalid_email_weak_password_and_role(self):
        cases = [
            ((1, "", "valid@mpc.edu.ph", "StrongPass2026", "Registrar", "BSCpE", "3rd Year"),
             "complete all required"),
            ((1, "Name", "person@gmail.com", "StrongPass2026", "Registrar", "BSCpE", "3rd Year"),
             "@mpc.edu.ph"),
            ((1, "Name", "person@mpc.edu.ph", "weak", "Registrar", "BSCpE", "3rd Year"),
             "8 characters"),
            ((1, "Name", "person@mpc.edu.ph", "StrongPass2026", "Student", "BSCpE", "3rd Year"),
             "Only Registrar"),
            ((1, "Name", "person@mpc.edu.ph", "StrongPass2026", "Registrar", "BSCpE", "Invalid"),
             "valid Registrar slot"),
            ((1, "Name", "person@mpc.edu.ph", "StrongPass2026", "Registrar", "BSCpE", "Transferee"),
             "valid Registrar slot"),
            ((1, "Name", "person@mpc.edu.ph", "StrongPass2026", "Program Chair", None, None),
             "Select a program"),
        ]
        for function_args, expected_message in cases:
            with self.subTest(args=function_args):
                ok, message = user_management.create_staff_account(*function_args)
                self.assertFalse(ok)
                self.assertIn(expected_message, message)

    def test_create_staff_rejects_unknown_program_and_non_admin(self):
        ok, message = user_management.create_staff_account(
            1, "Name", "unknown@mpc.edu.ph", "StrongPass2026",
            "Registrar", "UNKNOWN", "3rd Year",
        )
        self.assertFalse(ok)
        self.assertIn("program does not exist", message)

        ok, message = user_management.create_staff_account(
            3, "Name", "notadmin@mpc.edu.ph", "StrongPass2026",
            "Registrar", "BSCpE", "3rd Year",
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_create_staff_rejects_duplicate_email_and_occupied_assignment(self):
        ok, message = user_management.create_staff_account(
            1, "Duplicate", "registrar1@mpc.edu.ph", "StrongPass2026",
            "Registrar", "BSCpE", "2nd Year",
        )
        self.assertFalse(ok)
        self.assertIn("Email already exists", message)

        ok, message = user_management.create_staff_account(
            1, "Occupied Slot", "another@mpc.edu.ph", "StrongPass2026",
            "Registrar", "BSCpE", "1st Year",
        )
        self.assertFalse(ok)
        self.assertIn("slot is already assigned", message)
        self.assertEqual(
            self.rows("SELECT user_id FROM users WHERE email='another@mpc.edu.ph'"),
            [],
        )

    def test_update_registrar_profile_and_assignment(self):
        ok, message = user_management.update_staff_account(
            1, 3, "Registrar", "  Updated Registrar ", "UPDATED@mpc.edu.ph",
            "BSECE", "2nd Year",
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("SELECT full_name,email FROM users WHERE user_id=3"),
            [("Updated Registrar", "updated@mpc.edu.ph")],
        )
        self.assertEqual(
            self.rows("SELECT program_id,slot FROM registrar_assignments WHERE user_id=3"),
            [(2, "2nd Year")],
        )

    def test_update_program_chair_assignment(self):
        ok, message = user_management.update_staff_account(
            1, 4, "Program Chair", "Updated Chair", "chair.updated@mpc.edu.ph",
            "BSECE",
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("SELECT program_id FROM program_chairs WHERE user_id=4"),
            [(2,)],
        )

    def test_update_rejects_invalid_inputs_unknown_user_and_non_admin(self):
        cases = [
            (1, 4, "Student", "Name", "x@mpc.edu.ph", "BSCpE", None, "Invalid staff role"),
            (1, 4, "Program Chair", "", "x@mpc.edu.ph", "BSCpE", None, "required"),
            (1, 4, "Program Chair", "Name", "x@gmail.com", "BSCpE", None, "@mpc.edu.ph"),
            (1, 4, "Program Chair", "Name", "x@mpc.edu.ph", None, None, "Select an assigned program"),
            (1, 3, "Registrar", "Name", "x@mpc.edu.ph", "BSCpE", "Bad Slot", "valid Registrar slot"),
            (1, 3, "Registrar", "Name", "x@mpc.edu.ph", "BSCpE", "Transferee", "valid Registrar slot"),
        ]
        for admin, staff, role, name, email, program, slot, expected in cases:
            with self.subTest(expected=expected):
                ok, message = user_management.update_staff_account(
                    admin, staff, role, name, email, program, slot
                )
                self.assertFalse(ok)
                self.assertIn(expected, message)

        ok, message = user_management.update_staff_account(
            1, 999, "Registrar", "Name", "x@mpc.edu.ph", "BSCpE", "2nd Year"
        )
        self.assertFalse(ok)
        self.assertIn("not found", message)

        ok, message = user_management.update_staff_account(
            3, 4, "Program Chair", "Name", "chair@mpc.edu.ph", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_update_rejects_unknown_program_duplicate_email_and_occupied_assignment(self):
        ok, message = user_management.update_staff_account(
            1, 3, "Registrar", "Name", "valid@mpc.edu.ph", "UNKNOWN", "2nd Year"
        )
        self.assertFalse(ok)
        self.assertIn("program does not exist", message)

        ok, message = user_management.update_staff_account(
            1, 3, "Registrar", "Name", "student1@mpc.edu.ph", "BSCpE", "1st Year"
        )
        self.assertFalse(ok)
        self.assertIn("Email already exists", message)

        ok, message = user_management.update_staff_account(
            1, 3, "Registrar", "Name", "valid@mpc.edu.ph", "BSCpE", "2nd Year"
        )
        self.assertFalse(ok)
        self.assertIn("slot is occupied", message)

    def test_staff_reassignment_is_blocked_by_unfinished_request(self):
        self.connection.execute(
            "INSERT INTO students VALUES (10, 'BSCpE', '1st Year')"
        )
        self.connection.execute("""
            INSERT INTO enrollment_requests(
                request_id,student_record_id,academic_period_id,student_type,
                student_classification,status
            ) VALUES (100,10,1,'Regular','1st Year','Pending Verification')
        """)
        self.connection.commit()

        ok, message = user_management.update_staff_account(
            1, 3, "Registrar", "Changed", "registrar.changed@mpc.edu.ph",
            "BSECE", "2nd Year",
        )
        self.assertFalse(ok)
        self.assertIn("Reassignment is blocked", message)
        self.assertEqual(
            self.rows("SELECT program_id,slot FROM registrar_assignments WHERE user_id=3"),
            [(1, "1st Year")],
        )

    def test_deactivate_registrar_preserves_user_and_releases_assignment(self):
        ok, message = user_management.delete_staff_account(1, 3, "Registrar")
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("SELECT role FROM users WHERE user_id=3"),
            [("Former Registrar",)],
        )
        self.assertEqual(
            self.rows("SELECT user_id FROM registrar_assignments WHERE user_id=3"),
            [],
        )

    def test_deactivate_program_chair_preserves_user_and_releases_assignment(self):
        ok, message = user_management.delete_staff_account(1, 4, "Program Chair")
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("SELECT role FROM users WHERE user_id=4"),
            [("Former Program Chair",)],
        )
        self.assertEqual(
            self.rows("SELECT user_id FROM program_chairs WHERE user_id=4"),
            [],
        )

    def test_deactivation_rejects_invalid_role_missing_user_and_non_admin(self):
        self.assertEqual(
            user_management.delete_staff_account(1, 3, "Student"),
            (False, "Invalid staff role."),
        )
        ok, message = user_management.delete_staff_account(1, 999, "Registrar")
        self.assertFalse(ok)
        self.assertIn("not found", message)

        ok, message = user_management.delete_staff_account(3, 4, "Program Chair")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_deactivation_is_blocked_by_unfinished_enrollment_request(self):
        self.connection.execute(
            "INSERT INTO students VALUES (10, 'BSCpE', '1st Year')"
        )
        self.connection.execute("""
            INSERT INTO enrollment_requests(
                request_id,student_record_id,academic_period_id,student_type,
                student_classification,status
            ) VALUES (100,10,1,'Regular','1st Year','Pending Verification')
        """)
        self.connection.commit()

        ok, message = user_management.delete_staff_account(1, 3, "Registrar")
        self.assertFalse(ok)
        self.assertIn("Deactivation is blocked", message)
        self.assertEqual(self.rows("SELECT role FROM users WHERE user_id=3"),
                         [("Registrar",)])

    def test_admin_can_reset_student_password_and_force_account_setup(self):
        ok, message = user_management.reset_user_password(
            1, 5, "ResetPass2026"
        )
        self.assertTrue(ok, message)
        stored = self.rows("""
            SELECT password,must_change_password,security_question,
                   security_answer_hash
            FROM users WHERE user_id=5
        """)[0]
        self.assertTrue(BE_Login.verify_password("ResetPass2026", stored[0]))
        self.assertEqual(stored[1:], (1, None, None))
        self.assertEqual(
            self.rows("SELECT status FROM password_reset_requests WHERE user_id=5"),
            [],
        )
        self.assertEqual(
            len(self.rows("SELECT user_id FROM password_reset_cooldowns WHERE user_id=5")),
            1,
        )

    def test_reset_user_password_rejects_weak_password_invalid_target_and_non_admin(self):
        for target, password, expected in (
            (5, "weak", "8 characters"),
            ("invalid", "ResetPass2026", "Invalid account selected"),
            (1, "ResetPass2026", "not found or cannot be reset"),
        ):
            ok, message = user_management.reset_user_password(1, target, password)
            self.assertFalse(ok)
            self.assertIn(expected, message)

        ok, message = user_management.reset_user_password(
            3, 5, "ResetPass2026"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_reset_program_chair_password(self):
        ok, message = user_management.reset_program_chair_password(
            1, 4, "ChairReset2026"
        )
        self.assertTrue(ok, message)
        row = self.rows("""
            SELECT password,must_change_password,security_question,
                   security_answer_hash
            FROM users WHERE user_id=4
        """)[0]
        self.assertTrue(BE_Login.verify_password("ChairReset2026", row[0]))
        self.assertEqual(row[1:], (1, None, None))
        self.assertEqual(
            len(self.rows("SELECT user_id FROM password_reset_cooldowns WHERE user_id=4")),
            1,
        )

    def test_program_chair_password_reset_rejects_weak_password_missing_chair_and_non_admin(self):
        ok, message = user_management.reset_program_chair_password(
            1, 4, "weak"
        )
        self.assertFalse(ok)
        self.assertIn("8 characters", message)

        ok, message = user_management.reset_program_chair_password(
            1, 5, "ChairReset2026"
        )
        self.assertFalse(ok)
        self.assertIn("not found", message)

        ok, message = user_management.reset_program_chair_password(
            3, 4, "ChairReset2026"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)


    def test_program_chair_password_reset_handles_database_exception(self):
        self.connection.execute("""
            CREATE TRIGGER fail_chair_password_reset
            BEFORE UPDATE OF password ON users
            WHEN OLD.user_id = 4
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()

        ok, message = user_management.reset_program_chair_password(
            1, 4, "ChairReset2026"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to reset password", message)

    def test_general_password_reset_handles_ignored_update(self):
        self.connection.execute("""
            CREATE TRIGGER ignore_student_password_reset
            BEFORE UPDATE OF password ON users
            WHEN OLD.user_id = 5
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)
        self.connection.commit()

        ok, message = user_management.reset_user_password(
            1, 5, "ResetPass2026"
        )
        self.assertFalse(ok)
        self.assertEqual(message, "Password reset could not be completed.")

    def test_staff_creation_handles_program_chair_assignment_conflict_and_sql_error(self):
        ok, message = user_management.create_staff_account(
            1, "Duplicate Chair", "another.chair@mpc.edu.ph",
            "StrongPass2026", "Program Chair", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("program already has an assigned Program Chair", message)

        self.connection.execute("""
            CREATE TRIGGER fail_staff_account_insert
            BEFORE INSERT ON users
            WHEN NEW.email = 'sql.error@mpc.edu.ph'
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        ok, message = user_management.create_staff_account(
            1, "SQL Error", "sql.error@mpc.edu.ph",
            "StrongPass2026", "Registrar", "BSCpE", "3rd Year"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to create account", message)

    def test_staff_listing_by_role_handles_database_error(self):
        self.connection.execute("DROP TABLE programs")
        self.connection.commit()

        ok, message = user_management.get_staff_accounts_by_role(1, "Registrar")

        self.assertFalse(ok)
        self.assertIn("Unable to load accounts", message)

    def test_update_staff_account_creates_missing_chair_and_registrar_assignments(self):
        ok, message = user_management.update_staff_account(
            1, 6, "Program Chair", "Unassigned Chair",
            "unassigned.chair@mpc.edu.ph", "BSECE"
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("SELECT program_id FROM program_chairs WHERE user_id=6"),
            [(2,)],
        )

        self.connection.execute("""
            INSERT INTO users(
                user_id, full_name, email, password, role, account_status
            ) VALUES (8, 'Unassigned Registrar', 'unassigned.registrar@mpc.edu.ph',
                      'hash', 'Registrar', 'Active')
        """)
        self.connection.commit()
        ok, message = user_management.update_staff_account(
            1, 8, "Registrar", "Assigned Registrar",
            "assigned.registrar@mpc.edu.ph", "BSECE", "3rd Year"
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.rows("SELECT program_id,slot FROM registrar_assignments WHERE user_id=8"),
            [(2, "3rd Year")],
        )

    def test_staff_update_handles_database_exception_and_integrity_error(self):
        with patch.object(
            user_management, "get_assignment_reassignment_blockers",
            side_effect=RuntimeError("simulated assignment check failure"),
        ):
            ok, message = user_management.update_staff_account(
                1, 3, "Registrar", "Changed", "changed@mpc.edu.ph",
                "BSECE", "3rd Year"
            )
        self.assertFalse(ok)
        self.assertIn("Unable to update account", message)

        ok, message = user_management.update_staff_account(
            1, 6, "Program Chair", "Duplicate Assignment",
            "duplicate.assignment@mpc.edu.ph", "BSCpE"
        )
        self.assertFalse(ok)
        self.assertIn("already assigned", message)

    def test_staff_deactivation_handles_ignored_update_and_database_exception(self):
        self.connection.execute("""
            CREATE TRIGGER ignore_staff_deactivation
            BEFORE UPDATE OF role ON users
            WHEN OLD.user_id = 3 AND NEW.role = 'Former Registrar'
            BEGIN
                SELECT RAISE(IGNORE);
            END
        """)
        self.connection.commit()
        ok, message = user_management.delete_staff_account(1, 3, "Registrar")
        self.assertFalse(ok)
        self.assertIn("could not be deactivated", message)

        with patch.object(
            user_management, "get_assignment_reassignment_blockers",
            side_effect=RuntimeError("simulated deactivation check failure"),
        ):
            ok, message = user_management.delete_staff_account(1, 7, "Registrar")
        self.assertFalse(ok)
        self.assertIn("Unable to deactivate account", message)


    def test_general_password_reset_reports_cooldown_storage_exception(self):
        self.connection.execute("""
            CREATE TABLE password_reset_cooldowns (
                user_id INTEGER PRIMARY KEY,
                last_reset_at TEXT NOT NULL
            )
        """)
        self.connection.execute("""
            CREATE TRIGGER fail_reset_cooldown_insert
            BEFORE INSERT ON password_reset_cooldowns
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()

        ok, message = user_management.reset_user_password(
            1, 5, "ResetPass2026"
        )

        self.assertFalse(ok)
        self.assertIn("Unable to reset password", message)

if __name__ == "__main__":
    unittest.main(verbosity=2)
