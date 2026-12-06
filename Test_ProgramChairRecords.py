import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChairRecords import (
    get_enrollment_section_options,
    update_enrollment_section,
    get_enrollment_edit_options,
)


class ProgramChairEnrollmentSectionYearTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:program_chair_records_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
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
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'For Assessment'
            );
            CREATE TABLE program_sections (
                section_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                year_level TEXT NOT NULL,
                section_name TEXT NOT NULL
            );
            CREATE TABLE student_section_assignments (
                assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                section_id INTEGER NOT NULL,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                assigned_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_record_id, academic_period_id)
            );

            INSERT INTO users(user_id, role) VALUES (7, 'Program Chair');
            INSERT INTO users(user_id, role) VALUES (8, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 8, 'BSCpE', '1st Year');
            INSERT INTO enrollments VALUES (301, 101, 3, 'For Assessment');
            INSERT INTO program_sections VALUES
                (401, 1, 3, 'First Year', '1-1'),
                (402, 1, 3, 'Second Year', '2-1');
        """)

        def open_test_connection(*args, **kwargs):
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_ProgramChairRecords.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_inactive_program_chair_cannot_access_enrollment_options(self):
        self.connection.execute("UPDATE users SET account_status='Inactive' WHERE user_id=7")
        self.connection.commit()
        ok, message = get_enrollment_section_options(7, 301)
        self.assertFalse(ok)
        self.assertIn("not found", message.lower())

    def test_program_chair_cannot_access_another_program_enrollment(self):
        self.connection.executescript("""
            INSERT INTO programs VALUES (2, 'BSECE');
            INSERT INTO users(user_id, role) VALUES (9, 'Student');
            INSERT INTO students VALUES (102, 9, 'BSECE', '1st Year');
            INSERT INTO enrollments VALUES (302, 102, 3);
            INSERT INTO program_sections VALUES
                (403, 2, 3, '1st Year', 'ECE-1');
        """)
        ok, message = get_enrollment_section_options(7, 302)
        self.assertFalse(ok)
        self.assertIn("not in your assigned program", message)

        ok, message = update_enrollment_section(7, 302, 403)
        self.assertFalse(ok)
        self.assertIn("not in your assigned program", message)

    def test_section_options_only_include_student_year_level(self):
        ok, data = get_enrollment_section_options(7, 301)
        self.assertTrue(ok, data)
        self.assertEqual([row[0] for row in data["sections"]], [401])

    def test_section_update_rejects_wrong_year_level(self):
        ok, message = update_enrollment_section(7, 301, 402)
        self.assertFalse(ok)
        self.assertIn("year level does not match", message.lower())
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM student_section_assignments"
            ).fetchone()[0],
            0,
        )

    def test_section_update_accepts_matching_year_level_alias(self):
        ok, message = update_enrollment_section(7, 301, 401, "Verified roster")
        self.assertTrue(ok, message)
        assignment = self.connection.execute("""
            SELECT section_id, student_record_id, academic_period_id
            FROM student_section_assignments
        """).fetchone()
        self.assertEqual(assignment, (401, 101, 3))
        audit = self.connection.execute("""
            SELECT old_section_name, new_section_name, reason
            FROM program_chair_section_audit
        """).fetchone()
        self.assertEqual(audit, ("Not Assigned", "1-1", "Verified roster"))


    def _prepare_editable_enrollment(self, status="For Assessment"):
        self.connection.execute(
            "ALTER TABLE enrollments ADD COLUMN status TEXT DEFAULT 'For Assessment'"
        )
        self.connection.execute(
            "UPDATE enrollments SET status=? WHERE enrollment_id=301", (status,)
        )
        self.connection.execute("""
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                curriculum_subject_id INTEGER,
                academic_period_id INTEGER,
                status TEXT
            )
        """)
        self.connection.executemany(
            "INSERT INTO student_subjects VALUES (?, 101, ?, 3, ?)",
            [(501, 1001, "For Assessment"), (502, 1002, "DROP")],
        )
        self.connection.execute(
            "INSERT INTO student_section_assignments "
            "(section_id, student_record_id, academic_period_id) VALUES (401, 101, 3)"
        )
        self.connection.commit()

    def test_edit_options_returns_subjects_sections_and_current_assignment(self):
        self._prepare_editable_enrollment()
        curriculum = [{"curriculum_subject_id": 1001, "subject_code": "GE-1"}]
        with patch(
            "BE_ProgramChair.get_curriculum_with_prerequisites",
            return_value=(True, curriculum),
        ):
            ok, data = get_enrollment_edit_options(7, 301)

        self.assertTrue(ok, data)
        self.assertEqual(data["student_record_id"], 101)
        self.assertEqual(data["academic_period_id"], 3)
        self.assertEqual(data["student_year_level"], "1st Year")
        self.assertEqual(data["program_code"], "BSCpE")
        self.assertEqual(data["current_subject_ids"], [1001])
        self.assertEqual(data["subjects"], curriculum)
        self.assertEqual([row[0] for row in data["sections"]], [401])
        self.assertEqual(data["current_section"], (401, "1-1"))

    def test_edit_options_rejects_missing_chair_enrollment_and_locked_status(self):
        self._prepare_editable_enrollment(status="Enrolled")
        ok, message = get_enrollment_edit_options(999, 301)
        self.assertFalse(ok)
        self.assertIn("Program Chair account not found", message)

        ok, message = get_enrollment_edit_options(7, 999)
        self.assertFalse(ok)
        self.assertIn("not in your assigned program", message)

        ok, message = get_enrollment_edit_options(7, 301)
        self.assertFalse(ok)
        self.assertIn("Only enrollments", message)

    def test_edit_options_propagates_curriculum_failure_and_database_errors(self):
        self._prepare_editable_enrollment()
        with patch(
            "BE_ProgramChair.get_curriculum_with_prerequisites",
            return_value=(False, "Curriculum unavailable"),
        ):
            ok, message = get_enrollment_edit_options(7, 301)
        self.assertFalse(ok)
        self.assertEqual(message, "Curriculum unavailable")

        self.connection.execute("DROP TABLE program_sections")
        self.connection.commit()
        ok, message = get_enrollment_edit_options(7, 301)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_section_update_returns_early_when_already_assigned(self):
        self.connection.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (401, 101, 3)
        """)
        self.connection.commit()

        ok, message = update_enrollment_section(7, 301, 401)

        self.assertTrue(ok)
        self.assertIn("already assigned", message)
        self.assertIsNone(
            self.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='program_chair_section_audit'"
            ).fetchone()
        )

    def test_section_update_is_locked_after_student_approval_is_sent(self):
        from BE_StudentSubjectApproval import _ensure_subject_approval_tables
        _ensure_subject_approval_tables(self.connection.cursor())
        self.connection.execute("""
            INSERT INTO enrollment_subject_approvals
                (enrollment_id, status, sent_by)
            VALUES (301, 'Pending', 7)
        """)
        self.connection.commit()

        ok, message = update_enrollment_section(7, 301, 401)

        self.assertFalse(ok)
        self.assertIn("sent for student approval", message)

    def test_section_update_rejects_section_outside_current_program_period(self):
        ok, message = update_enrollment_section(7, 301, 999)

        self.assertFalse(ok)
        self.assertIn("does not belong", message)

    def test_section_update_changes_existing_assignment_and_records_old_section(self):
        self.connection.execute("""
            INSERT INTO program_sections
                (section_id, program_id, academic_period_id, year_level, section_name)
            VALUES (403, 1, 3, 'First Year', '1-2')
        """)
        self.connection.execute("""
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
            VALUES (401, 101, 3)
        """)
        self.connection.commit()

        ok, message = update_enrollment_section(7, 301, 403, "Approved section move")

        self.assertTrue(ok, message)
        self.assertEqual(
            self.connection.execute("""
                SELECT section_id FROM student_section_assignments
                WHERE student_record_id=101 AND academic_period_id=3
            """).fetchone(),
            (403,),
        )
        self.assertEqual(
            self.connection.execute("""
                SELECT old_section_id, old_section_name, new_section_id,
                       new_section_name, reason
                FROM program_chair_section_audit
            """).fetchone(),
            (401, "1-1", 403, "1-2", "Approved section move"),
        )


    def test_section_options_reports_database_error(self):
        broken = sqlite3.connect(":memory:")
        with patch("BE_ProgramChairRecords.connect_db", return_value=broken), \
             patch("BE_StudentSubjectApproval._ensure_subject_approval_tables"):
            ok, message = get_enrollment_section_options(7, 301)
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_section_update_rejects_missing_chair_and_handles_sql_errors(self):
        ok, message = update_enrollment_section(999, 301, 401)
        self.assertFalse(ok)
        self.assertIn("Program Chair account not found", message)

        self.connection.execute("""
            CREATE TRIGGER reject_section_change
            BEFORE INSERT ON student_section_assignments
            BEGIN
                SELECT RAISE(ABORT, 'simulated section assignment conflict');
            END
        """)
        self.connection.commit()
        ok, message = update_enrollment_section(7, 301, 401)
        self.assertFalse(ok)
        self.assertIn("assignment already exists", message)

        self.connection.execute("DROP TRIGGER reject_section_change")
        self.connection.commit()
        self.connection.execute("DROP TABLE program_sections")
        self.connection.commit()
        ok, message = update_enrollment_section(7, 301, 401)
        self.assertFalse(ok)
        self.assertIn("Database error", message)

    def test_enrollment_record_rejects_missing_chair_enrollment_and_invalid_section(self):
        from BE_ProgramChairRecords import update_enrollment_record

        ok, message = update_enrollment_record(999, 301, [100], 401)
        self.assertFalse(ok)
        self.assertIn("Program Chair account not found", message)

        ok, message = update_enrollment_record(7, 999, [100], 401)
        self.assertFalse(ok)
        self.assertIn("not in your assigned program", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
