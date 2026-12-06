"""Focused regression tests for individual grade release and released-grade correction."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_Grades as grades


class IndividualGradeWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:individual_grade_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active',
                full_name TEXT NOT NULL DEFAULT 'Test Registrar'
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_subject_id INTEGER NOT NULL UNIQUE,
                final_grade TEXT NOT NULL,
                is_released INTEGER NOT NULL DEFAULT 0,
                encoded_by INTEGER,
                encoded_at TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Registrar');
            INSERT INTO student_subjects VALUES (100, 10, 3, 'Enrolled');
            INSERT INTO enrollment_requests VALUES (300, 10, 3, 'Grades Encoded');
            INSERT INTO enrollments VALUES (400, 10, 3, 'Enrolled');
        """)
        self.anchor.commit()

        def connect_test_db():
            return sqlite3.connect(self.db_uri, uri=True)

        self.connect_patch = patch.object(
            grades, "connect_db", side_effect=connect_test_db
        )
        self.connect_patch.start()
        self.addCleanup(self.connect_patch.stop)

        for target, value in [
            ("BE_Grades.set_audit_actor", None),
            ("BE_Grades._validate_registrar", True),
            ("BE_Grades.registrar_can_access_student", (True, "")),
            ("BE_Grades._has_eligible_enrollment_request_for_subject", True),
        ]:
            mocked = patch(target, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def tearDown(self):
        self.anchor.close()

    def rows(self):
        return self.anchor.execute(
            "SELECT final_grade, is_released, encoded_by "
            "FROM grades WHERE student_subject_id = 100"
        ).fetchall()

    def test_individual_release_inserts_new_grade_as_released(self):
        ok, message = grades.save_and_release_student_subject_grade(
            100, "2.50", 7
        )
        self.assertTrue(ok, message)
        self.assertEqual(self.rows(), [("2.50", 1, 7)])

    def test_individual_release_updates_existing_unreleased_grade(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released)
            VALUES (100, 'INC', 0)
        """)
        self.anchor.commit()

        ok, message = grades.save_and_release_student_subject_grade(
            100, "3.00", 7
        )
        self.assertTrue(ok, message)
        self.assertEqual(self.rows(), [("3.00", 1, 7)])

    def test_individual_release_rejects_invalid_grade_without_saving(self):
        ok, message = grades.save_and_release_student_subject_grade(
            100, "2.10", 7
        )
        self.assertFalse(ok)
        self.assertIn("Invalid grade", message)
        self.assertEqual(self.rows(), [])

    def test_individual_release_rejects_already_released_grade(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released)
            VALUES (100, '2.50', 1)
        """)
        self.anchor.commit()

        ok, message = grades.save_and_release_student_subject_grade(
            100, "3.00", 7
        )
        self.assertFalse(ok)
        self.assertIn("already released", message)
        self.assertEqual(self.rows(), [("2.50", 1, None)])

    def test_individual_release_rejects_inactive_or_unauthorized_registrar(self):
        with patch("BE_Grades._validate_registrar", return_value=False):
            ok, message = grades.save_and_release_student_subject_grade(
                100, "2.50", 7
            )
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)
        self.assertEqual(self.rows(), [])

    def test_individual_release_rejects_subject_outside_registrar_scope(self):
        with patch(
            "BE_Grades.registrar_can_access_student",
            return_value=(False, "Student is outside your assigned scope.")
        ):
            ok, message = grades.save_and_release_student_subject_grade(
                100, "2.50", 7
            )
        self.assertFalse(ok)
        self.assertIn("outside your assigned scope", message)
        self.assertEqual(self.rows(), [])

    def test_individual_release_rejects_subject_without_verified_request(self):
        with patch(
            "BE_Grades._has_eligible_enrollment_request_for_subject",
            return_value=False
        ):
            ok, message = grades.save_and_release_student_subject_grade(
                100, "2.50", 7
            )
        self.assertFalse(ok)
        self.assertIn("verified enrollment request", message)
        self.assertEqual(self.rows(), [])

    def test_released_grade_correction_updates_grade_and_records_history(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released, encoded_by)
            VALUES (100, '2.50', 1, 7)
        """)
        self.anchor.commit()

        ok, message = grades.correct_released_student_subject_grade(
            100, "2.00", 7, "Corrected after transcript verification"
        )
        self.assertTrue(ok, message)
        self.assertEqual(self.rows(), [("2.00", 1, 7)])
        history = self.anchor.execute("""
            SELECT previous_grade, corrected_grade, correction_reason, changed_by
            FROM grade_correction_history WHERE student_subject_id = 100
        """).fetchall()
        self.assertEqual(
            history,
            [("2.50", "2.00", "Corrected after transcript verification", 7)]
        )

    def test_released_grade_correction_requires_reason(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released)
            VALUES (100, '2.50', 1)
        """)
        self.anchor.commit()

        ok, message = grades.correct_released_student_subject_grade(
            100, "2.00", 7, "   "
        )
        self.assertFalse(ok)
        self.assertIn("provide a reason", message)
        self.assertEqual(self.rows(), [("2.50", 1, None)])

    def test_released_grade_of_5_is_final_and_cannot_be_corrected(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released)
            VALUES (100, '5.00', 1)
        """)
        self.anchor.commit()

        ok, message = grades.correct_released_student_subject_grade(
            100, "3.00", 7, "Correction reason"
        )
        self.assertFalse(ok)
        self.assertIn("5.00 is final", message)
        self.assertEqual(self.rows(), [("5.00", 1, None)])
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM grade_correction_history").fetchone()[0],
            0
        )

    def test_released_grade_correction_rejects_same_grade(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released)
            VALUES (100, '2.50', 1)
        """)
        self.anchor.commit()

        ok, message = grades.correct_released_student_subject_grade(
            100, "2.50", 7, "Correction reason"
        )
        self.assertFalse(ok)
        self.assertIn("same as the current grade", message)
        self.assertEqual(self.rows(), [("2.50", 1, None)])
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM grade_correction_history").fetchone()[0],
            0
        )

    def test_unreleased_grade_cannot_use_correction_workflow(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released)
            VALUES (100, '2.50', 0)
        """)
        self.anchor.commit()

        ok, message = grades.correct_released_student_subject_grade(
            100, "2.00", 7, "Correction reason"
        )
        self.assertFalse(ok)
        self.assertIn("already released grade", message)
        self.assertEqual(self.rows(), [("2.50", 0, None)])
        self.assertEqual(
            self.anchor.execute("SELECT COUNT(*) FROM grade_correction_history").fetchone()[0],
            0
        )


    def test_individual_release_handles_zero_rowcount_and_database_exception(self):
        self.anchor.execute("""
            CREATE TRIGGER ignore_individual_grade_insert
            BEFORE INSERT ON grades
            BEGIN SELECT RAISE(IGNORE); END
        """)
        self.anchor.commit()
        ok, message = grades.save_and_release_student_subject_grade(100, "2.50", 7)
        self.assertFalse(ok)
        self.assertIn("grade was not saved and released", message)

        self.anchor.execute("DROP TRIGGER ignore_individual_grade_insert")
        self.anchor.execute("""
            CREATE TRIGGER fail_individual_grade_insert
            BEFORE INSERT ON grades
            BEGIN SELECT no_such_test_function(); END
        """)
        self.anchor.commit()
        ok, message = grades.save_and_release_student_subject_grade(100, "2.50", 7)
        self.assertFalse(ok)
        self.assertIn("no such function", message)

    def test_released_grade_correction_rejects_invalid_role_scope_and_subject(self):
        ok, message = grades.correct_released_student_subject_grade(
            100, "2.10", 7, "Reason"
        )
        self.assertFalse(ok)
        self.assertIn("Invalid grade", message)

        with patch("BE_Grades._validate_registrar", return_value=False):
            ok, message = grades.correct_released_student_subject_grade(
                100, "2.00", 7, "Reason"
            )
        self.assertFalse(ok)
        self.assertIn("Only Registrar or Admin", message)

        with patch("BE_Grades.registrar_can_access_student", return_value=(False, "Out of scope")):
            ok, message = grades.correct_released_student_subject_grade(
                100, "2.00", 7, "Reason"
            )
        self.assertFalse(ok)
        self.assertEqual(message, "Out of scope")

        with patch("BE_Grades._has_eligible_enrollment_request_for_subject", return_value=False):
            ok, message = grades.correct_released_student_subject_grade(
                100, "2.00", 7, "Reason"
            )
        self.assertFalse(ok)
        self.assertIn("verified enrollment request", message)

        self.anchor.execute("DELETE FROM student_subjects WHERE student_subject_id=100")
        self.anchor.commit()
        ok, message = grades.correct_released_student_subject_grade(
            100, "2.00", 7, "Reason"
        )
        self.assertFalse(ok)
        self.assertIn("Student subject record not found", message)

    def test_released_grade_correction_handles_zero_rowcount_and_database_exception(self):
        self.anchor.execute("""
            INSERT INTO grades(student_subject_id, final_grade, is_released, encoded_by)
            VALUES (100, '2.50', 1, 7)
        """)
        self.anchor.execute("""
            CREATE TRIGGER ignore_released_grade_correction
            BEFORE UPDATE OF final_grade ON grades
            BEGIN SELECT RAISE(IGNORE); END
        """)
        self.anchor.commit()
        ok, message = grades.correct_released_student_subject_grade(
            100, "2.00", 7, "Verified transcript"
        )
        self.assertFalse(ok)
        self.assertIn("could not be completed", message)

        self.anchor.execute("DROP TRIGGER ignore_released_grade_correction")
        self.anchor.execute("""
            CREATE TRIGGER fail_released_grade_correction
            BEFORE UPDATE OF final_grade ON grades
            BEGIN SELECT no_such_test_function(); END
        """)
        self.anchor.commit()
        ok, message = grades.correct_released_student_subject_grade(
            100, "2.00", 7, "Verified transcript"
        )
        self.assertFalse(ok)
        self.assertIn("no such function", message)


if __name__ == "__main__":
    unittest.main()
