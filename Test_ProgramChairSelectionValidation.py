"""Validation and preview-warning tests for Program Chair subject selection."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_ProgramChair as chair


class ProgramChairSelectionValidationTests(unittest.TestCase):
    def setUp(self):
        self.curriculum = [
            {
                "curriculum_subject_id": 11,
                "subject_code": "CPE101",
                "subject_title": "Introduction to CpE",
                "units": 3,
                "year_level": "1st Year",
                "semester": "Second Semester",
                "prerequisite_status": [],
            },
            {
                "curriculum_subject_id": 12,
                "subject_code": "MATH101",
                "subject_title": "College Algebra",
                "units": 4,
                "year_level": "1st Year",
                "semester": "First Semester",
                "prerequisite_status": [],
            },
        ]
        self.db_uri = f"file:pc_selection_validation_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT
            );
            CREATE TABLE program_chairs (user_id INTEGER, program_id INTEGER);
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, program TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY, semester TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER, curriculum_subject_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_subject_id INTEGER, final_grade TEXT,
                is_released INTEGER DEFAULT 0
            );
            INSERT INTO users VALUES (7, 'Program Chair', 'Active');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (101, 'BSCpE');
            INSERT INTO academic_periods VALUES (3, 'First Semester');
            INSERT INTO enrollment_requests VALUES
                (501, 101, 3, 'Program Chair Verified');
        """)
        self.anchor.commit()

        self.connection_patcher = patch(
            "BE_ProgramChair.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.ensure_patcher = patch("BE_ProgramChair._ensure_request_tables")
        self.connection_patcher.start()
        self.ensure_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.addCleanup(self.ensure_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def test_subject_selection_rejects_empty_invalid_and_duplicate_ids(self):
        with patch.object(chair, "get_curriculum_with_prerequisites") as lookup:
            ok, message = chair.prepare_subject_selection(7, 101, [])
            self.assertFalse(ok)
            self.assertIn("at least one", message)
            lookup.assert_not_called()

            for invalid in (["abc"], [None]):
                ok, message = chair.prepare_subject_selection(7, 101, invalid)
                self.assertFalse(ok)
                self.assertIn("Invalid subject selection", message)

            ok, message = chair.prepare_subject_selection(7, 101, [11, "11"])
            self.assertFalse(ok)
            self.assertIn("Duplicate", message)
            lookup.assert_not_called()

    def test_subject_selection_propagates_access_failure_and_rejects_foreign_subject(self):
        with patch.object(
            chair, "get_curriculum_with_prerequisites",
            return_value=(False, "Access denied."),
        ):
            ok, message = chair.prepare_subject_selection(7, 101, [11])
        self.assertFalse(ok)
        self.assertEqual(message, "Access denied.")

        with patch.object(
            chair, "get_curriculum_with_prerequisites",
            return_value=(True, self.curriculum),
        ):
            ok, message = chair.prepare_subject_selection(7, 101, [999])
        self.assertFalse(ok)
        self.assertIn("does not belong", message)

    def test_subject_selection_returns_selected_subjects_and_total_units(self):
        with patch.object(
            chair, "get_curriculum_with_prerequisites",
            return_value=(True, self.curriculum),
        ):
            ok, result = chair.prepare_subject_selection(7, 101, ["11", 12])
        self.assertTrue(ok)
        self.assertEqual(
            [item["subject_code"] for item in result["selected_subjects"]],
            ["CPE101", "MATH101"],
        )
        self.assertEqual(result["total_units"], 7)

    def _preview(self, **patches):
        selected = [self.curriculum[0]]
        defaults = {
            "prepare_subject_selection": (True, {
                "selected_subjects": selected,
                "total_units": 3,
            }),
            "get_curriculum_with_prerequisites": (True, self.curriculum),
        }
        defaults.update(patches)
        with patch.object(
            chair, "prepare_subject_selection", return_value=defaults["prepare_subject_selection"]
        ), patch.object(
            chair, "get_curriculum_with_prerequisites",
            return_value=defaults["get_curriculum_with_prerequisites"],
        ), patch(
            "BE_ProgramChairRules._previously_passed_subject_violations",
            return_value=["CPE101 was already passed"],
        ), patch(
            "BE_ProgramChairRules._subject_rule_violations",
            return_value=["MATH101 prerequisite not satisfied"],
        ):
            return chair.get_student_enrollment_warnings(7, 101, 3, [11])

    def test_preview_rejects_missing_chair_assignment_and_wrong_program(self):
        self.anchor.execute("DELETE FROM program_chairs")
        self.anchor.commit()
        ok, message = self._preview()
        self.assertFalse(ok)
        self.assertIn("not found", message)

        self.anchor.execute("INSERT INTO program_chairs VALUES (7, 1)")
        self.anchor.execute("UPDATE students SET program='BSECE' WHERE student_record_id=101")
        self.anchor.commit()
        ok, message = self._preview()
        self.assertFalse(ok)
        self.assertIn("assigned program", message)

    def test_preview_rejects_missing_period_and_unverified_request(self):
        self.anchor.execute("DELETE FROM academic_periods")
        self.anchor.commit()
        ok, message = self._preview()
        self.assertFalse(ok)
        self.assertIn("Academic period not found", message)

        self.anchor.execute("INSERT INTO academic_periods VALUES (3, 'First Semester')")
        self.anchor.execute("UPDATE enrollment_requests SET status='Pending Grades'")
        self.anchor.commit()
        ok, message = self._preview()
        self.assertFalse(ok)
        self.assertIn("has not been verified", message)

    def test_preview_rejects_existing_enrollment(self):
        self.anchor.execute(
            "INSERT INTO enrollments VALUES (301, 101, 3, 'For Assessment')"
        )
        self.anchor.commit()
        ok, message = self._preview()
        self.assertFalse(ok)
        self.assertIn("already has an enrollment", message)

    def test_preview_returns_sorted_distinct_semester_grade_and_rule_warnings(self):
        ok, warnings = self._preview()
        self.assertTrue(ok, warnings)
        self.assertEqual(len(warnings), 3)
        self.assertEqual(warnings, sorted(set(warnings)))
        self.assertTrue(any("Different semester" in item for item in warnings))
        self.assertTrue(any("Previously passed subject" in item for item in warnings))
        self.assertTrue(any("Prerequisite/corequisite warning" in item for item in warnings))

    def test_preview_returns_database_error_for_missing_schema(self):
        self.anchor.execute("DROP TABLE academic_periods")
        self.anchor.commit()
        ok, message = self._preview()
        self.assertFalse(ok)
        self.assertIn("Database error", message)


    def test_preview_propagates_subject_and_curriculum_failures(self):
        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(False, "Subject selection failed."),
        ):
            ok, message = chair.get_student_enrollment_warnings(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertEqual(message, "Subject selection failed.")

        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(True, {"selected_subjects": [self.curriculum[0]], "total_units": 3}),
        ), patch.object(
            chair, "get_curriculum_with_prerequisites",
            return_value=(False, "Curriculum unavailable."),
        ):
            ok, message = chair.get_student_enrollment_warnings(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertEqual(message, "Curriculum unavailable.")

    def test_save_student_enrollment_propagates_selection_and_curriculum_failures(self):
        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(False, "Selection invalid."),
        ):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertEqual(message, "Selection invalid.")

        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(True, {"selected_subjects": [self.curriculum[0]], "total_units": 3}),
        ), patch.object(
            chair, "get_curriculum_with_prerequisites",
            return_value=(False, "Curriculum failed."),
        ):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertEqual(message, "Curriculum failed.")

    def test_save_student_enrollment_rejects_missing_chair_wrong_program_and_period(self):
        self.anchor.execute("DELETE FROM program_chairs")
        self.anchor.commit()
        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(True, {"selected_subjects": [self.curriculum[0]], "total_units": 3}),
        ):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("Program Chair or student not found", message)

        self.anchor.execute("INSERT INTO program_chairs VALUES (7, 1)")
        self.anchor.execute("UPDATE students SET program='BSECE' WHERE student_record_id=101")
        self.anchor.commit()
        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(True, {"selected_subjects": [self.curriculum[0]], "total_units": 3}),
        ):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("does not belong", message)

        self.anchor.execute("UPDATE students SET program='BSCpE' WHERE student_record_id=101")
        self.anchor.execute("DELETE FROM academic_periods")
        self.anchor.commit()
        with patch.object(
            chair, "prepare_subject_selection",
            return_value=(True, {"selected_subjects": [self.curriculum[0]], "total_units": 3}),
        ):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("Academic period not found", message)

    def test_save_student_enrollment_requires_verified_request_and_prevents_duplicates(self):
        prepared = {"selected_subjects": [self.curriculum[0]], "total_units": 3}
        self.anchor.execute("UPDATE enrollment_requests SET status='Pending Grades'")
        self.anchor.commit()
        with patch.object(chair, "prepare_subject_selection", return_value=(True, prepared)):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("history has not yet been verified", message)

        self.anchor.execute("UPDATE enrollment_requests SET status='Program Chair Verified'")
        self.anchor.execute("INSERT INTO enrollments VALUES (301, 101, 3, 'For Assessment')")
        self.anchor.commit()
        with patch.object(chair, "prepare_subject_selection", return_value=(True, prepared)):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("already has an enrollment", message)

        self.anchor.execute("DELETE FROM enrollments")
        self.anchor.execute("""
            INSERT INTO student_subjects(
                student_record_id, curriculum_subject_id, academic_period_id, status
            ) VALUES (101, 11, 3, 'For Assessment')
        """)
        self.anchor.commit()
        with patch.object(chair, "prepare_subject_selection", return_value=(True, prepared)):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("already assigned", message)

    def test_save_student_enrollment_handles_request_race_and_database_error(self):
        prepared = {"selected_subjects": [self.curriculum[0]], "total_units": 3}
        with patch.object(chair, "prepare_subject_selection", return_value=(True, prepared)), \
             patch.object(chair, "get_curriculum_with_prerequisites", return_value=(True, self.curriculum)):
            self.anchor.execute("""
                CREATE TRIGGER ignore_verified_request_update
                BEFORE UPDATE OF status ON enrollment_requests
                WHEN NEW.status='Subjects Assigned'
                BEGIN SELECT RAISE(IGNORE); END
            """)
            self.anchor.commit()
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("changed during assignment", message)

        self.anchor.execute("DROP TRIGGER ignore_verified_request_update")
        self.anchor.execute("DELETE FROM enrollments")
        self.anchor.execute("DELETE FROM student_subjects")
        self.anchor.execute("""
            CREATE TRIGGER fail_student_subject_insert
            BEFORE INSERT ON student_subjects
            BEGIN SELECT no_such_test_function(); END
        """)
        self.anchor.commit()
        with patch.object(chair, "prepare_subject_selection", return_value=(True, prepared)), \
             patch.object(chair, "get_curriculum_with_prerequisites", return_value=(True, self.curriculum)):
            ok, message = chair.save_student_enrollment(7, 101, 3, [11])
        self.assertFalse(ok)
        self.assertIn("Database error", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
