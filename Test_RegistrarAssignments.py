import sqlite3
import unittest
from unittest.mock import patch

from BE_EnrollmentRequests import get_registrar_enrollment_requests
from BE_Grades import _validate_registrar

from BE_RegistrarAssignments import (
    ensure_registrar_assignment_table,
    get_assignment_reassignment_blockers,
    normalize_program_code,
    normalize_student_slot,
    normalize_year_level,
    registrar_can_access_student,
    get_registrar_assignment,
    get_student_routing_details,
    normalize_program_code,
)


class RegistrarAssignmentTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.cursor = self.connection.cursor()
        self.cursor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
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

        self.cursor.executemany(
            "INSERT INTO users(user_id, role) VALUES (?, ?)",
            [
                (1, "Admin"),
                (2, "Registrar"),
                (3, "Registrar"),
                (4, "Registrar"),
                (5, "Program Chair"),
            ],
        )
        self.cursor.executemany(
            "INSERT INTO programs(program_id, program_code) VALUES (?, ?)",
            [(1, "BSCpE"), (2, "BSECE")],
        )
        self.cursor.executemany("""
            INSERT INTO students(
                student_record_id, user_id, student_id, program, year_level
            ) VALUES (?, ?, ?, ?, ?)
        """, [
            (10, 10, "S-10", "BS CpE", "2nd year"),
            (11, 11, "S-11", "BSCpE", "4th Year"),
            (12, 12, "S-12", "BSECE", "2nd Year"),
        ])
        self.cursor.executemany("""
            INSERT INTO enrollment_requests(
                request_id, student_record_id, academic_period_id,
                student_type, student_classification, status
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, [
            # Legacy request was incorrectly saved as 1st Year, although
            # the student's authoritative profile year is 2nd Year.
            (100, 10, 1, "Regular", "1st Year", "Pending Verification"),
            (101, 11, 1, "Irregular", "Irregular", "Grades Released"),
            (102, 12, 1, "Regular", "2nd Year", "For Correction"),
        ])

        ensure_registrar_assignment_table(self.cursor)
        self.cursor.executemany("""
            INSERT INTO registrar_assignments(user_id, program_id, slot)
            VALUES (?, ?, ?)
        """, [
            (2, 1, "2nd Year"),
            (3, 1, "Irregular"),
            (4, 2, "2nd Year"),
        ])
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def test_program_alias_and_year_level_normalization(self):
        self.assertEqual(normalize_program_code("BS CpE"), "BSCPE")
        self.assertEqual(normalize_program_code("BSCpE"), "BSCPE")
        self.assertEqual(normalize_year_level("2nd year"), "2nd Year")
        self.assertEqual(normalize_year_level("4th Year"), "4th Year")

    def test_legacy_regular_request_with_stale_first_year_classification_routes_by_profile_year(self):
        # The student's submitted subjects may be from First Year, but a
        # Regular request must route to the 2nd Year Registrar based on profile.
        allowed, reason = registrar_can_access_student(
            self.cursor, 2, 10, request_id=100
        )
        self.assertTrue(allowed, reason)

        allowed, reason = registrar_can_access_student(
            self.cursor, 3, 10, request_id=100
        )
        self.assertFalse(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 3, 11, request_id=101
        )
        self.assertTrue(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 2, 11, request_id=101
        )
        self.assertFalse(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 2, 12, request_id=102
        )
        self.assertFalse(allowed)

        allowed, _ = registrar_can_access_student(
            self.cursor, 1, 12, request_id=102
        )
        self.assertTrue(allowed)


    def test_wrong_academic_period_and_wrong_role_are_denied(self):
        allowed, reason = registrar_can_access_student(
            self.cursor, 2, 10, academic_period_id=999
        )
        self.assertFalse(allowed)
        self.assertIn("Access denied", reason)

        allowed, reason = registrar_can_access_student(
            self.cursor, 5, 10, request_id=100
        )
        self.assertFalse(allowed)
        self.assertIn("Registrar authorization", reason)

    def test_classification_slot_mapping(self):
        self.assertEqual(
            normalize_student_slot("Regular", "1st year"), "1st Year"
        )
        self.assertEqual(
            normalize_student_slot("Irregular", "4th Year"), "Irregular"
        )
        self.assertEqual(
            normalize_student_slot("Transferee", "2nd Year"), "Transferee"
        )

    def test_unique_registrar_and_slot_constraints(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.cursor.execute("""
                INSERT INTO registrar_assignments(user_id, program_id, slot)
                VALUES (2, 1, '3rd Year')
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.cursor.execute("""
                INSERT INTO registrar_assignments(user_id, program_id, slot)
                VALUES (5, 1, '2nd Year')
            """)
        self.connection.rollback()

    def test_open_request_blocks_only_its_registrar_slot(self):
        year_blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        irregular_blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "Irregular"
        )
        chair_blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, None
        )

        self.assertTrue(any("request #100" in item for item in year_blockers))
        self.assertFalse(any("request #100" in item for item in irregular_blockers))
        self.assertTrue(any("request #100" in item for item in chair_blockers))

    def test_rejected_request_blocks_because_student_can_resubmit(self):
        self.cursor.execute(
            "UPDATE enrollment_requests SET status = 'Rejected' WHERE request_id = 100"
        )
        blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        self.assertTrue(any("request #100" in item for item in blockers))

    def test_completed_enrolled_transaction_does_not_block(self):
        self.cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Subjects Assigned'
            WHERE request_id = 100
        """)
        self.cursor.execute("""
            INSERT INTO enrollments(
                enrollment_id, student_record_id, academic_period_id, status
            ) VALUES (200, 10, 1, 'Enrolled')
        """)
        self.cursor.execute("""
            INSERT INTO enrollment_assessments(
                assessment_id, enrollment_id, status
            ) VALUES (300, 200, 'Released')
        """)
        blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        self.assertEqual(blockers, [])

    def test_draft_eaf_still_blocks_even_if_enrollment_is_enrolled(self):
        self.cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Subjects Assigned'
            WHERE request_id = 100
        """)
        self.cursor.execute("""
            INSERT INTO enrollments(
                enrollment_id, student_record_id, academic_period_id, status
            ) VALUES (200, 10, 1, 'Enrolled')
        """)
        self.cursor.execute("""
            INSERT INTO enrollment_assessments(
                assessment_id, enrollment_id, status
            ) VALUES (300, 200, 'Draft')
        """)
        blockers = get_assignment_reassignment_blockers(
            self.cursor, 1, "2nd Year"
        )
        self.assertTrue(any("EAF: Draft" in item for item in blockers))


    def test_enrollment_request_database_pagination(self):
        def make_database():
            connection = sqlite3.connect(":memory:")
            cursor = connection.cursor()
            cursor.executescript("""
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY,
                    role TEXT NOT NULL,
                    account_status TEXT NOT NULL DEFAULT 'Active',
                    full_name TEXT NOT NULL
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
                CREATE TABLE academic_periods (
                    academic_period_id INTEGER PRIMARY KEY,
                    school_year TEXT NOT NULL,
                    semester TEXT NOT NULL
                );
                CREATE TABLE enrollment_requests (
                    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_record_id INTEGER NOT NULL,
                    academic_period_id INTEGER NOT NULL,
                    student_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    verification_notes TEXT
                );
            """)
            cursor.execute(
                "INSERT INTO users(user_id, role, full_name) VALUES (2, 'Registrar', 'Test Registrar')"
            )
            cursor.execute(
                "INSERT INTO programs(program_id, program_code) VALUES (1, 'BSCpE')"
            )
            cursor.execute(
                "INSERT INTO academic_periods(academic_period_id, school_year, semester) VALUES (1, '2026-2027', 'First Semester')"
            )
            ensure_registrar_assignment_table(cursor)
            cursor.execute(
                "INSERT INTO registrar_assignments(user_id, program_id, slot) VALUES (2, 1, '1st Year')"
            )

            for index in range(23):
                student_record_id = index + 1
                student_user_id = index + 100
                cursor.execute(
                    "INSERT INTO users(user_id, role, full_name) VALUES (?, 'Student', ?)",
                    (student_user_id, f"Test Student {student_record_id}"),
                )
                cursor.execute("""
                    INSERT INTO students(
                        student_record_id, user_id, student_id, program, year_level
                    ) VALUES (?, ?, ?, 'BSCpE', '1st Year')
                """, (
                    student_record_id, student_user_id,
                    f"TEST-{student_record_id:03d}",
                ))
                request_status = (
                    "Pending Verification" if index < 12 else "For Correction"
                )
                cursor.execute("""
                    INSERT INTO enrollment_requests(
                        student_record_id, academic_period_id, student_type, status
                    ) VALUES (?, 1, 'Regular', ?)
                """, (student_record_id, request_status))

            connection.commit()
            return connection

        with patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=make_database,
        ):
            ok, first_page = get_registrar_enrollment_requests(
                2, status="All", page=1, page_size=10
            )
            self.assertTrue(ok, first_page)
            self.assertEqual(first_page["total"], 23)
            self.assertEqual(first_page["page"], 1)
            self.assertEqual(len(first_page["rows"]), 10)

            ok, second_page = get_registrar_enrollment_requests(
                2, status="All", page=2, page_size=10
            )
            self.assertTrue(ok, second_page)
            self.assertEqual(len(second_page["rows"]), 10)

            ok, third_page = get_registrar_enrollment_requests(
                2, status="All", page=3, page_size=10
            )
            self.assertTrue(ok, third_page)
            self.assertEqual(len(third_page["rows"]), 3)

            all_ids = (
                [row[0] for row in first_page["rows"]]
                + [row[0] for row in second_page["rows"]]
                + [row[0] for row in third_page["rows"]]
            )
            self.assertEqual(len(all_ids), 23)
            self.assertEqual(len(set(all_ids)), 23)

            ok, filtered_first = get_registrar_enrollment_requests(
                2, status="For Correction", page=1, page_size=10
            )
            self.assertTrue(ok, filtered_first)
            self.assertEqual(filtered_first["total"], 11)
            self.assertEqual(len(filtered_first["rows"]), 10)

            ok, filtered_second = get_registrar_enrollment_requests(
                2, status="For Correction", page=2, page_size=10
            )
            self.assertTrue(ok, filtered_second)
            self.assertEqual(filtered_second["total"], 11)
            self.assertEqual(len(filtered_second["rows"]), 1)
            self.assertTrue(
                all(row[9] == "For Correction" for row in filtered_first["rows"])
            )
            self.assertEqual(filtered_second["rows"][0][9], "For Correction")



class InactiveAdminAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:inactive_admin_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active',
                full_name TEXT,
                email TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY AUTOINCREMENT,
                school_year TEXT NOT NULL,
                semester TEXT NOT NULL,
                UNIQUE(school_year, semester)
            );
            INSERT INTO users
                (user_id, role, account_status, full_name, email)
            VALUES (1, 'Admin', 'Inactive', 'Inactive Admin', 'admin@example.test');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        self.request_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=open_test_connection
        )
        self.assignment_patcher = patch(
            "BE_RegistrarAssignments.connect_db",
            side_effect=open_test_connection
        )
        self.request_patcher.start()
        self.assignment_patcher.start()
        self.addCleanup(self.request_patcher.stop)
        self.addCleanup(self.assignment_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_inactive_admin_cannot_create_academic_period(self):
        from BE_EnrollmentRequests import create_academic_period

        ok, message = create_academic_period(
            1, "2026-2027", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("active Admin", message)
        count = self.connection.execute(
            "SELECT COUNT(*) FROM academic_periods"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_inactive_admin_cannot_view_staff_assignments(self):
        from BE_RegistrarAssignments import get_staff_assignment_summary

        ok, message = get_staff_assignment_summary(1)
        self.assertFalse(ok)
        self.assertIn("active Admin", message)

    def test_inactive_registrar_cannot_get_assignment_or_access_grade_operations(self):
        cursor = self.connection.cursor()
        cursor.execute(
            "INSERT INTO users(user_id, role, account_status) VALUES (2, 'Registrar', 'Inactive')"
        )
        cursor.execute(
            "INSERT INTO programs(program_id, program_code) VALUES (1, 'BSCpE')"
        )
        ensure_registrar_assignment_table(cursor)
        cursor.execute("""
            INSERT INTO registrar_assignments(user_id, program_id, slot)
            VALUES (2, 1, '1st Year')
        """)
        self.connection.commit()

        self.assertIsNone(get_registrar_assignment(cursor, 2))
        self.assertFalse(_validate_registrar(2, cursor))



class RegistrarAssignmentAdditionalCoverageTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.cursor = self.connection.cursor()
        self.cursor.executescript("""
            CREATE TABLE users(user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT);
            CREATE TABLE programs(program_id INTEGER PRIMARY KEY, program_code TEXT);
            CREATE TABLE students(student_record_id INTEGER PRIMARY KEY, program TEXT, year_level TEXT);
            CREATE TABLE enrollment_requests(
                request_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, student_type TEXT, status TEXT,
                student_classification TEXT
            );
            CREATE TABLE enrollments(
                enrollment_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            INSERT INTO users VALUES (1, 'Admin', 'Active');
            INSERT INTO users VALUES (2, 'Registrar', 'Active');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO students VALUES (10, 'BSCpE', '2nd Year');
            INSERT INTO enrollment_requests(
                request_id, student_record_id, academic_period_id,
                student_type, status, student_classification
            ) VALUES (100, 10, 1, 'Regular', 'Pending Verification', '2nd Year');
        """)
        ensure_registrar_assignment_table(self.cursor)
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def test_unknown_slot_and_legacy_column_migration(self):
        from BE_RegistrarAssignments import get_student_routing_details
        self.assertIsNone(normalize_student_slot("Unknown", "Unknown"))
        self.cursor.execute("DROP TABLE enrollment_requests")
        self.cursor.execute("""
            CREATE TABLE enrollment_requests(
                request_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, student_type TEXT, status TEXT
            )
        """)
        self.cursor.execute(
            "INSERT INTO enrollment_requests VALUES (1, 10, 1, 'Regular', 'Pending Verification')"
        )
        self.connection.commit()
        result = get_student_routing_details(self.cursor, 10, request_id=1)
        self.assertEqual(result["slot"], "2nd Year")
        columns = {row[1] for row in self.cursor.execute(
            "PRAGMA table_info(enrollment_requests)"
        ).fetchall()}
        self.assertIn("student_classification", columns)

    def test_routing_missing_student_request_and_unknown_type(self):
        from BE_RegistrarAssignments import get_student_routing_details
        self.assertIsNone(get_student_routing_details(self.cursor, 999))
        self.assertIsNone(get_student_routing_details(self.cursor, 10))
        self.assertIsNone(get_student_routing_details(self.cursor, 10, request_id=999))
        self.cursor.execute("""
            INSERT INTO enrollment_requests(
                request_id, student_record_id, academic_period_id,
                student_type, status, student_classification
            ) VALUES (2, 10, 1, 'Other', 'Pending Verification', 'Transferee')
        """)
        self.connection.commit()
        result = get_student_routing_details(self.cursor, 10, request_id=2)
        self.assertEqual(result["student_type"], "Transferee")
        self.assertEqual(result["slot"], "Transferee")

    def test_registrar_access_missing_inactive_and_unassigned(self):
        allowed, message = registrar_can_access_student(self.cursor, 999, 10, request_id=100)
        self.assertFalse(allowed)
        self.assertIn("not found", message)
        self.cursor.execute("UPDATE users SET account_status='Inactive' WHERE user_id=2")
        self.connection.commit()
        allowed, message = registrar_can_access_student(self.cursor, 2, 10, request_id=100)
        self.assertFalse(allowed)
        self.assertIn("inactive", message)
        self.cursor.execute("UPDATE users SET account_status='Active' WHERE user_id=2")
        self.connection.commit()
        allowed, message = registrar_can_access_student(self.cursor, 2, 10, request_id=100)
        self.assertFalse(allowed)
        self.assertIn("No Registrar program", message)

    def test_blockers_handle_missing_program_and_other_program_rows(self):
        self.assertIn("does not exist", get_assignment_reassignment_blockers(self.cursor, 999)[0])
        self.cursor.execute("INSERT INTO programs VALUES (2, 'BSECE')")
        self.cursor.execute("INSERT INTO students VALUES (11, 'BSECE', '2nd Year')")
        self.cursor.execute(
            "INSERT INTO enrollment_requests(request_id,student_record_id,academic_period_id,student_type,status,student_classification) VALUES (101, 11, 1, 'Regular', 'Pending Verification', '2nd Year')"
        )
        self.cursor.execute(
            "INSERT INTO enrollments(enrollment_id,student_record_id,academic_period_id,status) "
            "VALUES (201, 11, 1, 'Pending')"
        )
        self.connection.commit()
        blockers = get_assignment_reassignment_blockers(self.cursor, 1, "2nd Year")
        self.assertFalse(any("#101" in blocker for blocker in blockers))

    def test_staff_assignment_summary_success_and_database_error(self):
        import BE_RegistrarAssignments as module
        database = sqlite3.connect(":memory:")
        database.executescript("""
            CREATE TABLE users(user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT, full_name TEXT, email TEXT);
            CREATE TABLE programs(program_id INTEGER PRIMARY KEY, program_code TEXT);
            INSERT INTO users VALUES (1, 'Admin', 'Active', 'Admin', 'admin@mpc.edu.ph');
            INSERT INTO users VALUES (2, 'Registrar', 'Active', 'Registrar', 'registrar@mpc.edu.ph');
            INSERT INTO programs VALUES (1, 'BSCpE');
        """)
        with patch.object(module, "connect_db", return_value=database):
            ok, rows = module.get_staff_assignment_summary(1)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 1)

        broken = sqlite3.connect(":memory:")
        broken.executescript("""
            CREATE TABLE users(user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT);
            INSERT INTO users VALUES (1, 'Admin', 'Active');
        """)
        with patch.object(module, "connect_db", return_value=broken):
            ok, message = module.get_staff_assignment_summary(1)
        self.assertFalse(ok)
        self.assertIn("Unable to load Registrar assignments", message)


    def test_routing_handles_transferee_and_empty_saved_classification(self):
        from BE_RegistrarAssignments import get_student_routing_details
        self.cursor.execute("""
            INSERT INTO enrollment_requests(
                request_id, student_record_id, academic_period_id,
                student_type, status, student_classification
            ) VALUES (3, 10, 1, 'Transferee', 'Pending Verification', NULL)
        """)
        self.connection.commit()
        routing = get_student_routing_details(self.cursor, 10, request_id=3)
        self.assertEqual(routing["student_type"], "Transferee")
        self.assertEqual(routing["slot"], "Transferee")

        self.cursor.execute("""
            INSERT INTO enrollment_requests(
                request_id, student_record_id, academic_period_id,
                student_type, status, student_classification
            ) VALUES (4, 10, 1, '', 'Pending Verification', '')
        """)
        self.connection.commit()
        self.assertIsNone(get_student_routing_details(
            self.cursor, 10, request_id=4
        ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
