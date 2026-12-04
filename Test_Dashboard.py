import sqlite3
import unittest
from unittest.mock import patch

from BE_Dashboard import get_dashboard_counts, get_recent_students


class DashboardPublicFunctionTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:dashboard_tests_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri)
        self.connection.executescript("""
            PRAGMA foreign_keys = ON;

            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active',
                full_name TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT NOT NULL,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                student_type TEXT NOT NULL
            );
            CREATE TABLE registrar_assignments (
                assignment_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE,
                program_id INTEGER NOT NULL,
                slot TEXT NOT NULL
            );
        """)

        self.connection.executemany(
            "INSERT INTO users(user_id, role, account_status, full_name) VALUES (?, ?, ?, ?)",
            [
                (1, "Admin", "Active", "Admin User"),
                (2, "Registrar", "Active", "CpE First Year Registrar"),
                (3, "Registrar", "Active", "Irregular Registrar"),
                (4, "Registrar", "Active", "Transferee Registrar"),
                (5, "Student", "Active", "Student One"),
                (6, "Student", "Active", "Student Two"),
                (7, "Student", "Active", "Student Three"),
                (8, "Student", "Active", "Student Four"),
                (9, "Student", "Active", "Student Five"),
                (10, "Student", "Active", "Student Six"),
                (11, "Program Chair", "Active", "Program Chair"),
                (12, "Registrar", "Inactive", "Inactive Registrar"),
            ],
        )
        self.connection.executemany(
            "INSERT INTO programs(program_id, program_code) VALUES (?, ?)",
            [(1, "BSCpE"), (2, "BSECE")],
        )

        students = [
            (101, 5, "S-101", "BS CpE", "First Year"),
            (102, 6, "S-102", "BSCpE", "1st Year"),
            (103, 7, "S-103", "BSCpE", "2nd Year"),
            (104, 8, "S-104", "BSCpE", "First Year"),
            (105, 9, "S-105", "BSECE", "1st Year"),
            (106, 10, "S-106", "BSCpE", "1st Year"),
        ]
        self.connection.executemany("""
            INSERT INTO students(
                student_record_id, user_id, student_id, program, year_level
            ) VALUES (?, ?, ?, ?, ?)
        """, students)

        # Student 101's newest request is Regular; the older Irregular request
        # must not affect the Registrar dashboard routing.
        self.connection.executemany("""
            INSERT INTO enrollment_requests(request_id, student_record_id, student_type)
            VALUES (?, ?, ?)
        """, [
            (1, 101, "Irregular"),
            (2, 101, "Regular"),
            (3, 102, "Regular"),
            (4, 103, "Regular"),
            (5, 104, "Irregular"),
            (6, 105, "Regular"),
            (7, 106, "Transferee"),
        ])
        self.connection.executemany("""
            INSERT INTO registrar_assignments(user_id, program_id, slot)
            VALUES (?, ?, ?)
        """, [
            (2, 1, "1st Year"),
            (3, 1, "Irregular"),
            (4, 1, "Transferee"),
        ])
        self.connection.commit()

        def open_test_connection():
            return sqlite3.connect(self.db_uri)

        self.db_patcher = patch(
            "BE_Dashboard.connect_db",
            side_effect=open_test_connection,
        )
        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_admin_counts_include_all_student_records_and_normalized_programs(self):
        total_students, total_programs, year_counts = get_dashboard_counts(1)

        self.assertEqual(total_students, 6)
        self.assertEqual(total_programs, 2)
        self.assertEqual(year_counts, {
            "1st year": 5,
            "2nd year": 1,
        })

    def test_admin_recent_students_returns_five_latest_student_accounts(self):
        rows = get_recent_students(1)

        self.assertEqual(len(rows), 5)
        self.assertEqual([row[0] for row in rows], [
            "S-106", "S-105", "S-104", "S-103", "S-102"
        ])
        self.assertNotIn("Program Chair", [row[1] for row in rows])

    def test_regular_registrar_counts_only_assigned_program_and_year_slot(self):
        total_students, total_programs, year_counts = get_dashboard_counts(2)

        self.assertEqual(total_students, 2)
        self.assertEqual(total_programs, 1)
        self.assertEqual(year_counts, {"1st year": 2})

    def test_regular_registrar_recent_students_use_latest_request(self):
        rows = get_recent_students(2)

        self.assertEqual([row[0] for row in rows], ["S-102", "S-101"])

    def test_irregular_registrar_sees_only_latest_irregular_requests(self):
        total_students, total_programs, year_counts = get_dashboard_counts(3)
        rows = get_recent_students(3)

        self.assertEqual((total_students, total_programs), (1, 1))
        self.assertEqual(year_counts, {"1st year": 1})
        self.assertEqual([row[0] for row in rows], ["S-104"])

    def test_transferee_registrar_sees_only_latest_transferee_requests(self):
        total_students, total_programs, year_counts = get_dashboard_counts(4)
        rows = get_recent_students(4)

        self.assertEqual((total_students, total_programs), (1, 1))
        self.assertEqual(year_counts, {"1st year": 1})
        self.assertEqual([row[0] for row in rows], ["S-106"])

    def test_unauthorized_and_inactive_users_receive_empty_dashboard_results(self):
        for user_id in (None, 5, 11, 12, 999):
            with self.subTest(user_id=user_id):
                self.assertEqual(get_dashboard_counts(user_id), (0, 0, {}))
                self.assertEqual(get_recent_students(user_id), [])

    def test_registrar_without_assignment_receives_empty_dashboard_results(self):
        self.connection.execute(
            "INSERT INTO users(user_id, role, account_status, full_name) "
            "VALUES (13, 'Registrar', 'Active', 'Unassigned Registrar')"
        )
        self.connection.commit()

        self.assertEqual(get_dashboard_counts(13), (0, 0, {}))
        self.assertEqual(get_recent_students(13), [])

    def test_registrar_scope_is_not_granted_when_enrollment_requests_table_is_missing(self):
        self.connection.execute("DROP TABLE enrollment_requests")
        self.connection.commit()

        self.assertEqual(get_dashboard_counts(2), (0, 0, {}))
        self.assertEqual(get_recent_students(2), [])

    def test_database_query_errors_return_documented_fallback_values(self):
        # A valid connection with an incomplete schema causes the query inside
        # each public function to fail, exercising their exception handlers.
        broken_uri = f"file:dashboard_broken_{id(self)}?mode=memory&cache=shared"
        broken_connection = sqlite3.connect(broken_uri)
        broken_connection.execute(
            "CREATE TABLE users(user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT)"
        )
        broken_connection.execute(
            "INSERT INTO users VALUES (1, 'Admin', 'Active')"
        )
        broken_connection.commit()

        def open_broken_connection():
            return sqlite3.connect(broken_uri)

        with patch("BE_Dashboard.connect_db", side_effect=open_broken_connection):
            self.assertEqual(get_dashboard_counts(1), (0, 0, {}))
            self.assertEqual(get_recent_students(1), [])

        broken_connection.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
