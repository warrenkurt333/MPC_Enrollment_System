import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import add_curriculum_subject
from BE_AdminCurriculum import (
    add_admin_curriculum_subject,
    add_admin_program,
    update_admin_program,
    delete_admin_program,
    delete_admin_curriculum_subject,
    get_admin_curriculum_subjects,
    update_admin_curriculum_subject,
)


class AdminCurriculumTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:TestAdminCurriculumpy_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL UNIQUE,
                program_name TEXT NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL UNIQUE,
                subject_title TEXT NOT NULL,
                units INTEGER NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                semester TEXT NOT NULL,
                prerequisite TEXT,
                corequisite TEXT,
                display_order INTEGER,
                FOREIGN KEY(program_id) REFERENCES programs(program_id),
                FOREIGN KEY(subject_id) REFERENCES subjects(subject_id),
                UNIQUE(program_id, subject_id, year_level, semester)
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                FOREIGN KEY(curriculum_subject_id)
                    REFERENCES curriculum_subjects(curriculum_subject_id)
            );
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                FOREIGN KEY(program_id) REFERENCES programs(program_id)
            );
            INSERT INTO users(user_id, role) VALUES (1, 'Admin'), (2, 'Registrar');
            INSERT INTO programs(program_id, program_code, program_name)
            VALUES (1, 'BSCpE', 'Computer Engineering'),
                   (2, 'BSECE', 'Electronics Engineering');
            INSERT INTO subjects(subject_id, subject_code, subject_title, units)
            VALUES (1, 'CPE101', 'Introduction to CpE', 3);
            INSERT INTO curriculum_subjects(
                curriculum_subject_id, program_id, subject_id,
                year_level, semester, prerequisite, corequisite, display_order
            ) VALUES (
                1, 1, 1, '1st Year', 'First Semester', NULL, NULL, 1
            );
        """)
        def open_test_connection():
            connection = sqlite3.connect(self.db_uri, uri=True)
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        patcher = patch("BE_AdminCurriculum.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_rejects_non_admin_for_read_and_write(self):
        ok, message = get_admin_curriculum_subjects(2, "BSCpE")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)
        ok, message = add_admin_curriculum_subject(
            2, "BSCpE", "CPE102", "Programming", 3,
            "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_inactive_admin_cannot_read_or_modify_curriculum(self):
        self.connection.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 1"
        )
        self.connection.commit()

        ok, message = get_admin_curriculum_subjects(1, "BSCpE")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "CPE102", "Programming", 3,
            "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        count = self.connection.execute(
            "SELECT COUNT(*) FROM curriculum_subjects"
        ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_legacy_curriculum_add_entry_point_also_requires_admin(self):
        ok, message = add_curriculum_subject(
            2, "BSCpE", "CPE102", "Programming", 3,
            "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_adds_subject_and_reuses_matching_shared_subject(self):
        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "CPE102", "Programming 1", 3,
            "1st Year", "Second Semester", "CPE101", None, 2
        )
        self.assertTrue(ok, message)
        ok, rows = get_admin_curriculum_subjects(1, "BSCpE")
        self.assertTrue(ok)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][1], "CPE102")

        ok, message = add_admin_curriculum_subject(
            1, "BSECE", "CPE102", "Programming 1", 3,
            "1st Year", "First Semester"
        )
        self.assertTrue(ok, message)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM subjects WHERE subject_code = 'CPE102'"
            ).fetchone()[0],
            1
        )

    def test_rejects_conflicting_subject_code_details(self):
        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "CPE101", "Different Title", 4,
            "2nd Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("different details", message)

    def test_updates_subject_and_curriculum_mapping(self):
        ok, message = update_admin_curriculum_subject(
            1, 1, "CPE101", "Introduction to Computer Engineering",
            4, "2nd Year", "Second Semester", "MATH101", None, 5
        )
        self.assertTrue(ok, message)
        row = self.connection.execute("""
            SELECT s.subject_title, s.units, cs.year_level,
                   cs.semester, cs.prerequisite, cs.display_order
            FROM curriculum_subjects cs
            JOIN subjects s ON s.subject_id = cs.subject_id
            WHERE cs.curriculum_subject_id = 1
        """).fetchone()
        self.assertEqual(
            row,
            (
                "Introduction to Computer Engineering", 4,
                "2nd Year", "Second Semester", "MATH101", 5
            )
        )

    def test_blocks_delete_when_subject_is_used_by_a_student(self):
        self.connection.execute("""
            INSERT INTO student_subjects(
                student_subject_id, student_record_id, curriculum_subject_id
            ) VALUES (1, 100, 1)
        """)
        self.connection.commit()
        ok, message = delete_admin_curriculum_subject(1, 1)
        self.assertFalse(ok)
        self.assertIn("linked to student enrollment records", message)
        self.assertIsNotNone(
            self.connection.execute(
                "SELECT curriculum_subject_id FROM curriculum_subjects WHERE curriculum_subject_id = 1"
            ).fetchone()
        )

    def test_program_crud_and_admin_authorization(self):
        ok, message = add_admin_program(2, "BSIT", "Information Technology")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = add_admin_program(1, "BSIT", "Information Technology")
        self.assertTrue(ok, message)
        program_id = self.connection.execute(
            "SELECT program_id FROM programs WHERE program_code = 'BSIT'"
        ).fetchone()[0]
        ok, message = update_admin_program(1, program_id, "BSIT", "Bachelor of Science in IT")
        self.assertTrue(ok, message)
        ok, message = delete_admin_program(1, program_id)
        self.assertTrue(ok, message)

    def test_program_delete_is_blocked_when_students_use_it(self):
        # Remove the curriculum mapping so this test isolates the student-record safeguard.
        self.connection.execute(
            "DELETE FROM curriculum_subjects WHERE program_id = 1"
        )
        self.connection.execute(
            "INSERT INTO students(student_record_id, program) VALUES (10, 'BSCpE')"
        )
        self.connection.commit()
        ok, message = delete_admin_program(1, 1)
        self.assertFalse(ok)
        self.assertIn("student records", message)

    def test_program_delete_is_blocked_when_sections_use_it(self):
        self.connection.execute(
            "INSERT INTO program_sections(section_id, program_id) VALUES (1, 1)"
        )
        self.connection.commit()
        ok, message = delete_admin_program(1, 1)
        self.assertFalse(ok)
        self.assertIn("in use", message)
        self.assertIsNotNone(
            self.connection.execute(
                "SELECT program_id FROM programs WHERE program_id = 1"
            ).fetchone()
        )

    def test_deletes_unused_mapping_and_orphan_subject(self):
        ok, message = delete_admin_curriculum_subject(1, 1)
        self.assertTrue(ok, message)
        self.assertIsNone(
            self.connection.execute(
                "SELECT curriculum_subject_id FROM curriculum_subjects WHERE curriculum_subject_id = 1"
            ).fetchone()
        )
        self.assertIsNone(
            self.connection.execute(
                "SELECT subject_id FROM subjects WHERE subject_id = 1"
            ).fetchone()
        )


    def test_subject_field_validation_rejects_all_invalid_inputs(self):
        from BE_AdminCurriculum import _validate_subject_fields

        invalid_cases = [
            ((None, "Title", 3, "1st Year", "First Semester", 1), "must be text"),
            ((" ", "Title", 3, "1st Year", "First Semester", 1), "required"),
            (("CPE101", "", 3, "1st Year", "First Semester", 1), "required"),
            (("CPE101", "Title", True, "1st Year", "First Semester", 1), "whole numbers"),
            (("CPE101", "Title", 3, "1st Year", "First Semester", False), "whole numbers"),
            (("CPE101", "Title", "bad", "1st Year", "First Semester", 1), "whole numbers"),
            (("CPE101", "Title", 0, "1st Year", "First Semester", 1), "greater than zero"),
            (("CPE101", "Title", 3, "1st Year", "First Semester", 0), "at least 1"),
            (("CPE101", "Title", 3, "1st Year", "First Semester", 1, 123), "Prerequisite"),
            (("CPE101", "Title", 3, "1st Year", "First Semester", 1, None, 123), "Corequisite"),
            (("CPE101", "Title", 3, "5th Year", "First Semester", 1), "year level"),
            (("CPE101", "Title", 3, "1st Year", "Third Semester", 1), "semester"),
        ]
        for args, expected in invalid_cases:
            with self.subTest(args=args):
                valid, message, values = _validate_subject_fields(*args)
                self.assertFalse(valid)
                self.assertIn(expected.lower(), message.lower())
                self.assertIsNone(values)

        valid, message, values = _validate_subject_fields(
            " cpe101 ", " Title ", "3", "1st Year", "First Semester", "2"
        )
        self.assertTrue(valid, message)
        self.assertEqual(values, ("CPE101", "Title", 3, "1st Year", "First Semester", 2))

    def test_admin_program_list_returns_sorted_programs(self):
        from BE_AdminCurriculum import get_admin_programs

        ok, rows = get_admin_programs(1)
        self.assertTrue(ok, rows)
        self.assertEqual([row[1] for row in rows], ["BSCpE", "BSECE"])

    def test_add_subject_rejects_missing_program_and_duplicate_placement(self):
        ok, message = add_admin_curriculum_subject(
            1, "UNKNOWN", "CPE102", "Programming", 3,
            "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("program does not exist", message)

        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "CPE101", "Introduction to CpE", 3,
            "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("already in that curriculum", message)

    def test_update_subject_rejects_missing_mapping_and_duplicate_code(self):
        ok, message = update_admin_curriculum_subject(
            1, 999, "CPE101", "Title", 3, "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("not found", message)

        ok, message = update_admin_curriculum_subject(
            1, 1, "CPE101", "Title", 3, "1st Year", "First Semester"
        )
        self.assertTrue(ok, message)

        self.connection.execute(
            "INSERT INTO subjects(subject_id, subject_code, subject_title, units) "
            "VALUES (2, 'CPE102', 'Programming', 3)"
        )
        self.connection.commit()
        ok, message = update_admin_curriculum_subject(
            1, 1, "CPE102", "Programming", 3, "2nd Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("already uses this subject code", message)

    def test_delete_subject_rejects_missing_mapping(self):
        ok, message = delete_admin_curriculum_subject(1, 999)
        self.assertFalse(ok)
        self.assertIn("not found", message)

    def test_program_crud_rejects_blank_duplicate_and_missing_values(self):
        ok, message = add_admin_program(1, " ", "Information Technology")
        self.assertFalse(ok)
        self.assertIn("required", message)

        ok, message = add_admin_program(1, "BSECE", "Duplicate Program")
        self.assertFalse(ok)
        self.assertIn("already exists", message)

        ok, message = update_admin_program(1, 999, "BSIT", "Information Technology")
        self.assertFalse(ok)
        self.assertIn("not found", message)

        ok, message = update_admin_program(1, 1, "", "Computer Engineering")
        self.assertFalse(ok)
        self.assertIn("required", message)

    def test_program_code_cannot_change_while_student_records_use_it(self):
        self.connection.execute(
            "INSERT INTO students(student_record_id, program) VALUES (10, 'BSCpE')"
        )
        self.connection.commit()
        ok, message = update_admin_program(
            1, 1, "BSCPE-NEW", "Computer Engineering"
        )
        self.assertFalse(ok)
        self.assertIn("student records use it", message)

    def test_program_delete_rejects_missing_or_curriculum_linked_program(self):
        ok, message = delete_admin_program(1, 999)
        self.assertFalse(ok)
        self.assertIn("not found", message)

        ok, message = delete_admin_program(1, 1)
        self.assertFalse(ok)
        self.assertIn("in use", message)

    def test_program_delete_checks_program_chair_and_registrar_links(self):
        self.connection.execute("DELETE FROM curriculum_subjects WHERE program_id=1")
        self.connection.execute("""
            CREATE TABLE program_chairs (user_id INTEGER, program_id INTEGER)
        """)
        self.connection.execute(
            "INSERT INTO program_chairs(user_id, program_id) VALUES (9, 1)"
        )
        self.connection.commit()
        ok, message = delete_admin_program(1, 1)
        self.assertFalse(ok)
        self.assertIn("in use", message)

        self.connection.execute("DELETE FROM program_chairs")
        self.connection.execute("""
            CREATE TABLE registrar_assignments (user_id INTEGER, program_id INTEGER)
        """)
        self.connection.execute(
            "INSERT INTO registrar_assignments(user_id, program_id) VALUES (8, 1)"
        )
        self.connection.commit()
        ok, message = delete_admin_program(1, 1)
        self.assertFalse(ok)
        self.assertIn("in use", message)


    def test_update_rejects_duplicate_curriculum_placement(self):
        self.connection.execute(
            "INSERT INTO subjects(subject_id, subject_code, subject_title, units) "
            "VALUES (2, 'CPE102', 'Programming', 3)"
        )
        self.connection.execute("""
            INSERT INTO curriculum_subjects(
                curriculum_subject_id, program_id, subject_id,
                year_level, semester, display_order
            ) VALUES (2, 1, 1, '2nd Year', 'First Semester', 2)
        """)
        self.connection.commit()

        ok, message = update_admin_curriculum_subject(
            1, 1, "CPE101", "Introduction to CpE", 3,
            "2nd Year", "First Semester"
        )

        self.assertFalse(ok)
        self.assertIn("already mapped", message)

    def test_delete_curriculum_subject_when_optional_student_table_is_absent(self):
        self.connection.execute("DROP TABLE student_subjects")
        self.connection.commit()

        ok, message = delete_admin_curriculum_subject(1, 1)

        self.assertTrue(ok, message)
        self.assertIsNone(self.connection.execute(
            "SELECT subject_id FROM subjects WHERE subject_id = 1"
        ).fetchone())

    def test_delete_shared_subject_preserves_subject_row(self):
        self.connection.execute(
            "INSERT INTO curriculum_subjects("
            "curriculum_subject_id, program_id, subject_id, year_level, semester"
            ") VALUES (2, 2, 1, '1st Year', 'First Semester')"
        )
        self.connection.commit()

        ok, message = delete_admin_curriculum_subject(1, 1)

        self.assertTrue(ok, message)
        self.assertIsNotNone(self.connection.execute(
            "SELECT subject_id FROM subjects WHERE subject_id = 1"
        ).fetchone())
        self.assertIsNotNone(self.connection.execute(
            "SELECT curriculum_subject_id FROM curriculum_subjects WHERE curriculum_subject_id = 2"
        ).fetchone())

    def test_program_code_update_rejects_duplicate_code(self):
        ok, message = update_admin_program(
            1, 1, "BSECE", "Duplicate Code"
        )

        self.assertFalse(ok)
        self.assertIn("already uses this code", message)

    def test_program_delete_succeeds_when_no_optional_link_tables_exist(self):
        self.connection.execute("DELETE FROM curriculum_subjects WHERE program_id = 1")
        self.connection.execute("DROP TABLE program_sections")
        self.connection.commit()

        ok, message = delete_admin_program(1, 1)

        self.assertTrue(ok, message)
        self.assertIsNone(self.connection.execute(
            "SELECT program_id FROM programs WHERE program_id = 1"
        ).fetchone())


    def test_admin_program_and_curriculum_read_queries_handle_sql_errors(self):
        from BE_AdminCurriculum import get_admin_programs

        self.connection.execute("PRAGMA foreign_keys = OFF")
        self.connection.execute("DROP TABLE programs")
        self.connection.commit()
        ok, message = get_admin_programs(1)
        self.assertFalse(ok)
        self.assertIn("Unable to load programs", message)

    def test_curriculum_query_handles_missing_program_table(self):
        self.connection.execute("PRAGMA foreign_keys = OFF")
        self.connection.execute("DROP TABLE programs")
        self.connection.commit()

        ok, message = get_admin_curriculum_subjects(1, "BSCpE")

        self.assertFalse(ok)
        self.assertIn("Unable to load curriculum", message)

    def test_add_curriculum_subject_handles_integrity_and_database_errors(self):
        self.connection.execute("""
            CREATE TRIGGER reject_curriculum_insert
            BEFORE INSERT ON curriculum_subjects
            BEGIN
                SELECT RAISE(ABORT, 'blocked by test trigger');
            END;
        """)
        self.connection.commit()

        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "CPE102", "Programming", 3,
            "2nd Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("already exists", message)

        self.connection.execute("DROP TRIGGER reject_curriculum_insert")
        self.connection.execute("PRAGMA foreign_keys = OFF")
        self.connection.execute("DROP TABLE subjects")
        self.connection.commit()

        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "CPE103", "Programming 2", 3,
            "2nd Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Unable to add curriculum subject", message)

    def test_update_curriculum_subject_handles_sql_error(self):
        self.connection.execute("PRAGMA foreign_keys = OFF")
        self.connection.execute("DROP TABLE subjects")
        self.connection.commit()

        ok, message = update_admin_curriculum_subject(
            1, 1, "CPE101", "Changed", 3,
            "2nd Year", "First Semester"
        )

        self.assertFalse(ok)
        self.assertIn("Unable to update curriculum subject", message)

    def test_delete_curriculum_subject_handles_sql_error(self):
        self.connection.execute("PRAGMA foreign_keys = OFF")
        self.connection.execute("DROP TABLE curriculum_subjects")
        self.connection.commit()

        ok, message = delete_admin_curriculum_subject(1, 1)

        self.assertFalse(ok)
        self.assertIn("Unable to remove curriculum subject", message)

    def test_program_crud_handles_database_errors(self):
        self.connection.execute("PRAGMA foreign_keys = OFF")
        self.connection.execute("DROP TABLE programs")
        self.connection.commit()

        ok, message = add_admin_program(1, "BSIT", "Information Technology")
        self.assertFalse(ok)
        self.assertIn("Unable to create program", message)

        ok, message = update_admin_program(1, 1, "BSCPE2", "Computer Engineering")
        self.assertFalse(ok)
        self.assertIn("Unable to update program", message)

        ok, message = delete_admin_program(1, 1)
        self.assertFalse(ok)
        self.assertIn("Unable to delete program", message)


    def test_admin_curriculum_mutations_reject_invalid_fields_and_non_admin(self):
        from BE_AdminCurriculum import get_admin_programs

        ok, message = get_admin_programs(2)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = add_admin_curriculum_subject(
            1, "BSCpE", "", "Title", 3, "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("required", message)

        ok, message = update_admin_curriculum_subject(
            1, 1, "", "Title", 3, "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("required", message)

        ok, message = update_admin_curriculum_subject(
            2, 1, "CPE101", "Title", 3, "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = delete_admin_curriculum_subject(2, 1)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = update_admin_program(2, 1, "BSCPE", "Computer Engineering")
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

        ok, message = delete_admin_program(2, 2)
        self.assertFalse(ok)
        self.assertIn("Admin authorization", message)

    def test_update_curriculum_subject_handles_integrity_error(self):
        self.connection.execute("""
            CREATE TRIGGER reject_subject_update
            BEFORE UPDATE ON subjects
            BEGIN
                SELECT RAISE(ABORT, 'simulated unique conflict');
            END
        """)
        self.connection.commit()

        ok, message = update_admin_curriculum_subject(
            1, 1, "CPE101", "Changed Title", 3,
            "2nd Year", "First Semester"
        )

        self.assertFalse(ok)
        self.assertIn("already in use", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
