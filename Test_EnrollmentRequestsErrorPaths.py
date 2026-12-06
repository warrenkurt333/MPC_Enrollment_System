"""Error-path and edge-case coverage for BE_EnrollmentRequests."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class FailingCursor:
    def execute(self, *_args, **_kwargs):
        raise sqlite3.OperationalError("simulated database failure")


class FailingConnection:
    def cursor(self):
        return FailingCursor()

    def rollback(self):
        pass

    def commit(self):
        pass

    def close(self):
        pass


class EnrollmentRequestEdgeCaseTests(unittest.TestCase):
    def test_small_helpers_handle_empty_and_invalid_values(self):
        self.assertIsNone(
            workflow._get_latest_student_enrolled_period(
                object(), 10, None
            )
        )
        self.assertIsNone(workflow._classification_year_rank("5th Year"))
        self.assertEqual(workflow._normalize_subject_code(" math  101\t"), "MATH101")
        self.assertTrue(workflow._is_released_passing_grade("2.75"))
        for value in ("INC", "DROP", "not-a-grade", None):
            with self.subTest(value=value):
                self.assertFalse(workflow._is_released_passing_grade(value))

    def test_classification_helper_rejects_invalid_classification_before_query(self):
        class NeverQueried:
            def execute(self, *_args, **_kwargs):
                raise AssertionError("Invalid classification should return immediately.")

        result = workflow._get_classification_missing_subjects(
            NeverQueried(), 100, "5th Year"
        )
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["missing"], [])
        self.assertIn("valid year-level", result["error"])

    def test_classification_helper_handles_missing_student(self):
        class NoStudent:
            def execute(self, *_args, **_kwargs):
                pass

            def fetchone(self):
                return None

        result = workflow._get_classification_missing_subjects(
            NoStudent(), 999, "2nd Year"
        )
        self.assertEqual(result["total"], 0)
        self.assertIn("Active student record", result["error"])

    def test_student_period_helper_handles_missing_student(self):
        class NoStudent:
            def execute(self, *_args, **_kwargs):
                pass

            def fetchone(self):
                return None

        self.assertEqual(
            workflow._get_student_and_period(NoStudent(), 999),
            (None, None, None),
        )

    def test_legacy_classification_fallback_without_students_table(self):
        class LegacyCursor:
            def __init__(self, rows):
                self.rows = iter(rows)

            def execute(self, *_args, **_kwargs):
                pass

            def fetchone(self):
                return next(self.rows)

            def fetchall(self):
                return []

        cursor = LegacyCursor([None])
        self.assertEqual(
            workflow._determine_previous_term_classification(
                cursor, 10, None, "second year"
            ),
            ("2nd Year", False),
        )

        cursor = LegacyCursor([None, None])
        self.assertEqual(
            workflow._determine_previous_term_classification(
                cursor, 10, 20, "3rd Year"
            ),
            ("3rd Year", False),
        )

    def _assert_database_error(self, callback, expected):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ), patch("BE_EnrollmentRequests.set_audit_actor"):
            result = callback()
        self.assertFalse(result[0] if isinstance(result, tuple) else True)
        self.assertIn(expected, str(result))

    def test_academic_period_creation_handles_database_error(self):
        self._assert_database_error(
            lambda: workflow.create_academic_period(
                1, "2027-2028", "First Semester"
            ),
            "Database error",
        )

    def test_enrollment_control_details_handles_database_error(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ):
            result = workflow.get_enrollment_control_details()
        self.assertFalse(result["is_open"])
        self.assertEqual(result["periods"], [])

    def test_enrollment_control_status_handles_database_error(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ):
            self.assertEqual(
                workflow.get_enrollment_control_status(),
                (False, None),
            )

    def test_set_enrollment_control_handles_database_error(self):
        self._assert_database_error(
            lambda: workflow.set_enrollment_control(1, True, 1, ["1st Year"]),
            "Database error",
        )

    def test_classification_eligibility_handles_database_error(self):
        self._assert_database_error(
            lambda: workflow.get_student_classification_eligibility(
                100, "2nd Year"
            ),
            "Unable to validate curriculum grades",
        )

    def test_student_context_and_correction_reads_handle_database_errors(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ):
            context = workflow.get_student_enrollment_context(100)
            correction = workflow.get_student_enrollment_request_for_correction(100)
        self.assertFalse(context[0])
        self.assertIn("Database error", context[1])
        self.assertFalse(correction[0])
        self.assertIn("Database error", correction[1])

    def test_student_request_status_and_history_handle_database_errors(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ):
            self.assertIsNone(workflow.get_student_enrollment_request_status(100))
            self.assertEqual(workflow.get_student_enrollment_history_grades(100), [])

    def test_registrar_request_queries_handle_database_errors(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ):
            requests = workflow.get_registrar_enrollment_requests(1)
            details = workflow.get_enrollment_request_details(1, 10)
            queue = workflow.get_registrar_previous_grade_queue(1)
        self.assertFalse(requests[0])
        self.assertFalse(details[0])
        self.assertFalse(queue[0])
        self.assertIn("Database error", requests[1])
        self.assertIn("Database error", details[1])
        self.assertIn("Database error", queue[1])

    def test_registrar_review_and_grade_queries_handle_database_errors(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ), patch("BE_EnrollmentRequests.set_audit_actor"):
            review = workflow.review_enrollment_request(
                1, 10, "Pending Grades"
            )
            subjects = workflow.get_enrollment_request_grade_subjects(1, 10)
            save = workflow.save_previous_subject_grades(1, 10, {"1": "2.00"})
        self.assertFalse(review[0])
        self.assertFalse(subjects[0])
        self.assertFalse(save[0])
        self.assertIn("Database error", review[1])
        self.assertIn("Database error", subjects[1])
        self.assertIn("Database error", save[1])

    def test_program_chair_queue_and_verification_handle_database_errors(self):
        with patch(
            "BE_EnrollmentRequests.connect_db",
            return_value=FailingConnection(),
        ), patch("BE_EnrollmentRequests.set_audit_actor"):
            queue = workflow.get_program_chair_verification_queue(2)
            verification = workflow.verify_enrollment_request_by_program_chair(
                2, 10
            )
        self.assertFalse(queue[0])
        self.assertFalse(verification[0])
        self.assertIn("Database error", queue[1])
        self.assertIn("Database error", verification[1])


    def test_student_period_helper_migrates_control_columns_and_handles_period_selection(self):
        connection = sqlite3.connect(":memory:")
        connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY, role TEXT, account_status TEXT
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, user_id INTEGER,
                program TEXT, year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT, semester TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY, student_record_id INTEGER,
                academic_period_id INTEGER, status TEXT
            );
            CREATE TABLE enrollment_control (
                control_id INTEGER PRIMARY KEY, is_open INTEGER
            );
            INSERT INTO users VALUES (7, 'Student', 'Active');
            INSERT INTO students VALUES (70, 7, 'BSCpE', '1st Year');
            INSERT INTO enrollment_control VALUES (1, 0);
            INSERT INTO academic_periods VALUES
                (10, '2026-2027', 'First Semester'),
                (9, '2025-2026', 'Second Semester');
            INSERT INTO enrollments VALUES (1, 70, 9, 'Enrolled');
        """)
        cursor = connection.cursor()

        student, current, previous = workflow._get_student_and_period(cursor, 7)
        self.assertEqual(student, (70, "BSCpE", "1st Year"))
        self.assertEqual(current, (10, "2026-2027", "First Semester"))
        self.assertEqual(previous, (9, "2025-2026", "Second Semester"))

        columns = {
            row[1] for row in cursor.execute("PRAGMA table_info(enrollment_control)")
        }
        self.assertTrue({"academic_period_id", "year_levels"}.issubset(columns))

        cursor.execute(
            "UPDATE enrollment_control SET academic_period_id=999 WHERE control_id=1"
        )
        student, current, previous = workflow._get_student_and_period(cursor, 7)
        self.assertEqual(student, (70, "BSCpE", "1st Year"))
        self.assertIsNone(current)
        self.assertIsNone(previous)
        connection.close()


    def test_previous_term_classification_handles_missing_student_and_legacy_curriculum(self):
        missing = sqlite3.connect(":memory:")
        missing.execute("""
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY, program TEXT
            )
        """)
        self.assertEqual(
            workflow._determine_previous_term_classification(
                missing.cursor(), 99, 20, "2nd Year"
            ),
            ("1st Year", True),
        )
        missing.execute("INSERT INTO students VALUES (10, 'BSCpE')")
        self.assertEqual(
            workflow._determine_previous_term_classification(
                missing.cursor(), 10, 20, "3rd Year"
            ),
            ("3rd Year", True),
        )
        missing.close()

        complete = sqlite3.connect(":memory:")
        complete.executescript("""
            CREATE TABLE students (student_record_id INTEGER, program TEXT);
            CREATE TABLE programs (program_id INTEGER, program_code TEXT);
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER, program_id INTEGER,
                subject_id INTEGER, year_level TEXT
            );
            CREATE TABLE subjects (subject_id INTEGER, subject_code TEXT);
            CREATE TABLE student_subjects (
                student_subject_id INTEGER, student_record_id INTEGER,
                curriculum_subject_id INTEGER, status TEXT
            );
            CREATE TABLE grades (
                student_subject_id INTEGER, final_grade TEXT, is_released INTEGER
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER, student_record_id INTEGER, status TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER, request_id INTEGER,
                subject_code TEXT, previous_grade TEXT, previous_grade_released INTEGER
            );
            INSERT INTO students VALUES (10, 'BSCpE');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES (1, 'CPE101'), (2, 'CPE201'),
                (3, 'CPE301'), (4, 'CPE401');
            INSERT INTO curriculum_subjects VALUES
                (101, 1, 1, 'First Year'),
                (201, 1, 2, 'Second Year'),
                (301, 1, 3, 'Third Year'),
                (401, 1, 4, 'Fourth Year');
            INSERT INTO student_subjects VALUES
                (1, 10, 101, 'Enrolled'), (2, 10, 201, 'Enrolled'),
                (3, 10, 301, 'Enrolled'), (4, 10, 401, 'Enrolled');
            INSERT INTO grades VALUES
                (1, '2.00', 1), (2, '2.25', 1),
                (3, '2.50', 1), (4, '3.00', 1);
        """)
        self.assertEqual(
            workflow._determine_previous_term_classification(
                complete.cursor(), 10, 20, "1st Year"
            ),
            ("4th Year", True),
        )
        complete.execute(
            "UPDATE curriculum_subjects SET year_level='Foundation' WHERE curriculum_subject_id=101"
        )
        self.assertEqual(
            workflow._determine_previous_term_classification(
                complete.cursor(), 10, 20, "1st Year"
            ),
            ("Irregular", True),
        )
        complete.close()


    def test_classification_helper_reports_missing_earlier_curriculum_rows(self):
        class EmptyCurriculumCursor:
            def execute(self, *_args, **_kwargs):
                return self
            def fetchone(self):
                return (70, "BSCpE")
            def fetchall(self):
                return []

        result = workflow._get_classification_missing_subjects(
            EmptyCurriculumCursor(), 7, "2nd Year"
        )
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["missing"], [])
        self.assertIn("No required subjects were found", result["error"])

    def test_public_classification_eligibility_returns_each_result_state(self):
        class FakeConnection:
            def cursor(self):
                return object()
            def commit(self):
                pass
            def rollback(self):
                pass
            def close(self):
                pass

        for result, expected_ok in (
            ({"error": None, "missing": [], "total": 2}, True),
            ({"error": "Curriculum is unavailable.", "missing": [], "total": 0}, False),
            ({"error": None, "missing": [{"subject_code": "CPE101"}], "total": 1}, False),
        ):
            with self.subTest(expected_ok=expected_ok), patch(
                "BE_EnrollmentRequests.connect_db", return_value=FakeConnection()
            ), patch(
                "BE_EnrollmentRequests._get_classification_missing_subjects",
                return_value=result,
            ):
                ok, returned = workflow.get_student_classification_eligibility(
                    7, "2nd Year"
                )
                self.assertEqual(ok, expected_ok)
                self.assertEqual(returned, result)


    def test_student_enrollment_submission_handles_initial_database_error(self):
        self._assert_database_error(
            lambda: workflow.submit_student_enrollment_request(
                7, "1st Year", [{"subject_code": "CPE101"}]
            ),
            "Database error",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
