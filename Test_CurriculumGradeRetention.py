import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import get_student_curriculum_grades, get_student_enrolled_date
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
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            INSERT INTO users(user_id, role) VALUES (100, 'Student');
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
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT NOT NULL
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

        def open_test_connection(*args, **kwargs):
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

    def test_inactive_student_cannot_read_curriculum_grades_or_enrolled_date(self):
        self.connection.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 100"
        )
        self.connection.commit()

        self.assertEqual(get_student_curriculum_grades(100, "BSCpE"), [])
        self.assertEqual(get_student_enrolled_date(100), "Not yet enrolled")


class SubjectDropBackendTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:subject_drop_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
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
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Admin');
            INSERT INTO users(user_id, role) VALUES (8, 'Registrar');
            INSERT INTO students VALUES (10, 'BSCpE', '1st Year');
            INSERT INTO student_subjects VALUES (100, 10, 101, 3, 'For Assessment');
            INSERT INTO enrollments VALUES (200, 10, 3, 'For Assessment');
            INSERT INTO enrollment_assessments VALUES (300, 200, 'Draft');
        """)

        def open_test_connection(*args, **kwargs):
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

    def test_released_eaf_prevents_subject_from_being_marked_as_drop(self):
        self.connection.execute(
            "UPDATE enrollment_assessments SET status = 'Released' WHERE assessment_id = 300"
        )
        self.connection.commit()

        ok, message = set_student_subject_drop(100, 8)

        self.assertFalse(ok)
        self.assertIn("EAF has been released", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM student_subjects WHERE student_subject_id = 100"
            ).fetchone()[0],
            "For Assessment",
        )

    def test_enrolled_status_prevents_subject_from_being_marked_as_drop(self):
        self.connection.execute(
            "UPDATE enrollments SET status = 'Enrolled' WHERE enrollment_id = 200"
        )
        self.connection.commit()

        ok, message = set_student_subject_drop(100, 8)

        self.assertFalse(ok)
        self.assertIn("enrollment is finalized", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM student_subjects WHERE student_subject_id = 100"
            ).fetchone()[0],
            "For Assessment",
        )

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
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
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
                academic_period_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Admin');
            INSERT INTO students VALUES (10, 'BSCpE', '1st Year');
            INSERT INTO student_subjects VALUES
                (100, 10, 101, 3, 'DROP'),
                (101, 10, 102, 3, 'Enrolled');
            INSERT INTO enrollment_requests VALUES
                (300, 10, 3, 'Subjects Assigned');
            INSERT INTO enrollments VALUES (400, 10, 3, 'Enrolled');
        """)

        def open_test_connection(*args, **kwargs):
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

    def test_batch_release_is_blocked_until_eaf_is_released(self):
        self.connection.execute("""
            INSERT INTO grades (student_subject_id, final_grade, is_released)
            VALUES (101, '2.50', 0)
        """)
        self.connection.execute(
            "UPDATE enrollments SET status = 'For Assessment' WHERE enrollment_id = 400"
        )
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Grades Encoded' WHERE request_id = 300"
        )
        self.connection.commit()

        ok, message = release_all_student_period_grades(10, 3, 7)

        self.assertFalse(ok)
        self.assertIn("Release the student's EAF", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT is_released FROM grades WHERE student_subject_id = 101"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 300"
            ).fetchone()[0],
            "Grades Encoded",
        )

    def test_batch_release_releases_only_non_drop_subjects(self):
        self.connection.execute("""
            INSERT INTO grades (student_subject_id, final_grade, is_released)
            VALUES (100, '2.00', 0), (101, '2.50', 0)
        """)
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Grades Encoded' WHERE request_id = 300"
        )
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
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Grades Encoded' WHERE request_id = 300"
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



class SharedCorequisiteWarningTests(unittest.TestCase):
    def setUp(self):
        from BE_ProgramChairRules import _corequisite_warnings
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
                program TEXT NOT NULL
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                semester TEXT NOT NULL DEFAULT 'First Semester'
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
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Program Chair');
            INSERT INTO users(user_id, role) VALUES (8, 'Student');
            INSERT INTO programs VALUES (1, 'BSCpE');
            INSERT INTO program_chairs VALUES (7, 1);
            INSERT INTO students VALUES (10, 8, 'BSCpE');
            INSERT INTO academic_periods (academic_period_id, semester)
            VALUES (3, 'First Semester');
            INSERT INTO enrollment_requests VALUES
                (299, 10, 3, 'Program Chair Verified'),
                (300, 10, 3, 'program chair verified');
        """)

        def open_test_connection(*args, **kwargs):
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
                        "semester": "First Semester",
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
