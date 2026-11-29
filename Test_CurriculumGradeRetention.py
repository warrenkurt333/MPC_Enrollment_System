import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import get_student_curriculum_grades
from BE_Grades import (
    set_student_subject_drop,
    save_and_release_student_subject_grade,
    save_all_student_period_grades,
    release_all_student_period_grades,
    correct_released_student_subject_grade,
)


class CurriculumGradeRetentionTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:curriculum_grade_retention_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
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
                display_order INTEGER
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                instructor_name TEXT,
                status TEXT NOT NULL DEFAULT 'Enrolled'
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                previous_grade_released INTEGER,
                subject_code TEXT NOT NULL,
                previous_grade TEXT,
                student_reported_instructor TEXT
            );

            INSERT INTO students VALUES (10, 100, 'BSCpE');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO subjects VALUES (1, 'CPE101', 'Intro to Computing', 3);
            INSERT INTO curriculum_subjects VALUES (
                101, 1, 1, '1st Year', 'First Semester', NULL, NULL, 1
            );
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_Curriculum.connect_db",
            side_effect=open_test_connection
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_original_5_is_preserved_after_successful_retake(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at)
            VALUES
                (1001, 10, 101, 1, '2026-01-10 09:00:00'),
                (1002, 10, 101, 2, '2026-06-10 09:00:00');
            INSERT INTO grades VALUES
                (2001, 1001, '5.00', 1),
                (2002, 1002, '2.50', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][9], '5.00')

    def test_single_released_attempt_still_displays_its_grade(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at)
            VALUES (1001, 10, 101, 1, '2026-01-10 09:00:00');
            INSERT INTO grades VALUES (2001, 1001, '3.00', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][9], '3.00')


    def test_dropped_attempt_is_treated_as_empty(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at, status)
            VALUES (1001, 10, 101, 1, '2026-01-10 09:00:00', 'DROP');
            INSERT INTO grades VALUES (2001, 1001, '5.00', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0][9])

    def test_dropped_attempt_suppresses_previous_grade_fallback(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at, status)
            VALUES (1001, 10, 101, 1, '2026-01-10 09:00:00', 'DROP');
            INSERT INTO enrollment_requests VALUES (3001, 10, 'Grades Released');
            INSERT INTO enrollment_request_subjects (
                request_subject_id, request_id, previous_grade_released,
                subject_code, previous_grade, student_reported_instructor
            ) VALUES (4001, 3001, 1, 'CPE101', '2.50', NULL);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertIsNone(rows[0][9])

    def test_dropped_attempt_does_not_hide_a_separate_valid_attempt(self):
        self.connection.executescript("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, created_at, status)
            VALUES
                (1001, 10, 101, 1, '2026-01-10 09:00:00', 'DROP'),
                (1002, 10, 101, 2, '2026-06-10 09:00:00', 'Enrolled');
            INSERT INTO grades VALUES
                (2001, 1001, '5.00', 1),
                (2002, 1002, '2.50', 1);
        """)
        self.connection.commit()

        rows = get_student_curriculum_grades(100, 'BSCpE')

        self.assertEqual(rows[0][9], '2.50')


class SubjectDropBackendTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:subject_drop_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, role TEXT NOT NULL);
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT,
                year_level TEXT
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
                final_grade TEXT,
                is_released INTEGER NOT NULL
            );
            INSERT INTO users VALUES (7, 'Admin');
            INSERT INTO users VALUES (8, 'Registrar');
            INSERT INTO students VALUES (10, 'BSCpE', '1st Year');
            INSERT INTO student_subjects VALUES (100, 10, 101, 3, 'For Assessment');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch("BE_Grades.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)
        access_patcher = patch(
            "BE_Grades.registrar_can_access_student",
            return_value=(True, None)
        )
        access_patcher.start()
        self.addCleanup(access_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_marks_only_the_selected_subject_as_drop(self):
        ok, message = set_student_subject_drop(100, 8)
        self.assertTrue(ok, message)
        row = self.connection.execute(
            "SELECT status FROM student_subjects WHERE student_subject_id = 100"
        ).fetchone()
        self.assertEqual(row[0], "DROP")

    def test_released_grade_cannot_be_marked_as_drop(self):
        self.connection.execute(
            "INSERT INTO grades VALUES (1, 100, '2.50', 1)"
        )
        self.connection.commit()
        ok, message = set_student_subject_drop(100, 8)
        self.assertFalse(ok)
        self.assertIn("released grade", message.lower())
        row = self.connection.execute(
            "SELECT status FROM student_subjects WHERE student_subject_id = 100"
        ).fetchone()
        self.assertEqual(row[0], "For Assessment")



class DroppedSubjectGradeWorkflowTests(unittest.TestCase):
    """Isolated backend tests; never opens or modifies the application database."""

    def setUp(self):
        self.db_uri = "file:dropped_grade_workflow_{}?mode=memory&cache=shared".format(id(self))
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, role TEXT NOT NULL);
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                program TEXT,
                year_level TEXT
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_subject_id INTEGER NOT NULL UNIQUE,
                final_grade TEXT,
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
                academic_period_id INTEGER NOT NULL
            );
            INSERT INTO users VALUES (7, 'Admin');
            INSERT INTO students VALUES (10, 'BSCpE', '1st Year');
            INSERT INTO student_subjects VALUES
                (100, 10, 101, 3, 'DROP'),
                (101, 10, 102, 3, 'Enrolled');
            INSERT INTO enrollment_requests VALUES
                (300, 10, 3, 'Subjects Assigned');
            INSERT INTO enrollments VALUES (400, 10, 3);
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch("BE_Grades.connect_db", side_effect=open_test_connection)
        patcher.start()
        self.addCleanup(patcher.stop)
        for target, value in [
            ("BE_Grades._validate_registrar", True),
            ("BE_Grades.registrar_can_access_student", (True, "")),
            ("BE_Grades._has_eligible_enrollment_request_for_subject", True),
        ]:
            mocked = patch(target, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def tearDown(self):
        self.connection.close()

    def test_individual_grade_entry_rejects_drop_subject(self):
        ok, message = save_and_release_student_subject_grade(100, "2.50", 7)
        self.assertFalse(ok)
        self.assertIn("DROP", message)
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM grades WHERE student_subject_id = 100"
        ).fetchone()[0], 0)

    def test_batch_save_allows_blank_drop_and_saves_active_subject(self):
        ok, message = save_all_student_period_grades(
            10, 3, {"100": "", "101": "2.50"}, 7
        )
        self.assertTrue(ok, message)
        rows = self.connection.execute("""
            SELECT ss.student_subject_id, g.final_grade, g.is_released
            FROM student_subjects ss
            LEFT JOIN grades g ON g.student_subject_id = ss.student_subject_id
            ORDER BY ss.student_subject_id
        """).fetchall()
        self.assertEqual(rows, [(100, None, None), (101, "2.50", 0)])

    def test_batch_save_rejects_grade_submitted_for_drop_subject(self):
        ok, message = save_all_student_period_grades(
            10, 3, {"100": "2.50", "101": "2.00"}, 7
        )
        self.assertFalse(ok)
        self.assertIn("DROP", message)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM grades").fetchone()[0], 0
        )

    def test_batch_release_releases_only_non_drop_subjects(self):
        self.connection.execute("""
            INSERT INTO grades (student_subject_id, final_grade, is_released)
            VALUES (100, '2.00', 0), (101, '2.50', 0)
        """)
        self.connection.commit()
        ok, message = release_all_student_period_grades(10, 3, 7)
        self.assertTrue(ok, message)
        rows = self.connection.execute("""
            SELECT student_subject_id, is_released
            FROM grades ORDER BY student_subject_id
        """).fetchall()
        self.assertEqual(rows, [(100, 0), (101, 1)])

    def test_batch_release_rejects_all_drop_subjects(self):
        self.connection.execute(
            "UPDATE student_subjects SET status = 'DROP' WHERE student_subject_id = 101"
        )
        self.connection.commit()
        ok, message = release_all_student_period_grades(10, 3, 7)
        self.assertFalse(ok)
        self.assertIn("All assigned subjects", message)
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM grades WHERE is_released = 1"
        ).fetchone()[0], 0)

    def test_released_grade_correction_rejects_drop_subject(self):
        ok, message = correct_released_student_subject_grade(
            100, "2.50", 7, "Test correction"
        )
        self.assertFalse(ok)
        self.assertIn("DROP", message)



class BulkCorequisiteWarningTests(unittest.TestCase):
    def setUp(self):
        from BE_ProgramChairBulk import _corequisite_warnings
        self.check = _corequisite_warnings
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                curriculum_subject_id INTEGER,
                status TEXT
            );
            CREATE TABLE grades (
                student_subject_id INTEGER,
                final_grade TEXT,
                is_released INTEGER
            );
        """)
        self.subject_a = {
            "curriculum_subject_id": 1,
            "subject_code": "CPE101",
            "subject_title": "Computing 1",
            "corequisite": "CPE102"
        }
        self.subject_b = {
            "curriculum_subject_id": 2,
            "subject_code": "CPE102",
            "subject_title": "Computing Lab 1",
            "corequisite": ""
        }
        self.curriculum = [self.subject_a, self.subject_b]

    def tearDown(self):
        self.connection.close()

    def test_concurrently_selected_corequisite_has_no_warning(self):
        warnings = self.check(
            self.connection.cursor(), 10, self.subject_a,
            self.curriculum, {1, 2}
        )
        self.assertEqual(warnings, [])

    def test_missing_corequisite_generates_warning(self):
        warnings = self.check(
            self.connection.cursor(), 10, self.subject_a,
            self.curriculum, {1}
        )
        self.assertTrue(any("corequisite not completed" in item for item in warnings))

    def test_previously_passed_corequisite_has_no_warning(self):
        self.connection.execute(
            "INSERT INTO student_subjects VALUES (20, 10, 2, 'Enrolled')"
        )
        self.connection.execute(
            "INSERT INTO grades VALUES (20, '2.50', 1)"
        )
        warnings = self.check(
            self.connection.cursor(), 10, self.subject_a,
            self.curriculum, {1}
        )
        self.assertEqual(warnings, [])

    def test_dropped_corequisite_does_not_count_as_completed(self):
        self.connection.execute(
            "INSERT INTO student_subjects VALUES (20, 10, 2, 'DROP')"
        )
        self.connection.execute(
            "INSERT INTO grades VALUES (20, '2.50', 1)"
        )
        warnings = self.check(
            self.connection.cursor(), 10, self.subject_a,
            self.curriculum, {1}
        )
        self.assertTrue(any("corequisite not completed" in item for item in warnings))

    def test_failed_or_inc_corequisite_does_not_count_as_completed(self):
        for grade in ("5.00", "4.00", "INC"):
            with self.subTest(grade=grade):
                self.connection.execute("DELETE FROM student_subjects")
                self.connection.execute("DELETE FROM grades")
                self.connection.execute(
                    "INSERT INTO student_subjects VALUES (20, 10, 2, 'Enrolled')"
                )
                self.connection.execute(
                    "INSERT INTO grades VALUES (20, ?, 1)", (grade,)
                )
                warnings = self.check(
                    self.connection.cursor(), 10, self.subject_a,
                    self.curriculum, {1}
                )
                self.assertTrue(any("corequisite not completed" in item for item in warnings))


class BulkOverrideReasonValidationTests(unittest.TestCase):
    def setUp(self):
        from BE_ProgramChairBulk import _validate_override_reason
        self.validate = _validate_override_reason

    def test_no_warnings_allows_assignment_without_reason(self):
        ok, message = self.validate({10: [], 11: []}, "")
        self.assertTrue(ok)
        self.assertEqual(message, "")

    def test_warnings_require_nonblank_override_reason(self):
        ok, message = self.validate(
            {10: ["CPE101: prerequisite not satisfied"], 11: []}, "   "
        )
        self.assertFalse(ok)
        self.assertIn("Enter an override reason", message)

    def test_warnings_allow_assignment_with_documented_reason(self):
        ok, message = self.validate(
            {10: ["CPE101: corequisite not completed"]},
            "Approved exception after department review"
        )
        self.assertTrue(ok)
        self.assertEqual(message, "")


class BulkAssignmentIntegrationTests(unittest.TestCase):
    """Exercise the complete bulk-assignment transaction using isolated SQLite."""
    def setUp(self):
        from BE_ProgramChairBulk import bulk_assign_regular_students

        self.assign = bulk_assign_regular_students
        self.db_uri = f"file:bulk_assignment_integration_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                full_name TEXT
            );
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE program_chairs (
                user_id INTEGER NOT NULL,
                program_id INTEGER NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                semester TEXT NOT NULL
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT,
                program TEXT NOT NULL,
                year_level TEXT NOT NULL
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL
            );
            INSERT INTO users VALUES (7, 'Program Chair', 'Test Chair');
            INSERT INTO users VALUES (8, 'Student', 'Test Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO academic_periods VALUES (3, 'First Semester');
            INSERT INTO students VALUES (10, 8, 'TEST-001', 'BSCpE', '1st Year');
            INSERT INTO enrollment_requests VALUES
                (300, 10, 3, 'Regular', 'Program Chair Verified');
        """)
        self.subject = {
            "curriculum_subject_id": 101,
            "subject_code": "CPE101",
            "subject_title": "Computing 1",
            "units": 3,
            "year_level": "1st Year",
            "semester": "First Semester",
            "corequisite": "",
            "prerequisite_status": [],
        }
        self.selection_result = {
            "selected_subjects": [self.subject],
            "total_units": 3,
        }
        self.curriculum = [self.subject]

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patches = [
            patch("BE_ProgramChairBulk.connect_db", side_effect=open_test_connection),
            patch("BE_ProgramChairBulk._ensure_request_tables"),
            patch(
                "BE_ProgramChairBulk.prepare_subject_selection",
                return_value=(True, self.selection_result),
            ),
            patch(
                "BE_ProgramChairBulk.get_curriculum_with_prerequisites",
                return_value=(True, self.curriculum),
            ),
        ]
        for mocked in patches:
            mocked.start()
            self.addCleanup(mocked.stop)

    def tearDown(self):
        self.connection.close()

    def _assign(self, reason=""):
        return self.assign(
            7, 3, "1st Year", [10], [101], reason
        )

    def _set_warning(self):
        self.subject["prerequisite_status"] = [{
            "satisfied": False,
            "prerequisite": "MATH100",
        }]

    def test_bulk_assignment_rejects_more_than_ten_students(self):
        ok, message = self.assign(
            7, 3, "1st Year", list(range(10, 21)), [101], ""
        )
        self.assertFalse(ok)
        self.assertIn("limited to 10 students", message)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
            0,
        )

    def test_full_assignment_without_warnings_needs_no_reason(self):
        ok, result = self._assign()
        self.assertTrue(ok, result)
        self.assertEqual(result["student_count"], 1)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
            1,
        )
        audit = self.connection.execute("""
            SELECT warnings, override_reason
            FROM program_chair_assignment_audit
            WHERE student_record_id = 10
        """).fetchone()
        self.assertEqual(audit, ("[]", ""))

    def test_full_assignment_with_warning_and_blank_reason_is_blocked(self):
        self._set_warning()
        ok, message = self._assign("   ")
        self.assertFalse(ok)
        self.assertIn("Enter an override reason", message)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM student_subjects").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Program Chair Verified",
        )

    def test_full_assignment_with_warning_and_reason_records_audit(self):
        self._set_warning()
        reason = "Approved exception after department review"
        ok, result = self._assign(reason)
        self.assertTrue(ok, result)
        audit = self.connection.execute("""
            SELECT warnings, override_reason, action, changed_by
            FROM program_chair_assignment_audit
            WHERE student_record_id = 10
        """).fetchone()
        self.assertIsNotNone(audit)
        self.assertIn("prerequisite not satisfied", audit[0])
        self.assertEqual(audit[1], reason)
        self.assertEqual(audit[2], "BULK SUBJECT ASSIGNMENT")
        self.assertEqual(audit[3], 7)

    def test_assignment_updates_only_the_latest_verified_request(self):
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id, student_type, status)
            VALUES (299, 10, 3, 'Regular', 'Program Chair Verified')
        """)
        self.connection.commit()

        ok, result = self._assign()
        self.assertTrue(ok, result)
        statuses = dict(self.connection.execute("""
            SELECT request_id, status
            FROM enrollment_requests
            WHERE student_record_id = 10 AND academic_period_id = 3
        """).fetchall())
        self.assertEqual(statuses[299], "Program Chair Verified")
        self.assertEqual(statuses[300], "Subjects Assigned")

    def test_one_student_conflict_rolls_back_the_entire_batch(self):
        self.connection.execute(
            "INSERT INTO users VALUES (9, 'Student', 'Second Test Student')"
        )
        self.connection.execute("""
            INSERT INTO students
                (student_record_id, user_id, student_id, program, year_level)
            VALUES (11, 9, 'TEST-002', 'BSCpE', '1st Year')
        """)
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id, student_type, status)
            VALUES (301, 11, 3, 'Regular', 'Program Chair Verified')
        """)
        self.connection.execute("""
            INSERT INTO student_subjects
                (student_record_id, curriculum_subject_id, academic_period_id, status)
            VALUES (11, 101, 3, 'For Assessment')
        """)
        self.connection.commit()

        ok, message = self.assign(
            7, 3, "1st Year", [10, 11], [101], ""
        )
        self.assertFalse(ok)
        self.assertIn("already assigned", message)

        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute("""
                SELECT COUNT(*) FROM student_subjects
                WHERE student_record_id = 10
            """).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute("""
                SELECT status FROM enrollment_requests WHERE request_id = 300
            """).fetchone()[0],
            "Program Chair Verified",
        )
        self.assertEqual(
            self.connection.execute("""
                SELECT status FROM enrollment_requests WHERE request_id = 301
            """).fetchone()[0],
            "Program Chair Verified",
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM program_chair_assignment_audit"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute("""
                SELECT COUNT(*) FROM student_subjects
                WHERE student_record_id = 11
            """).fetchone()[0],
            1,
        )

    def test_database_error_rolls_back_assignment_and_audit(self):
        self.connection.execute("""
            CREATE TABLE program_chair_assignment_audit (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                changed_by INTEGER NOT NULL,
                action TEXT NOT NULL,
                subject_ids TEXT NOT NULL,
                warnings TEXT,
                override_reason TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        self.connection.commit()
        self.connection.execute("""
            CREATE TRIGGER fail_bulk_audit
            BEFORE INSERT ON program_chair_assignment_audit
            BEGIN
                SELECT RAISE(ABORT, 'simulated audit write failure');
            END;
        """)
        self.connection.commit()

        ok, message = self._assign()
        self.assertFalse(ok)
        self.assertIn("simulated audit write failure", message)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM student_subjects").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Program Chair Verified",
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM program_chair_assignment_audit"
            ).fetchone()[0],
            0,
        )



class IndividualAssignmentRequestSelectionTests(unittest.TestCase):
    """Verify individual assignment updates only the newest verified request."""

    def setUp(self):
        from BE_ProgramChair import save_student_enrollment
        self.assign = save_student_enrollment
        self.db_uri = f"file:individual_assignment_request_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL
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
                program TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO users VALUES (7, 'Program Chair');
            INSERT INTO users VALUES (8, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (10, 8, 'BSCpE');
            INSERT INTO academic_periods VALUES (3);
            INSERT INTO enrollment_requests VALUES
                (299, 10, 3, 'Program Chair Verified'),
                (300, 10, 3, 'program chair verified');
        """)

        def open_test_connection():
            return sqlite3.connect(self.db_uri, uri=True)

        patches = [
            patch("BE_ProgramChair.connect_db", side_effect=open_test_connection),
            patch("BE_ProgramChair._ensure_request_tables"),
            patch(
                "BE_ProgramChair.prepare_subject_selection",
                return_value=(True, {
                    "selected_subjects": [{
                        "curriculum_subject_id": 101,
                        "subject_code": "CPE101",
                        "units": 3,
                    }],
                    "total_units": 3,
                }),
            ),
        ]
        for mocked in patches:
            mocked.start()
            self.addCleanup(mocked.stop)

    def tearDown(self):
        self.connection.close()

    def test_updates_only_latest_verified_request_case_insensitively(self):
        ok, result = self.assign(7, 10, 3, [101])
        self.assertTrue(ok, result)
        statuses = dict(self.connection.execute("""
            SELECT request_id, status
            FROM enrollment_requests
            ORDER BY request_id
        """).fetchall())
        self.assertEqual(statuses[299], "Program Chair Verified")
        self.assertEqual(statuses[300], "Subjects Assigned")
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0],
            1,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM student_subjects").fetchone()[0],
            1,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
