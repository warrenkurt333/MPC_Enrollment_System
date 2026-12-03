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


if __name__ == "__main__":
    unittest.main(verbosity=2)
