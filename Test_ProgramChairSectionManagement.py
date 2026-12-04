import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChairSections import (
    get_section_setup_options,
    create_program_section,
    get_program_sections,
    get_section_students,
    get_section_eligible_students,
    assign_student_to_section,
    update_program_section,
    delete_program_section,
)


class ProgramChairSectionManagementTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:program_chair_section_management_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            PRAGMA foreign_keys = ON;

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
                status TEXT NOT NULL DEFAULT 'For Assessment'
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );

            INSERT INTO users(user_id, role, full_name) VALUES
                (7, 'Program Chair', 'Assigned Chair'),
                (8, 'Student', 'A Student'),
                (9, 'Student', 'B Student'),
                (10, 'Student', 'Other Program Student'),
                (11, 'Student', 'Pending Student'),
                (12, 'Student', 'No Subject Student'),
                (13, 'Student', 'Inactive Student'),
                (20, 'Program Chair', 'Unassigned Chair'),
                (21, 'Program Chair', 'Inactive Chair'),
                (22, 'Program Chair', 'Other Program Chair');

            UPDATE users SET account_status='Inactive' WHERE user_id=21;
            UPDATE users SET account_status='Inactive' WHERE user_id=13;

            INSERT INTO programs VALUES (1, 'BSCpE'), (2, 'BSECE');
            INSERT INTO program_chairs VALUES (7, 1), (21, 1), (22, 2);
            INSERT INTO academic_periods VALUES
                (3, '2026-2027', 'First Semester'),
                (4, '2026-2027', 'Second Semester');
            INSERT INTO curriculum_subjects VALUES
                (201, 1, 'First Year'),
                (202, 1, 'Second Year'),
                (203, 1, 'Mid-Year'),
                (204, 2, 'First Year');

            INSERT INTO students VALUES
                (101, 8, 'S-101', 'BSCpE', '1st Year'),
                (102, 9, 'S-102', 'BSCpE', 'Second Year'),
                (103, 10, 'S-103', 'BSECE', '1st Year'),
                (104, 11, 'S-104', 'BSCpE', '1st Year'),
                (105, 12, 'S-105', 'BSCpE', '1st Year'),
                (106, 13, 'S-106', 'BSCpE', '1st Year');

            INSERT INTO enrollment_requests VALUES
                (501, 101, 3, 'Subjects Assigned'),
                (502, 102, 3, 'Program Chair Verified'),
                (503, 103, 3, 'Program Chair Verified'),
                (504, 104, 3, 'Pending Verification'),
                (505, 105, 3, 'Program Chair Verified'),
                (506, 106, 3, 'Program Chair Verified');

            INSERT INTO student_subjects VALUES
                (801, 101, 201, 3, 'For Assessment'),
                (802, 102, 202, 3, 'For Assessment'),
                (803, 103, 204, 3, 'For Assessment'),
                (804, 104, 201, 3, 'For Assessment'),
                (806, 106, 201, 3, 'For Assessment');
        """)

        self.connection.executescript("""
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                section_name TEXT NOT NULL,
                created_by INTEGER NOT NULL,
                UNIQUE(program_id, academic_period_id, year_level, section_name)
            );
            CREATE TABLE student_section_assignments (
                assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                section_id INTEGER NOT NULL,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                assigned_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_record_id, academic_period_id)
            );
            INSERT INTO program_sections VALUES
                (401, 1, 3, 'First Year', '1-1', 7),
                (402, 1, 3, 'Second Year', '2-1', 7),
                (403, 2, 3, 'First Year', '1-1', 22);
        """)
        self.connection.commit()

        def open_test_connection(*args, **kwargs):
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_ProgramChairSections.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_setup_options_include_program_years_and_academic_periods(self):
        ok, data = get_section_setup_options(7)
        self.assertTrue(ok, data)
        self.assertEqual(data["program_code"], "BSCpE")
        self.assertEqual(data["year_levels"], ["First Year", "Second Year"])
        self.assertEqual(data["periods"], [
            (4, "2026-2027", "Second Semester"),
            (3, "2026-2027", "First Semester"),
        ])

    def test_setup_options_reject_unassigned_and_inactive_chairs(self):
        for chair_id in (20, 21, 999):
            with self.subTest(chair_id=chair_id):
                ok, message = get_section_setup_options(chair_id)
                self.assertFalse(ok)
                self.assertIn("No program is assigned", message)

    def test_create_section_accepts_year_alias_and_normalizes_number(self):
        ok, message = create_program_section(7, 3, "1st Year", "02")
        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT program_id, academic_period_id, year_level, section_name, created_by
            FROM program_sections WHERE section_name='1-2'
        """).fetchone()
        self.assertEqual(row, (1, 3, "1st Year", "1-2", 7))

    def test_create_section_rejects_invalid_year_level_and_section_number(self):
        cases = [
            ("Irregular", "1", "Only First Year"),
            ("First Year", "0", "valid positive"),
            ("First Year", "-1", "valid positive"),
            ("First Year", "A", "valid positive"),
        ]
        for year, number, expected in cases:
            with self.subTest(year=year, number=number):
                ok, message = create_program_section(7, 3, year, number)
                self.assertFalse(ok)
                self.assertIn(expected.lower(), message.lower())

    def test_create_section_rejects_unknown_period_and_unsupported_curriculum_year(self):
        ok, message = create_program_section(7, 999, "First Year", "2")
        self.assertFalse(ok)
        self.assertIn("academic period does not exist", message.lower())

        ok, message = create_program_section(7, 3, "Third Year", "2")
        self.assertFalse(ok)
        self.assertIn("not part of your assigned program", message.lower())

    def test_create_section_rejects_duplicate_section_name(self):
        ok, message = create_program_section(7, 3, "First Year", "1")
        self.assertFalse(ok)
        self.assertIn("already exists", message.lower())

    def test_create_section_rejects_chair_without_program_assignment(self):
        ok, message = create_program_section(20, 3, "First Year", "2")
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

    def test_list_sections_returns_only_chairs_program_and_student_counts(self):
        self.connection.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (401, 101, 3)
        """)
        self.connection.commit()

        ok, rows = get_program_sections(7)
        self.assertTrue(ok, rows)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], 401)
        self.assertEqual(rows[0][5], 1)
        self.assertEqual(rows[1][0], 402)

    def test_list_sections_can_filter_by_academic_period(self):
        ok, rows = get_program_sections(7, 4)
        self.assertTrue(ok, rows)
        self.assertEqual(rows, [])

    def test_list_sections_rejects_unassigned_chair(self):
        ok, message = get_program_sections(20)
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

    def test_get_section_students_returns_roster_in_name_order(self):
        self.connection.executemany("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (401, ?, 3)
        """, [(102,), (101,)])
        self.connection.commit()

        ok, rows = get_section_students(7, 401)
        self.assertTrue(ok, rows)
        self.assertEqual([row[0] for row in rows], ["S-101", "S-102"])
        self.assertEqual([row[1] for row in rows], ["A Student", "B Student"])

    def test_get_section_students_cannot_read_another_program_section(self):
        ok, rows = get_section_students(7, 403)
        self.assertTrue(ok, rows)
        self.assertEqual(rows, [])

    def test_eligible_students_rejects_section_outside_chair_program(self):
        ok, message = get_section_eligible_students(7, 403)
        self.assertFalse(ok)
        self.assertIn("Section not found", message)

    def test_eligible_students_rejects_missing_section(self):
        ok, message = get_section_eligible_students(7, 999)
        self.assertFalse(ok)
        self.assertIn("Section not found", message)

    def test_assign_student_rejects_section_outside_chair_program(self):
        ok, message = assign_student_to_section(7, 403, 101)
        self.assertFalse(ok)
        self.assertIn("Section not found", message)

    def test_assign_student_rejects_student_already_assigned_in_period(self):
        self.connection.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (401, 101, 3)
        """)
        self.connection.commit()

        ok, message = assign_student_to_section(7, 401, 101)
        self.assertFalse(ok)
        self.assertIn("already assigned", message.lower())

    def test_assign_student_rejects_inactive_student(self):
        ok, message = assign_student_to_section(7, 401, 106)
        self.assertFalse(ok)
        self.assertIn("must be Program Chair Verified", message)

    def test_assign_student_is_locked_after_student_approval_is_sent(self):
        self.connection.execute("""
            INSERT INTO enrollments(enrollment_id, student_record_id, academic_period_id)
            VALUES (301, 101, 3)
        """)
        self.connection.commit()

        connection = sqlite3.connect(self.db_uri, uri=True)
        cursor = connection.cursor()
        from BE_StudentSubjectApproval import _ensure_subject_approval_tables
        _ensure_subject_approval_tables(cursor)
        cursor.execute("""
            INSERT INTO enrollment_subject_approvals
                (enrollment_id, status, sent_by)
            VALUES (301, 'Pending', 7)
        """)
        connection.commit()
        connection.close()

        ok, message = assign_student_to_section(7, 401, 101)
        self.assertFalse(ok)
        self.assertIn("changes are locked", message.lower())

    def test_update_section_renames_within_same_year_and_period(self):
        ok, message = update_program_section(7, 401, "03")
        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT year_level, academic_period_id, section_name
            FROM program_sections WHERE section_id=401
        """).fetchone()
        self.assertEqual(row, ("First Year", 3, "1-3"))

    def test_update_section_rejects_invalid_number_and_unknown_section(self):
        for number in ("", "0", "-2", "abc"):
            with self.subTest(number=number):
                ok, message = update_program_section(7, 401, number)
                self.assertFalse(ok)
                self.assertIn("valid positive", message.lower())

        ok, message = update_program_section(7, 999, "2")
        self.assertFalse(ok)
        self.assertIn("Section not found", message)

    def test_update_section_rejects_duplicate_name(self):
        self.connection.execute("""
            INSERT INTO program_sections
                (section_id, program_id, academic_period_id, year_level, section_name, created_by)
            VALUES (404, 1, 3, 'First Year', '1-2', 7)
        """)
        self.connection.commit()

        ok, message = update_program_section(7, 401, "2")
        self.assertFalse(ok)
        self.assertIn("already exists", message.lower())

    def test_update_section_rejects_other_program_and_unassigned_chair(self):
        ok, message = update_program_section(7, 403, "2")
        self.assertFalse(ok)
        self.assertIn("Section not found", message)

        ok, message = update_program_section(20, 401, "2")
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)

    def test_delete_empty_section_preserves_other_sections(self):
        ok, message = delete_program_section(7, 402)
        self.assertTrue(ok, message)
        self.assertIsNone(self.connection.execute(
            "SELECT 1 FROM program_sections WHERE section_id=402"
        ).fetchone())
        self.assertIsNotNone(self.connection.execute(
            "SELECT 1 FROM program_sections WHERE section_id=401"
        ).fetchone())

    def test_delete_section_is_blocked_when_students_are_assigned(self):
        self.connection.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (401, 101, 3)
        """)
        self.connection.commit()

        ok, message = delete_program_section(7, 401)
        self.assertFalse(ok)
        self.assertIn("assigned students", message.lower())
        self.assertIsNotNone(self.connection.execute(
            "SELECT 1 FROM program_sections WHERE section_id=401"
        ).fetchone())

    def test_delete_section_rejects_unknown_or_other_program_section(self):
        for section_id in (999, 403):
            with self.subTest(section_id=section_id):
                ok, message = delete_program_section(7, section_id)
                self.assertFalse(ok)
                self.assertIn("Section not found", message)

    def test_delete_section_rejects_unassigned_chair(self):
        ok, message = delete_program_section(20, 401)
        self.assertFalse(ok)
        self.assertIn("No program is assigned", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
