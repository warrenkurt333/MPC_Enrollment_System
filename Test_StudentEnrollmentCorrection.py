"""Regression tests for the student enrollment correction/resubmission flow."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class StudentEnrollmentCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:student_correction_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL DEFAULT 'Student',
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                academic_status TEXT NOT NULL DEFAULT 'Continuing',
                program TEXT NOT NULL DEFAULT 'BSCpE',
                year_level TEXT NOT NULL DEFAULT '1st Year'
            );
            INSERT INTO users (user_id, role) VALUES (100, 'Student');
            INSERT INTO students (student_record_id, user_id) VALUES (10, 100);
            CREATE TABLE programs (
                program_id INTEGER PRIMARY KEY,
                program_code TEXT NOT NULL
            );
            CREATE TABLE subjects (
                subject_id INTEGER PRIMARY KEY,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL
            );
            CREATE TABLE curriculum_subjects (
                curriculum_subject_id INTEGER PRIMARY KEY,
                program_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                year_level TEXT,
                semester TEXT,
                display_order INTEGER
            );
            CREATE TABLE student_subjects (
                student_subject_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                curriculum_subject_id INTEGER NOT NULL,
                status TEXT,
                created_at TEXT
            );
            CREATE TABLE grades (
                grade_id INTEGER PRIMARY KEY,
                student_subject_id INTEGER NOT NULL,
                final_grade TEXT,
                is_released INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE document_requirements (
                requirement_id INTEGER PRIMARY KEY,
                is_active INTEGER NOT NULL DEFAULT 1,
                is_required INTEGER NOT NULL DEFAULT 1,
                program_id INTEGER,
                year_level TEXT,
                academic_period_id INTEGER
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                student_classification TEXT,
                status TEXT NOT NULL,
                submitted_at TEXT,
                verified_by INTEGER,
                verified_at TEXT,
                verification_notes TEXT,
                program_chair_verified_by INTEGER,
                program_chair_verified_at TEXT,
                program_chair_decision TEXT,
                program_chair_reason TEXT,
                last_activity_at TEXT
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                previous_student_subject_id INTEGER,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                student_reported_instructor TEXT,
                previous_school_year TEXT,
                previous_semester TEXT,
                previous_grade TEXT,
                grade_encoded_by INTEGER,
                grade_encoded_at TEXT,
                previous_grade_released INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE enrollment_request_revision_history (
                revision_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                revision_number INTEGER NOT NULL,
                student_type TEXT NOT NULL,
                student_classification TEXT,
                status TEXT NOT NULL,
                submitted_at TEXT,
                verified_by INTEGER,
                verified_at TEXT,
                verification_notes TEXT,
                program_chair_verified_by INTEGER,
                program_chair_verified_at TEXT,
                program_chair_decision TEXT,
                program_chair_reason TEXT,
                archived_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(request_id, revision_number)
            );
            CREATE TABLE enrollment_request_revision_subjects (
                revision_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
                revision_history_id INTEGER NOT NULL,
                source_request_subject_id INTEGER,
                previous_student_subject_id INTEGER,
                subject_code TEXT NOT NULL,
                subject_title TEXT NOT NULL,
                student_reported_instructor TEXT,
                previous_school_year TEXT,
                previous_semester TEXT,
                previous_grade TEXT,
                grade_encoded_by INTEGER,
                grade_encoded_at TEXT,
                previous_grade_released INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE enrollment_control (
                control_id INTEGER PRIMARY KEY,
                is_open INTEGER NOT NULL,
                year_levels TEXT
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                academic_period_id INTEGER NOT NULL
            );
            INSERT INTO enrollment_requests
                (request_id, student_record_id, academic_period_id,
                 student_type, student_classification, status, submitted_at,
                 verified_by, verified_at, verification_notes, last_activity_at)
            VALUES
                (501, 10, 20, 'Regular', '1st Year', 'For Correction',
                 '2026-11-20 10:00:00', 2, '2026-11-21 10:00:00',
                 'Incorrect subject information.', '2026-11-21 10:00:00');
            INSERT INTO enrollment_request_subjects
                (request_id, subject_code, subject_title,
                 student_reported_instructor, previous_school_year,
                 previous_semester)
            VALUES
                (501, 'OLD101', 'Old Subject', 'Old Instructor',
                 '2024-2025', 'First Semester');
            INSERT INTO enrollment_control VALUES (1, 1, '1st Year');
        """)
        self.connection.commit()

        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True)
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)

        for target in (
            "BE_EnrollmentRequests._ensure_request_tables",
            "BE_EnrollmentRequests._ensure_enrollment_control_table",
        ):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.student_context_patcher = patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(
                (10, "BSCpE", "1st Year"),
                (20, "2026-2027", "First Semester"),
                None,
            ),
        )
        self.student_context_patcher.start()
        self.addCleanup(self.student_context_patcher.stop)

        self.classification_patcher = patch(
            "BE_EnrollmentRequests._determine_previous_term_classification",
            return_value=("1st Year", False),
        )
        self.classification_patcher.start()
        self.addCleanup(self.classification_patcher.stop)

        self.catalog_patcher = patch(
            "BE_EnrollmentRequests._find_student_curriculum_subject",
            return_value=(1, "MATH101", "College Algebra"),
        )
        self.catalog_patcher.start()
        self.addCleanup(self.catalog_patcher.stop)

        self.audit_patcher = patch("BE_EnrollmentRequests.set_audit_actor")
        self.audit_patcher.start()
        self.addCleanup(self.audit_patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_student_can_load_only_their_open_correction_request(self):
        ok, result = workflow.get_student_enrollment_request_for_correction(100)
        self.assertTrue(ok, result)
        self.assertEqual(result["request_id"], 501)
        self.assertEqual(result["status"], "For Correction")
        self.assertEqual(result["subjects"][0][1:4], (
            "OLD101", "Old Subject", "Old Instructor"
        ))

    def test_correction_loader_rejects_requests_not_for_correction(self):
        self.connection.execute(
            "UPDATE enrollment_requests SET status='Pending Verification' "
            "WHERE request_id=501"
        )
        self.connection.commit()

        ok, message = workflow.get_student_enrollment_request_for_correction(100)

        self.assertFalse(ok)
        self.assertIn("not open for student correction", message)

    def test_resubmission_updates_same_request_and_archives_previous_revision(self):
        ok, result = workflow.submit_student_enrollment_request(
            100,
            "1st Year",
            [{
                "subject_code": "MATH101",
                "instructor": "Updated Instructor",
                "school_year_start": "2024",
                "school_year_end": "2025",
                "semester": "First Semester",
            }],
        )

        self.assertTrue(ok, result)
        self.assertEqual(result["request_id"], 501)
        self.assertEqual(
            self.connection.execute(
                "SELECT COUNT(*) FROM enrollment_requests"
            ).fetchone()[0],
            1,
        )
        active = self.connection.execute("""
            SELECT status, verified_by, verified_at, verification_notes
            FROM enrollment_requests WHERE request_id=501
        """).fetchone()
        self.assertEqual(active, ("Pending Verification", None, None, None))

        archived = self.connection.execute("""
            SELECT status, verification_notes
            FROM enrollment_request_revision_history
            WHERE request_id=501 AND revision_number=1
        """).fetchone()
        self.assertEqual(
            archived, ("For Correction", "Incorrect subject information.")
        )
        old_subject = self.connection.execute("""
            SELECT subject_code, student_reported_instructor
            FROM enrollment_request_revision_subjects
        """).fetchone()
        self.assertEqual(old_subject, ("OLD101", "Old Instructor"))
        current_subject = self.connection.execute("""
            SELECT subject_code, student_reported_instructor
            FROM enrollment_request_subjects WHERE request_id=501
        """).fetchone()
        self.assertEqual(current_subject, ("MATH101", "Updated Instructor"))

    def test_rejected_request_cannot_be_resubmitted_as_a_correction(self):
        self.connection.execute(
            "UPDATE enrollment_requests SET status='Rejected' WHERE request_id=501"
        )
        self.connection.commit()

        ok, message = workflow.submit_student_enrollment_request(
            100,
            "1st Year",
            [{
                "subject_code": "MATH101",
                "instructor": "Instructor",
                "school_year_start": "2024",
                "school_year_end": "2025",
                "semester": "First Semester",
            }],
        )

        self.assertFalse(ok)
        self.assertIn("already exists", message)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id=501"
            ).fetchone()[0],
            "Rejected",
        )


    def _prepare_previous_term_subject(self):
        self.connection.execute(
            "ALTER TABLE student_subjects ADD COLUMN instructor_name TEXT"
        )
        self.connection.execute(
            "ALTER TABLE student_subjects ADD COLUMN academic_period_id INTEGER"
        )
        self.connection.execute("""
            INSERT INTO subjects(subject_id, subject_code, subject_title)
            VALUES (1, 'OLD101', 'Old Subject')
        """)
        self.connection.execute("""
            INSERT INTO curriculum_subjects
                (curriculum_subject_id, program_id, subject_id, year_level, semester, display_order)
            VALUES (1, 1, 1, '1st Year', 'First Semester', 1)
        """)
        self.connection.execute("""
            INSERT INTO student_subjects
                (student_subject_id, student_record_id, curriculum_subject_id,
                 academic_period_id, status, created_at, instructor_name)
            VALUES (700, 10, 1, 19, 'Enrolled', CURRENT_TIMESTAMP, 'Original Instructor')
        """)
        self.connection.commit()

    def test_resubmission_preserves_previous_subjects_and_accepts_additional_history(self):
        self._prepare_previous_term_subject()
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(
                (10, "BSCpE", "1st Year"),
                (20, "2026-2027", "First Semester"),
                (19, "2025-2026", "Second Semester"),
            ),
        ), patch(
            "BE_EnrollmentRequests._get_classification_missing_subjects",
            return_value={"error": None, "missing": [], "total": 0},
        ):
            ok, result = workflow.submit_student_enrollment_request(
                100, "1st Year", [
                    {"previous_student_subject_id": "700", "instructor": "Previous Professor"},
                    {
                        "subject_code": "MATH101",
                        "instructor": "Additional Professor",
                        "school_year_start": "2024",
                        "school_year_end": "2025",
                        "semester": "Summer",
                    },
                ],
            )
        self.assertTrue(ok, result)
        self.assertEqual(result["subject_count"], 2)
        rows = self.connection.execute("""
            SELECT previous_student_subject_id, subject_code,
                   student_reported_instructor, previous_school_year, previous_semester
            FROM enrollment_request_subjects
            WHERE request_id=501 ORDER BY request_subject_id
        """).fetchall()
        self.assertEqual(rows, [
            (700, "OLD101", "Previous Professor", "2025-2026", "Second Semester"),
            (None, "MATH101", "Additional Professor", "2024-2025", "Summer"),
        ])

    def test_resubmission_rejects_duplicate_missing_and_invalid_previous_subject_entries(self):
        self._prepare_previous_term_subject()
        with patch(
            "BE_EnrollmentRequests._get_student_and_period",
            return_value=(
                (10, "BSCpE", "1st Year"),
                (20, "2026-2027", "First Semester"),
                (19, "2025-2026", "Second Semester"),
            ),
        ), patch(
            "BE_EnrollmentRequests._get_classification_missing_subjects",
            return_value={"error": None, "missing": [], "total": 0},
        ):
            for entries, expected in (
                (
                    [
                        {"previous_student_subject_id": "700", "instructor": "One"},
                        {"previous_student_subject_id": "700", "instructor": "Two"},
                    ],
                    "Duplicate previous-subject entries",
                ),
                ([], "Keep all recorded previous subjects"),
                (
                    [{"previous_student_subject_id": "not-an-id", "instructor": "Professor"}],
                    "submitted previous-subject list is invalid",
                ),
                (
                    [{"previous_student_subject_id": "700", "instructor": 123}],
                    "valid previous instructor",
                ),
                (
                    [{"previous_student_subject_id": "700", "instructor": "   "}],
                    "Please enter the previous instructor",
                ),
            ):
                with self.subTest(expected=expected):
                    ok, message = workflow.submit_student_enrollment_request(
                        100, "1st Year", entries
                    )
                    self.assertFalse(ok)
                    self.assertIn(expected, message)


    def test_new_request_insert_maps_duplicate_integrity_conflict(self):
        self.connection.execute("DELETE FROM enrollment_requests WHERE request_id=501")
        self.connection.commit()
        self.connection.execute("""
            CREATE TRIGGER duplicate_request_conflict
            BEFORE INSERT ON enrollment_requests
            BEGIN
                SELECT RAISE(ABORT, 'UNIQUE constraint failed: enrollment_requests.student_record_id');
            END
        """)
        self.connection.commit()
        with patch(
            "BE_EnrollmentRequests._get_classification_missing_subjects",
            return_value={"error": None, "missing": [], "total": 0},
        ):
            ok, message = workflow.submit_student_enrollment_request(
                100, "1st Year", [{
                    "subject_code": "MATH101", "instructor": "Professor",
                    "school_year_start": "2024", "school_year_end": "2025",
                    "semester": "First Semester",
                }],
            )
        self.assertFalse(ok)
        self.assertIn("Duplicate enrollment submissions are not allowed", message)

    def test_new_request_subject_write_reports_operational_database_error(self):
        self.connection.execute("DELETE FROM enrollment_requests WHERE request_id=501")
        self.connection.commit()
        self.connection.execute("""
            CREATE TRIGGER fail_request_subject_insert
            BEFORE INSERT ON enrollment_request_subjects
            BEGIN
                SELECT no_such_test_function();
            END
        """)
        self.connection.commit()
        with patch(
            "BE_EnrollmentRequests._get_classification_missing_subjects",
            return_value={"error": None, "missing": [], "total": 0},
        ):
            ok, message = workflow.submit_student_enrollment_request(
                100, "1st Year", [{
                    "subject_code": "MATH101", "instructor": "Professor",
                    "school_year_start": "2024", "school_year_end": "2025",
                    "semester": "First Semester",
                }],
            )
        self.assertFalse(ok)
        self.assertIn("Database error", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
