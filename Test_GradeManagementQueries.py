"""Tests for grade-management helper, subject assignment, and Registrar read queries."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_Grades as grades


class GradeManagementQueryTests(unittest.TestCase):
    def setUp(self):
        self.uri = f"file:grade_queries_{id(self)}?mode=memory&cache=shared"
        self.db = sqlite3.connect(self.uri, uri=True)
        self.db.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT,
                full_name TEXT
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, user_id INTEGER,
                student_id TEXT, program TEXT, year_level TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY, program_code TEXT
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY, subject_code TEXT,
                subject_title TEXT, units REAL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY, program_id INTEGER,
                subject_id INTEGER, year_level TEXT, semester TEXT,
                display_order INTEGER, prerequisite TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                curriculum_subject_id INTEGER, academic_period_id INTEGER,
                instructor_name TEXT, status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY, student_subject_id INTEGER,
                final_grade TEXT, is_released INTEGER,
                encoded_by INTEGER, encoded_at TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY, enrollment_id INTEGER, status TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY, school_year TEXT, semester TEXT
            );
            INSERT INTO users VALUES
                (7, 'Registrar', 'Active', 'Registrar One'),
                (8, 'Admin', 'Active', 'Admin One'),
                (9, 'Registrar', 'Inactive', 'Inactive Registrar'),
                (10, 'Student', 'Active', 'Student One');
            INSERT INTO students VALUES (10, 10, '2024-0001', 'BSCpE', '1st Year');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES
                (1, 'CPE101', 'Computing', 3),
                (2, 'CPE102', 'Programming', 3);
            INSERT INTO curriculum_subjects VALUES
                (101, 1, 1, '1st Year', 'First Semester', 1, NULL),
                (102, 1, 2, '1st Year', 'First Semester', 2, NULL);
            INSERT INTO student_subjects VALUES
                (100, 10, 101, 3, 'Instructor A', 'Enrolled'),
                (101, 10, 102, 3, 'Instructor B', 'DROP');
            INSERT INTO grades (grade_id, student_subject_id, final_grade, is_released)
            VALUES (1, 100, '2.50', 1);
            INSERT INTO enrollments VALUES (400, 10, 3, 'For Assessment');
            INSERT INTO enrollment_assessments VALUES (500, 400, 'Pending');
            INSERT INTO enrollment_requests VALUES (300, 10, 3, 'Grades Encoded');
            INSERT INTO academic_periods VALUES
                (1, '2024-2025', 'First Semester'),
                (2, '2025-2026', 'Second Semester');
        """)
        self.db.commit()

        def connect():
            return sqlite3.connect(self.uri, uri=True)

        p = patch.object(grades, "connect_db", side_effect=connect)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(grades, "set_audit_actor", return_value=None)
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(grades, "registrar_can_access_student", return_value=(True, ""))
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.db.close()

    def test_grade_and_prerequisite_normalization_helpers(self):
        self.assertTrue(grades._is_passing_grade("1.00"))
        self.assertTrue(grades._is_passing_grade("3.00"))
        for value in ("3.01", "5.00", "INC", "NaN", "Infinity", None, "abc"):
            self.assertFalse(grades._is_passing_grade(value))
        self.assertEqual(grades._normalize_prerequisite("CPE-101 / A"), "CPE101A")
        self.assertEqual(grades._get_year_number("2nd year"), 2)
        self.assertEqual(grades._get_year_number("unknown"), None)

    def test_get_student_subjects_returns_subjects_and_hides_drop_grade(self):
        rows = grades.get_student_subjects(10, 3, 7)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][2:4], ("CPE101", "Computing"))
        self.assertEqual(rows[0][-2:], ("2.50", 1))
        self.assertEqual(rows[1][-2:], (None, 0))

    def test_get_student_subjects_rejects_missing_period_or_scope(self):
        self.assertEqual(grades.get_student_subjects(10, None, 7), [])
        with patch("BE_Grades.registrar_can_access_student", return_value=(False, "Denied")):
            self.assertEqual(grades.get_student_subjects(10, 3, 7), [])

    def test_get_student_subjects_handles_query_error(self):
        self.db.execute("DROP TABLE subjects")
        self.db.commit()
        self.assertEqual(grades.get_student_subjects(10, 3, 7), [])

    def test_set_drop_rejects_wrong_role_and_missing_subject(self):
        ok, msg = grades.set_student_subject_drop(100, 10)
        self.assertFalse(ok)
        self.assertIn("authorized Registrar", msg)
        ok, msg = grades.set_student_subject_drop(999, 7)
        self.assertFalse(ok)
        self.assertIn("not found", msg)

    def test_set_drop_rejects_finalized_enrollment_and_released_grade(self):
        self.db.execute("UPDATE enrollments SET status='Enrolled'")
        self.db.commit()
        ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertIn("after the enrollment is finalized", msg)
        self.db.execute("UPDATE enrollments SET status='For Assessment'")
        self.db.execute("UPDATE grades SET is_released=1")
        self.db.commit()
        ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertIn("released grade", msg)

    def test_set_drop_marks_subject_and_rejects_duplicate_drop(self):
        self.db.execute("DELETE FROM grades")
        self.db.commit()
        ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertTrue(ok, msg)
        self.assertEqual(self.db.execute(
            "SELECT status FROM student_subjects WHERE student_subject_id=100"
        ).fetchone()[0], "DROP")
        ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertIn("already marked", msg)

    def test_set_drop_rejects_out_of_scope_student(self):
        with patch("BE_Grades.registrar_can_access_student", return_value=(False, "No access")):
            ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertEqual(msg, "No access")

    def test_assign_semester_subjects_adds_only_missing_curriculum_subjects(self):
        ok, msg = grades.assign_semester_subjects(10, 4, "1st Year", "First Semester")
        self.assertTrue(ok, msg)
        self.assertIn("2 subjects assigned successfully.", msg)
        rows = self.db.execute("""
            SELECT curriculum_subject_id, status FROM student_subjects
            WHERE academic_period_id=4 ORDER BY curriculum_subject_id
        """).fetchall()
        self.assertEqual(rows, [(101, "For Assessment"), (102, "For Assessment")])

    def test_assign_semester_subjects_handles_missing_student_and_curriculum(self):
        ok, msg = grades.assign_semester_subjects(999, 4, "1st Year", "First Semester")
        self.assertFalse(ok)
        self.assertIn("Student not found", msg)
        ok, msg = grades.assign_semester_subjects(10, 4, "4th Year", "Second Semester")
        self.assertFalse(ok)
        self.assertIn("No curriculum subjects", msg)

    def test_is_registrar_account_checks_active_registrar_and_admin(self):
        self.assertTrue(grades.is_registrar_account(7))
        self.assertTrue(grades.is_registrar_account(8))
        self.assertFalse(grades.is_registrar_account(9))
        self.assertFalse(grades.is_registrar_account(10))
        self.assertFalse(grades.is_registrar_account(999))

    def test_get_registrar_academic_periods_returns_newest_first(self):
        self.assertEqual(grades.get_registrar_academic_periods(), [
            (2, "2025-2026", "Second Semester"),
            (1, "2024-2025", "First Semester"),
        ])

    def test_get_registrar_students_requires_period_and_user(self):
        self.assertEqual(grades.get_registrar_students(registrar_user_id=7), [])
        self.assertEqual(grades.get_registrar_students(academic_period_id=3), [])

    def test_get_registrar_students_filters_search_and_authorized_scope(self):
        rows = grades.get_registrar_students(
            "2024", academic_period_id=3, registrar_user_id=7
        )
        self.assertEqual(rows, [(10, "2024-0001", "Student One", "BSCpE", "1st Year")])
        self.assertEqual(grades.get_registrar_students(
            "no-match", academic_period_id=3, registrar_user_id=7
        ), [])
        with patch("BE_Grades.registrar_can_access_student", return_value=(False, "Denied")):
            self.assertEqual(grades.get_registrar_students(
                academic_period_id=3, registrar_user_id=7
            ), [])

    def test_get_grade_correction_history_requires_user_scope_and_returns_history(self):
        self.assertEqual(grades.get_grade_correction_history(100), [])
        self.assertEqual(grades.get_grade_correction_history(999, 7), [])
        with patch("BE_Grades._ensure_grade_correction_table") as ensure:
            with patch("BE_Grades.registrar_can_access_student", return_value=(False, "Denied")):
                self.assertEqual(grades.get_grade_correction_history(100, 7), [])
            ensure.assert_called_once()

    def test_get_grade_correction_history_handles_database_error(self):
        self.db.execute("DROP TABLE student_subjects")
        self.db.commit()
        self.assertEqual(grades.get_grade_correction_history(100, 7), [])

    def test_academic_period_query_handles_missing_table(self):
        self.db.execute("DROP TABLE academic_periods")
        self.db.commit()
        self.assertEqual(grades.get_registrar_academic_periods(), [])


    def test_set_drop_handles_update_that_changes_no_rows(self):
        self.db.execute("DELETE FROM grades")
        self.db.execute("""
            CREATE TRIGGER ignore_drop_update
            BEFORE UPDATE ON student_subjects
            BEGIN
                SELECT RAISE(IGNORE);
            END;
        """)
        self.db.commit()
        ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertIn("status was not updated", msg)

    def test_set_drop_rolls_back_when_update_raises_database_error(self):
        self.db.execute("DELETE FROM grades")
        self.db.execute("""
            CREATE TRIGGER fail_drop_update
            BEFORE UPDATE ON student_subjects
            BEGIN
                SELECT RAISE(ABORT, 'forced drop failure');
            END;
        """)
        self.db.commit()
        ok, msg = grades.set_student_subject_drop(100, 7)
        self.assertFalse(ok)
        self.assertIn("forced drop failure", msg)
        self.assertEqual(self.db.execute(
            "SELECT status FROM student_subjects WHERE student_subject_id=100"
        ).fetchone()[0], "Enrolled")

    def test_assign_semester_subjects_rolls_back_on_insert_error(self):
        self.db.execute("""
            CREATE TRIGGER fail_subject_insert
            BEFORE INSERT ON student_subjects
            BEGIN
                SELECT RAISE(ABORT, 'forced assignment failure');
            END;
        """)
        self.db.commit()
        ok, msg = grades.assign_semester_subjects(
            10, 4, "1st Year", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("forced assignment failure", msg)
        self.assertEqual(self.db.execute(
            "SELECT COUNT(*) FROM student_subjects WHERE academic_period_id=4"
        ).fetchone()[0], 0)

    def test_prerequisite_matches_unique_subject_title(self):
        self.db.execute("""
            UPDATE curriculum_subjects
            SET prerequisite='Computing'
            WHERE curriculum_subject_id=102
        """)
        self.db.commit()
        result = grades.check_subject_prerequisites(10, 102)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["prerequisite"], "Computing")
        self.assertTrue(result[0]["satisfied"])

    def test_prerequisite_query_error_returns_validation_error(self):
        self.db.execute("DROP TABLE curriculum_subjects")
        self.db.commit()
        result = grades.check_subject_prerequisites(10, 102)
        self.assertEqual(result[0]["prerequisite"], "Validation error")
        self.assertFalse(result[0]["satisfied"])

    def test_eligible_enrollment_request_helper_checks_status(self):
        connection = sqlite3.connect(self.uri, uri=True)
        try:
            cursor = connection.cursor()
            self.assertTrue(
                grades._has_eligible_enrollment_request_for_subject(cursor, 100)
            )
            connection.execute(
                "UPDATE enrollment_requests SET status='Draft' WHERE request_id=300"
            )
            connection.commit()
            self.assertFalse(
                grades._has_eligible_enrollment_request_for_subject(cursor, 100)
            )
        finally:
            connection.close()

    def test_individual_grade_release_rejects_missing_subject(self):
        ok, msg = grades.save_and_release_student_subject_grade(999, "2.00", 7)
        self.assertFalse(ok)
        self.assertIn("Student subject record not found", msg)

    def test_batch_grade_save_rolls_back_on_database_error(self):
        self.db.execute("DELETE FROM grades")
        self.db.execute("""
            CREATE TRIGGER fail_grade_insert
            BEFORE INSERT ON grades
            BEGIN
                SELECT RAISE(ABORT, 'forced grade save failure');
            END;
        """)
        self.db.commit()
        ok, msg = grades.save_all_student_period_grades(
            10, 3, {"100": "2.00", "101": ""}, 7
        )
        self.assertFalse(ok)
        self.assertIn("forced grade save failure", msg)
        self.assertEqual(self.db.execute(
            "SELECT COUNT(*) FROM grades"
        ).fetchone()[0], 0)

    def test_batch_grade_release_rolls_back_on_database_error(self):
        self.db.execute("UPDATE enrollments SET status='Enrolled'")
        self.db.execute("UPDATE grades SET is_released=0")
        self.db.execute("""
            CREATE TRIGGER fail_grade_release
            BEFORE UPDATE ON grades
            BEGIN
                SELECT RAISE(ABORT, 'forced grade release failure');
            END;
        """)
        self.db.commit()
        ok, msg = grades.release_all_student_period_grades(10, 3, 7)
        self.assertFalse(ok)
        self.assertIn("forced grade release failure", msg)
        self.assertEqual(self.db.execute(
            "SELECT is_released FROM grades WHERE grade_id=1"
        ).fetchone()[0], 0)

    def test_grade_correction_history_returns_authorized_audit_rows(self):
        grades._ensure_grade_correction_table(self.db.cursor())
        self.db.execute("""
            INSERT INTO grade_correction_history
            (grade_id, student_subject_id, previous_grade, corrected_grade,
             correction_reason, changed_by)
            VALUES (1, 100, '2.75', '2.50', 'Verified transcript', 7)
        """)
        self.db.commit()
        rows = grades.get_grade_correction_history(100, 7)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:4], (
            "2.75", "2.50", "Verified transcript", "Registrar One"
        ))

    def test_is_registrar_account_handles_database_error(self):
        self.db.execute("DROP TABLE users")
        self.db.commit()
        self.assertFalse(grades.is_registrar_account(7))

    def test_get_registrar_students_handles_database_error(self):
        self.db.execute("DROP TABLE enrollment_requests")
        self.db.commit()
        self.assertEqual(
            grades.get_registrar_students(
                academic_period_id=3, registrar_user_id=7
            ),
            []
        )

if __name__ == "__main__":
    unittest.main(verbosity=2)
