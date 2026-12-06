import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChairSections import (
    get_section_eligible_students,
    assign_student_to_section,
    get_section_setup_options,
    create_program_section,
    get_program_sections,
    get_section_students,
    update_program_section,
    delete_program_section,
)


class ProgramChairSectionYearValidationTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:program_chair_sections_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                full_name TEXT,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL,
                program_id INTEGER NOT NULL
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
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                subject_code TEXT,
                previous_grade REAL,
                previous_grade_released INTEGER DEFAULT 0
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade REAL,
                is_released INTEGER DEFAULT 0
            );

            INSERT INTO users(user_id, role, full_name) VALUES (7, 'Program Chair', 'Chair');
            INSERT INTO users(user_id, role, full_name) VALUES (8, 'Student', 'First Year Student');
            INSERT INTO users(user_id, role, full_name) VALUES (9, 'Student', 'Second Year Student');
            INSERT INTO users(user_id, role, full_name) VALUES (10, 'Student', 'Other Program Student');
            INSERT INTO users(user_id, role, full_name) VALUES (11, 'Student', 'Pending Verification Student');
            INSERT INTO users(user_id, role, full_name) VALUES (12, 'Student', 'No Subjects Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 8, 'S-101', 'BSCpE', '1st Year');
            INSERT INTO students VALUES (102, 9, 'S-102', 'BSCpE', 'Second Year');
            INSERT INTO students VALUES (103, 10, 'S-103', 'BSIT', '1st Year');
            INSERT INTO students VALUES (104, 11, 'S-104', 'BSCpE', '1st Year');
            INSERT INTO students VALUES (105, 12, 'S-105', 'BSCpE', '1st Year');
            INSERT INTO academic_periods VALUES (3, '2026-2027', 'First Semester');
            INSERT INTO curriculum_subjects VALUES (201, 1, 'First Year');
            INSERT INTO curriculum_subjects VALUES (202, 1, 'Second Year');
            INSERT INTO enrollment_requests VALUES (501, 101, 3, 'Subjects Assigned');
            INSERT INTO enrollment_requests VALUES (502, 102, 3, 'Program Chair Verified');
            INSERT INTO enrollment_requests VALUES (503, 103, 3, 'Program Chair Verified');
            INSERT INTO enrollment_requests VALUES (504, 104, 3, 'Pending Verification');
            INSERT INTO enrollment_requests VALUES (505, 105, 3, 'Program Chair Verified');
            INSERT INTO student_subjects VALUES (801, 101, 201, 3, 'For Assessment');
            INSERT INTO student_subjects VALUES (802, 102, 202, 3, 'For Assessment');
            INSERT INTO grades VALUES (901, 801, 2.00, 1);
            INSERT INTO enrollment_request_subjects VALUES (701, 502, 'MATH101', 2.25, 1);
        """)

        self.connection.execute("""
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                section_name TEXT NOT NULL,
                created_by INTEGER NOT NULL
            )
        """)
        self.connection.execute("""
            INSERT INTO program_sections
                VALUES (401, 1, 3, 'First Year', '1-1', 7)
        """)
        self.connection.commit()

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_ProgramChairSections.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_eligible_list_contains_only_matching_year_level_students(self):
        ok, rows = get_section_eligible_students(7, 401)
        self.assertTrue(ok, rows)
        self.assertEqual([row[0] for row in rows], [101])

    def test_subjects_assigned_student_is_listed_even_without_enrollment_record(self):
        ok, rows = get_section_eligible_students(7, 401)
        self.assertTrue(ok, rows)
        self.assertEqual([row[0] for row in rows], [101])
        self.assertIsNone(self.connection.execute(
            "SELECT 1 FROM enrollments WHERE student_record_id = 101"
        ).fetchone())
        self.assertEqual(self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 501"
        ).fetchone()[0], "Subjects Assigned")

    def test_pending_verification_request_is_not_listed(self):
        ok, rows = get_section_eligible_students(7, 401)
        self.assertTrue(ok, rows)
        self.assertNotIn(104, [row[0] for row in rows])

    def test_assignment_rejects_request_not_verified_by_program_chair(self):
        ok, message = assign_student_to_section(7, 401, 104)
        self.assertFalse(ok)
        self.assertIn("program chair verified", message.lower())
        count = self.connection.execute(
            "SELECT COUNT(*) FROM student_section_assignments"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_student_without_assigned_subjects_is_not_listed(self):
        ok, rows = get_section_eligible_students(7, 401)
        self.assertTrue(ok, rows)
        self.assertNotIn(102, [row[0] for row in rows])

    def test_assignment_rejects_student_without_assigned_subjects(self):
        ok, message = assign_student_to_section(7, 401, 105)
        self.assertFalse(ok)
        self.assertIn("assigned subject", message.lower())

    def test_assignment_rejects_student_from_different_year_level(self):
        ok, message = assign_student_to_section(7, 401, 102)
        self.assertFalse(ok)
        self.assertIn("year level does not match", message.lower())
        count = self.connection.execute(
            "SELECT COUNT(*) FROM student_section_assignments"
        ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_assignment_accepts_matching_year_level_alias(self):
        ok, message = assign_student_to_section(7, 401, 101)
        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT section_id, student_record_id, academic_period_id
            FROM student_section_assignments
        """).fetchone()
        self.assertEqual(row, (401, 101, 3))


    def test_section_setup_and_management_lists_handle_success_and_database_errors(self):
        ok, options = get_section_setup_options(7)
        self.assertTrue(ok, options)
        self.assertIn("First Year", options["year_levels"])

        ok, sections = get_program_sections(7)
        self.assertTrue(ok, sections)
        self.assertEqual(len(sections), 1)
        ok, sections = get_program_sections(7, academic_period_id=3)
        self.assertTrue(ok, sections)
        self.assertEqual(len(sections), 1)

        self.connection.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id, assigned_at)
            VALUES (401, 101, 3, '2026-12-01')
        """)
        self.connection.commit()
        ok, students = get_section_students(7, 401)
        self.assertTrue(ok, students)
        self.assertEqual([row[0] for row in students], ["S-101"])

    def test_section_setup_and_list_queries_report_schema_errors(self):
        self.connection.execute("DROP TABLE curriculum_subjects")
        self.connection.commit()
        ok, message = get_section_setup_options(7)
        self.assertFalse(ok)
        self.assertIn("Database error", message)

        self.connection.execute("CREATE TABLE curriculum_subjects (program_id INTEGER, year_level TEXT)")
        self.connection.execute("DROP TABLE academic_periods")
        self.connection.commit()
        ok, message = get_program_sections(7)
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_create_section_validates_scope_period_curriculum_and_duplicates(self):
        ok, message = create_program_section(7, 3, "Invalid Year", "1")
        self.assertFalse(ok)
        self.assertIn("First Year through Fourth Year", message)

        ok, message = create_program_section(7, 3, "First Year", "0")
        self.assertFalse(ok)
        self.assertIn("positive section number", message)

        ok, message = create_program_section(999, 3, "First Year", "2")
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

        ok, message = create_program_section(7, 999, "First Year", "2")
        self.assertFalse(ok)
        self.assertIn("academic period does not exist", message)

        ok, message = create_program_section(7, 3, "Fourth Year", "1")
        self.assertFalse(ok)
        self.assertIn("not part of", message)

        self.connection.execute("""
            CREATE TRIGGER reject_duplicate_section_insert
            BEFORE INSERT ON program_sections
            WHEN NEW.section_name='1-1'
            BEGIN SELECT RAISE(ABORT, 'duplicate section'); END
        """)
        self.connection.commit()
        ok, message = create_program_section(7, 3, "First Year", "1")
        self.assertFalse(ok)
        self.assertIn("already exists", message)
        self.connection.execute("DROP TRIGGER reject_duplicate_section_insert")
        self.connection.commit()

        ok, message = create_program_section(7, 3, "First Year", "2")
        self.assertTrue(ok, message)

    def test_create_section_and_student_list_database_errors_are_reported(self):
        self.connection.execute("DROP TABLE academic_periods")
        self.connection.commit()
        ok, message = create_program_section(7, 3, "First Year", "2")
        self.assertFalse(ok)
        self.assertIn("Database error", message)

        self.connection.execute("CREATE TABLE academic_periods (academic_period_id INTEGER, school_year TEXT, semester TEXT)")
        self.connection.execute("DROP TABLE users")
        self.connection.commit()
        ok, message = get_section_students(7, 401)
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_section_rename_and_delete_validate_conflicts_and_assignments(self):
        ok, message = update_program_section(7, 401, "bad")
        self.assertFalse(ok)
        self.assertIn("positive section number", message)

        ok, message = update_program_section(7, 999, "2")
        self.assertFalse(ok)
        self.assertIn("not found", message)

        self.connection.execute(
            "UPDATE program_sections SET year_level='Mid-Year' WHERE section_id=401"
        )
        self.connection.commit()
        ok, message = update_program_section(7, 401, "2")
        self.assertFalse(ok)
        self.assertIn("unsupported year level", message)

        self.connection.execute(
            "UPDATE program_sections SET year_level='First Year' WHERE section_id=401"
        )
        self.connection.execute("""
            INSERT INTO program_sections
                (section_id, program_id, academic_period_id, year_level, section_name, created_by)
            VALUES (402, 1, 3, 'First Year', '1-2', 7)
        """)
        self.connection.commit()
        self.connection.execute("""
            CREATE TRIGGER reject_duplicate_section_rename
            BEFORE UPDATE OF section_name ON program_sections
            WHEN NEW.section_name='1-2'
            BEGIN SELECT RAISE(ABORT, 'duplicate section rename'); END
        """)
        self.connection.commit()
        ok, message = update_program_section(7, 401, "2")
        self.assertFalse(ok)
        self.assertIn("already exists", message)
        self.connection.execute("DROP TRIGGER reject_duplicate_section_rename")
        self.connection.commit()

        ok, message = delete_program_section(7, 999)
        self.assertFalse(ok)
        self.assertIn("not found", message)

        self.connection.execute(
            "INSERT INTO student_section_assignments(section_id, student_record_id, academic_period_id) "
            "VALUES (401, 101, 3)"
        )
        self.connection.commit()
        ok, message = delete_program_section(7, 401)
        self.assertFalse(ok)
        self.assertIn("assigned students", message)

        self.connection.execute("DELETE FROM student_section_assignments")
        self.connection.commit()
        ok, message = delete_program_section(7, 401)
        self.assertTrue(ok, message)

    def test_section_assignment_duplicate_and_database_error_paths(self):
        ok, message = assign_student_to_section(7, 401, 101)
        self.assertTrue(ok, message)
        duplicate, message = assign_student_to_section(7, 401, 101)
        self.assertFalse(duplicate)
        self.assertIn("already assigned", message)

        self.connection.execute("""
            CREATE TRIGGER fail_section_assignment
            BEFORE INSERT ON student_section_assignments
            BEGIN SELECT no_such_test_function(); END
        """)
        self.connection.commit()
        self.connection.execute("DELETE FROM student_section_assignments")
        self.connection.commit()
        ok, message = assign_student_to_section(7, 401, 101)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_section_read_and_assignment_operations_require_chair_assignment(self):
        ok, message = get_program_sections(999)
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

        ok, message = get_section_students(999, 401)
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

        ok, message = get_section_eligible_students(999, 401)
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

        ok, message = assign_student_to_section(999, 401, 101)
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

    def test_eligible_student_query_reports_database_error(self):
        self.connection.execute("DROP TABLE users")
        self.connection.commit()
        ok, message = get_section_eligible_students(7, 401)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_section_update_and_delete_report_unexpected_database_errors(self):
        self.connection.execute("""
            CREATE TRIGGER fail_section_rename
            BEFORE UPDATE ON program_sections
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        ok, message = update_program_section(7, 401, "3")
        self.assertFalse(ok)
        self.assertIn("Database error", message)

        self.connection.execute("DROP TRIGGER fail_section_rename")
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS student_section_assignments (
                assignment_id INTEGER PRIMARY KEY,
                section_id INTEGER, student_record_id INTEGER,
                academic_period_id INTEGER
            )
        """)
        self.connection.execute("""
            CREATE TRIGGER fail_section_delete
            BEFORE DELETE ON program_sections
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        ok, message = delete_program_section(7, 401)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
