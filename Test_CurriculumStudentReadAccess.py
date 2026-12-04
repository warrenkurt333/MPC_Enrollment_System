import sqlite3
import unittest
from unittest.mock import patch

from BE_Curriculum import (
    get_student_curriculum_grades,
    get_student_enrolled_date,
)


class CurriculumStudentReadAccessTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:curriculum_student_reads_{id(self)}?mode=memory&cache=shared"
        self.connection = sqlite3.connect(self.db_uri, uri=True)
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                program TEXT NOT NULL
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_assessments (
                assessment_id INTEGER PRIMARY KEY,
                enrollment_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                released_at TEXT
            );

            INSERT INTO users VALUES (100, 'Student', 'Active');
            INSERT INTO students VALUES (10, 100, 'BSCpE');
            INSERT INTO enrollments VALUES
                (201, 10, 'Enrolled'),
                (202, 10, 'Enrolled'),
                (203, 10, 'For Assessment');
        """)
        self.connection.commit()

        def open_test_connection(*args, **kwargs):
            return sqlite3.connect(self.db_uri, uri=True)

        patcher = patch(
            "BE_Curriculum.connect_db",
            side_effect=open_test_connection,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.connection.close()

    def test_returns_date_of_latest_released_eaf(self):
        self.connection.executescript("""
            INSERT INTO enrollment_assessments VALUES
                (301, 201, 'Released', '2026-01-15 09:30:00'),
                (302, 202, 'Released', '2026-06-20 14:45:00'),
                (303, 203, 'Released', '2026-12-01 10:00:00');
        """)
        self.connection.commit()

        self.assertEqual(get_student_enrolled_date(100), "2026-06-20")

    def test_ignores_draft_and_unreleased_assessments(self):
        self.connection.execute("""
            INSERT INTO enrollment_assessments VALUES
                (301, 201, 'Draft', '2026-11-30 09:00:00'),
                (302, 202, 'Released', NULL)
        """)
        self.connection.commit()

        self.assertEqual(get_student_enrolled_date(100), "Not yet enrolled")

    def test_returns_not_yet_enrolled_when_no_released_eaf_exists(self):
        self.assertEqual(get_student_enrolled_date(100), "Not yet enrolled")

    def test_inactive_student_is_blocked_unless_allow_inactive_is_true(self):
        self.connection.execute(
            "UPDATE users SET account_status = 'Inactive' WHERE user_id = 100"
        )
        self.connection.execute("""
            INSERT INTO enrollment_assessments VALUES
                (301, 201, 'Released', '2026-08-12 08:00:00')
        """)
        self.connection.commit()

        self.assertEqual(get_student_enrolled_date(100), "Not yet enrolled")
        self.assertEqual(
            get_student_enrolled_date(100, allow_inactive=True),
            "2026-08-12",
        )

    def test_returns_unavailable_when_enrollment_date_query_fails(self):
        broken_connection = sqlite3.connect(":memory:")
        with patch(
            "BE_Curriculum.connect_db",
            return_value=broken_connection,
        ):
            self.assertEqual(get_student_enrolled_date(100), "Unavailable")

    def test_curriculum_grades_returns_empty_when_query_fails(self):
        broken_connection = sqlite3.connect(":memory:")
        with patch(
            "BE_Curriculum.connect_db",
            return_value=broken_connection,
        ):
            self.assertEqual(
                get_student_curriculum_grades(
                    100,
                    "BSCpE",
                    allow_inactive=True,
                ),
                [],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
