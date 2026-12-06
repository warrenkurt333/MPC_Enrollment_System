import json
import sqlite3
import unittest
from unittest.mock import patch

from BE_ProgramChairRecords import update_enrollment_record


class ProgramChairEnrollmentEditTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:pc_enrollment_edit_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, role TEXT NOT NULL, account_status TEXT NOT NULL DEFAULT 'Active');
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL, program_id INTEGER NOT NULL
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
                status TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY, semester TEXT NOT NULL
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
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT DEFAULT 'For Assessment'
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT DEFAULT 'Draft'
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER DEFAULT 0
            );

            INSERT INTO users(user_id, role) VALUES (7, 'Program Chair');
            INSERT INTO users(user_id, role) VALUES (8, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 8, 'BSCpE', '1st Year');
            INSERT INTO enrollments VALUES (301, 101, 3, 'For Assessment');
            INSERT INTO academic_periods VALUES (3, 'First Semester');
            INSERT INTO program_sections VALUES
                (401, 1, 3, 'First Year', '1-1'),
                (402, 1, 3, 'First Year', '1-2'),
                (403, 1, 3, 'Second Year', '2-1');
            INSERT INTO student_section_assignments
                (section_id, student_record_id, academic_period_id)
                VALUES (401, 101, 3);
            INSERT INTO student_subjects
                (student_record_id, curriculum_subject_id, academic_period_id, status)
                VALUES (101, 100, 3, 'For Assessment');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        self.db_patcher = patch(
            "BE_ProgramChairRecords.connect_db",
            side_effect=open_test_connection
        )
        self.db_patcher.start()
        self.addCleanup(self.db_patcher.stop)

        self.curriculum = [
            {
                "curriculum_subject_id": 100,
                "subject_code": "OLD101",
                "subject_title": "Old Subject",
                "units": 3,
                "year_level": "First Year",
                "semester": "First Semester",
                "prerequisite_status": [],
                "corequisite": "",
            },
            {
                "curriculum_subject_id": 101,
                "subject_code": "NEW101",
                "subject_title": "New Subject",
                "units": 3,
                "year_level": "First Year",
                "semester": "First Semester",
                "prerequisite_status": [],
                "corequisite": "",
            },
        ]

        self.prepare_patcher = patch(
            "BE_ProgramChair.prepare_subject_selection",
            side_effect=self.prepare_subject_selection
        )
        self.prepare_patcher.start()
        self.addCleanup(self.prepare_patcher.stop)

        self.curriculum_patcher = patch(
            "BE_ProgramChair.get_curriculum_with_prerequisites",
            return_value=(True, self.curriculum)
        )
        self.curriculum_patcher.start()
        self.addCleanup(self.curriculum_patcher.stop)

    def prepare_subject_selection(self, chair_id, student_id, subject_ids):
        selected = [
            item for item in self.curriculum
            if item["curriculum_subject_id"] in subject_ids
        ]
        return True, {
            "selected_subjects": selected,
            "total_units": sum(item["units"] for item in selected),
        }

    def tearDown(self):
        self.connection.close()

    def test_updates_subjects_and_section_together(self):
        ok, result = update_enrollment_record(7, 301, [101], 402, "Roster correction")
        self.assertTrue(ok, result)
        self.assertEqual(result["added_count"], 1)
        self.assertEqual(result["removed_count"], 1)
        self.assertEqual(result["section_name"], "1-2")

        subjects = self.connection.execute("""
            SELECT curriculum_subject_id FROM student_subjects
            WHERE student_record_id = 101 AND academic_period_id = 3
        """).fetchall()
        self.assertEqual(subjects, [(101,)])
        section = self.connection.execute("""
            SELECT section_id FROM student_section_assignments
            WHERE student_record_id = 101 AND academic_period_id = 3
        """).fetchone()
        self.assertEqual(section, (402,))

        audit = self.connection.execute("""
            SELECT subject_ids FROM program_chair_assignment_audit
        """).fetchone()
        self.assertEqual(
            json.loads(audit[0]),
            {"added": [101], "removed": [100]}
        )

    def test_can_remove_section_assignment(self):
        ok, result = update_enrollment_record(7, 301, [100], None, "Section removed")
        self.assertTrue(ok, result)
        self.assertIsNone(self.connection.execute("""
            SELECT section_id FROM student_section_assignments
            WHERE student_record_id = 101 AND academic_period_id = 3
        """).fetchone())
        audit = self.connection.execute("""
            SELECT new_section_id, new_section_name
            FROM program_chair_section_audit
        """).fetchone()
        self.assertEqual(audit, (0, "Not Assigned"))

    def test_rejects_enrolled_record_without_changing_data(self):
        self.connection.execute(
            "UPDATE enrollments SET status = 'Enrolled' WHERE enrollment_id = 301"
        )
        self.connection.commit()
        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("For Assessment", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT curriculum_subject_id FROM student_subjects"
            ).fetchall(),
            [(100,)]
        )

    def test_rejects_section_for_different_year_level(self):
        ok, message = update_enrollment_record(7, 301, [100], 403)
        self.assertFalse(ok)
        self.assertIn("year level", message.lower())
        self.assertEqual(
            self.connection.execute(
                "SELECT section_id FROM student_section_assignments"
            ).fetchone(),
            (401,)
        )

    def test_prerequisite_violation_cannot_be_overridden_with_reason(self):
        self.curriculum[1]["prerequisite_status"] = [{
            "prerequisite": "OLD101",
            "satisfied": False,
        }]
        ok, message = update_enrollment_record(
            7, 301, [101], 401, "Approved exception"
        )
        self.assertFalse(ok)
        self.assertIn("prerequisite", message.lower())
        self.assertIn("blocked", message.lower())
        self.assertEqual(
            self.connection.execute(
                "SELECT curriculum_subject_id FROM student_subjects"
            ).fetchall(),
            [(100,)]
        )

    def test_corequisite_violation_cannot_be_overridden_with_reason(self):
        self.curriculum[1]["corequisite"] = "OLD101"
        ok, message = update_enrollment_record(
            7, 301, [101], 401, "Approved exception"
        )
        self.assertFalse(ok)
        self.assertIn("corequisite", message.lower())
        self.assertIn("blocked", message.lower())
        self.assertEqual(
            self.connection.execute(
                "SELECT curriculum_subject_id FROM student_subjects"
            ).fetchall(),
            [(100,)]
        )

    def test_selected_corequisite_is_allowed_concurrently(self):
        self.curriculum[1]["corequisite"] = "OLD101"
        # The old subject is already assigned in this period, so the
        # required corequisite is present in the student's selected set.
        ok, result = update_enrollment_record(
            7, 301, [100, 101], 401, "Keep required corequisite"
        )
        self.assertTrue(ok, result)


    def test_edit_rejects_empty_duplicate_and_non_numeric_selections(self):
        for selected in ([], [100, 100], ["not-an-id"]):
            with self.subTest(selected=selected):
                ok, message = update_enrollment_record(7, 301, selected, 401)
                self.assertFalse(ok)
                self.assertTrue(message)

    def test_edit_rejects_enrollment_already_sent_for_student_approval(self):
        self.connection.execute("""
            CREATE TABLE enrollment_subject_approvals (
                approval_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER,
                status TEXT
            )
        """)
        self.connection.execute(
            "INSERT INTO enrollment_subject_approvals VALUES (1, 301, 'Pending')"
        )
        self.connection.commit()

        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("sent for student approval", message)

    def test_edit_rejects_existing_eaf_assessment(self):
        self.connection.execute(
            "INSERT INTO enrollment_assessments VALUES (1, 301, 'Draft')"
        )
        self.connection.commit()

        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("EAF assessment already exists", message)

    def test_edit_requires_existing_subjects_and_section_assignment(self):
        self.connection.execute("DELETE FROM student_subjects")
        self.connection.commit()
        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("Assign at least one subject", message)

        self.connection.execute(
            "INSERT INTO student_subjects(student_record_id, curriculum_subject_id, academic_period_id, status) "
            "VALUES (101, 100, 3, 'For Assessment')"
        )
        self.connection.execute("DELETE FROM student_section_assignments")
        self.connection.commit()
        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("Assign the student to a section", message)

    def test_edit_locks_subject_changes_when_grade_history_exists(self):
        self.connection.execute("""
            INSERT INTO grades(grade_id, student_subject_id, final_grade, is_released)
            VALUES (1, 1, '2.00', 1)
        """)
        self.connection.commit()

        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("grade records", message)

    def test_edit_requires_reason_for_year_or_semester_warnings(self):
        self.curriculum[1]["semester"] = "Second Semester"
        ok, message = update_enrollment_record(7, 301, [101], 401)
        self.assertFalse(ok)
        self.assertIn("Enter a reason", message)

    def test_edit_rejects_readding_a_dropped_subject(self):
        self.connection.execute("""
            INSERT INTO student_subjects(
                student_record_id, curriculum_subject_id, academic_period_id, status
            ) VALUES (101, 101, 3, 'DROP')
        """)
        self.connection.commit()

        ok, message = update_enrollment_record(7, 301, [101], 401)
        self.assertFalse(ok)
        self.assertIn("previously marked DROP", message)

    def test_edit_rejects_readding_a_previously_passed_subject(self):
        self.connection.execute("""
            INSERT INTO student_subjects(
                student_record_id, curriculum_subject_id, academic_period_id, status
            ) VALUES (101, 101, 2, 'Enrolled')
        """)
        self.connection.execute("""
            INSERT INTO grades(grade_id, student_subject_id, final_grade, is_released)
            VALUES (1, 2, '2.00', 1)
        """)
        self.connection.commit()

        ok, message = update_enrollment_record(7, 301, [101], 401)
        self.assertFalse(ok)
        self.assertIn("released passing grade", message)


    def test_edit_propagates_subject_selection_and_curriculum_failures(self):
        with patch(
            "BE_ProgramChair.prepare_subject_selection",
            return_value=(False, "Selection was rejected."),
        ):
            ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertEqual(message, "Selection was rejected.")

        with patch(
            "BE_ProgramChair.get_curriculum_with_prerequisites",
            return_value=(False, "Curriculum is unavailable."),
        ):
            ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertEqual(message, "Curriculum is unavailable.")

    def test_edit_rejects_section_outside_program_and_year_warning_without_reason(self):
        ok, message = update_enrollment_record(7, 301, [101], 999)
        self.assertFalse(ok)
        self.assertIn("does not belong", message)

        mismatched = [dict(self.curriculum[1], year_level="2nd Year")]
        with patch(
            "BE_ProgramChair.prepare_subject_selection",
            return_value=(True, {"selected_subjects": mismatched, "total_units": 3}),
        ):
            ok, message = update_enrollment_record(7, 301, [101], 401)
        self.assertFalse(ok)
        self.assertIn("Enter a reason", message)

    def test_edit_rolls_back_integrity_and_database_errors(self):
        self.connection.execute("""
            CREATE TRIGGER reject_subject_delete
            BEFORE DELETE ON student_subjects
            BEGIN
                SELECT RAISE(ABORT, 'simulated assignment conflict');
            END
        """)
        self.connection.commit()
        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("Unable to update enrollment record", message)

        self.connection.execute("DROP TRIGGER reject_subject_delete")
        self.connection.execute("""
            CREATE TRIGGER fail_subject_delete
            BEFORE DELETE ON student_subjects
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        ok, message = update_enrollment_record(7, 301, [101], 402)
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_edit_creates_section_assignment_when_none_exists(self):
        self.connection.execute("DELETE FROM student_section_assignments")
        self.connection.commit()

        ok, result = update_enrollment_record(
            7, 301, [101], 402, "Assign section during enrollment edit"
        )

        self.assertTrue(ok, result)
        self.assertEqual(
            self.connection.execute("""
                SELECT section_id FROM student_section_assignments
                WHERE student_record_id=101 AND academic_period_id=3
            """).fetchone(),
            (402,),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
