import sqlite3
import unittest

from BE_EnrollmentRequests import _ensure_request_tables


class EnrollmentStatusTransitionTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY);
            CREATE TABLE students (student_record_id INTEGER PRIMARY KEY);
            CREATE TABLE academic_periods (academic_period_id INTEGER PRIMARY KEY);
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER,
                status TEXT NOT NULL
            );
            INSERT INTO users VALUES (1);
            INSERT INTO students VALUES (1);
            INSERT INTO academic_periods VALUES (1);
            INSERT INTO enrollments VALUES (1, 1, 1, 'Pending');
        """)
        _ensure_request_tables(self.connection.cursor())
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (student_record_id, academic_period_id, student_type, status)
            VALUES (1, 1, 'Regular', 'Pending Verification')
        """)
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def transition_request(self, new_status):
        self.connection.execute(
            "UPDATE enrollment_requests SET status = ? WHERE request_id = 1",
            (new_status,)
        )

    def test_valid_request_workflow_transitions_are_allowed(self):
        transitions = (
            ("Pending Verification", "Pending Grades"),
            ("Pending Grades", "Previous Grades Encoded"),
            ("Previous Grades Encoded", "Program Chair Verified"),
            ("Program Chair Verified", "Subjects Assigned"),
            ("Subjects Assigned", "Grades Encoded"),
            ("Grades Encoded", "Grades Released"),
        )
        for old_status, new_status in transitions:
            self.connection.execute(
                "UPDATE enrollment_requests SET status = ? WHERE request_id = 1",
                (old_status,)
            )
            self.transition_request(new_status)
            self.assertEqual(
                self.connection.execute(
                    "SELECT status FROM enrollment_requests WHERE request_id = 1"
                ).fetchone()[0],
                new_status
            )

    def test_only_correction_can_be_resubmitted(self):
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'For Correction' WHERE request_id = 1"
        )
        self.transition_request("Pending Verification")
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 1"
            ).fetchone()[0],
            "Pending Verification",
        )

        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Rejected' WHERE request_id = 1"
        )
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "Invalid enrollment request status transition"
        ):
            self.transition_request("Pending Verification")

    def test_rejected_request_is_terminal(self):
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Rejected' WHERE request_id = 1"
        )
        for attempted_status in ("Pending Verification", "For Correction", "Pending Grades"):
            with self.subTest(status=attempted_status):
                with self.assertRaisesRegex(
                    sqlite3.IntegrityError,
                    "Invalid enrollment request status transition",
                ):
                    self.transition_request(attempted_status)

        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollment_requests WHERE request_id = 1"
            ).fetchone()[0],
            "Rejected",
        )

    def test_invalid_request_transition_is_rejected(self):
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "Invalid enrollment request status transition"
        ):
            self.transition_request("Grades Released")


    def test_cannot_skip_grade_encoding_stage(self):
        for status in (
            "Pending Grades",
            "Previous Grades Encoded",
            "Program Chair Verified",
            "Subjects Assigned",
        ):
            self.connection.execute(
                "UPDATE enrollment_requests SET status = ? WHERE request_id = 1",
                (status,)
            )
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "Invalid enrollment request status transition"
        ):
            self.connection.execute(
                "UPDATE enrollment_requests SET status = 'Grades Released' WHERE request_id = 1"
            )

    def test_same_request_status_is_allowed(self):
        self.transition_request("Pending Verification")

    def test_valid_enrollment_transitions_are_allowed(self):
        self.connection.execute(
            "UPDATE enrollments SET status = 'For Assessment' WHERE enrollment_id = 1"
        )
        self.connection.execute(
            "UPDATE enrollments SET status = 'Enrolled' WHERE enrollment_id = 1"
        )

    def test_invalid_enrollment_transition_is_rejected(self):
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "Invalid enrollment status transition"
        ):
            self.connection.execute(
                "UPDATE enrollments SET status = 'Enrolled' WHERE enrollment_id = 1"
            )

    def test_new_enrollment_cannot_start_as_enrolled(self):
        with self.assertRaisesRegex(
            sqlite3.IntegrityError, "Enrollments must start at Pending or For Assessment"
        ):
            self.connection.execute(
                "INSERT INTO enrollments (enrollment_id, status) VALUES (2, 'Enrolled')"
            )

    def test_new_enrollment_requires_program_chair_verified_request(self):
        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "Enrollment requires a Program Chair verified request",
        ):
            self.connection.execute("""
                INSERT INTO enrollments
                    (enrollment_id, student_record_id, academic_period_id, status)
                VALUES (2, 1, 1, 'For Assessment')
            """)

        for status in (
            "Pending Grades",
            "Previous Grades Encoded",
            "Program Chair Verified",
        ):
            self.connection.execute(
                "UPDATE enrollment_requests SET status = ? WHERE request_id = 1",
                (status,),
            )
        self.connection.execute("""
            INSERT INTO enrollments
                (enrollment_id, student_record_id, academic_period_id, status)
            VALUES (2, 1, 1, 'For Assessment')
        """)
        self.assertEqual(
            self.connection.execute(
                "SELECT status FROM enrollments WHERE enrollment_id = 2"
            ).fetchone()[0],
            "For Assessment",
        )

    def test_database_blocks_duplicate_request_for_same_student_period(self):
        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "Duplicate enrollment request for academic period",
        ):
            self.connection.execute("""
                INSERT INTO enrollment_requests
                    (student_record_id, academic_period_id, student_type, status)
                VALUES (1, 1, 'Regular', 'Pending Verification')
            """)

    def test_database_blocks_request_period_reassignment_collision(self):
        self.connection.execute("""
            INSERT INTO enrollment_requests
                (student_record_id, academic_period_id, student_type, status)
            VALUES (2, 1, 'Regular', 'Pending Verification')
        """)
        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "Duplicate enrollment request for academic period",
        ):
            self.connection.execute("""
                UPDATE enrollment_requests
                SET student_record_id = 1, academic_period_id = 1
                WHERE student_record_id = 2
            """)

    def test_new_request_cannot_start_after_student_submission(self):
        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "Enrollment requests must start at Pending Verification",
        ):
            self.connection.execute("""
                INSERT INTO enrollment_requests
                    (student_record_id, academic_period_id, student_type, status)
                VALUES (1, 1, 'Regular', 'Program Chair Verified')
            """)

    def test_existing_triggers_are_recreated_with_current_rules(self):
        self.connection.execute("DROP TRIGGER validate_enrollment_request_status_transition")
        self.connection.executescript("""
            CREATE TRIGGER validate_enrollment_request_status_transition
            BEFORE UPDATE OF status ON enrollment_requests
            BEGIN
                SELECT RAISE(ABORT, 'stale trigger');
            END;
        """)
        _ensure_request_tables(self.connection.cursor())
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Pending Grades' WHERE request_id = 1"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
