"""Regression tests for DROP in the Registrar previous-grades queue."""
import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class _OpenConnection:
    """Keep the in-memory connection inspectable after workflow.close()."""

    def __init__(self, connection):
        self._connection = connection

    def cursor(self):
        return self._connection.cursor()

    def commit(self):
        return self._connection.commit()

    def rollback(self):
        return self._connection.rollback()

    def close(self):
        pass


class PreviousGradeDropTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT NOT NULL DEFAULT 'Active'
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE TABLE enrollment_request_subjects (
                request_subject_id INTEGER PRIMARY KEY,
                request_id INTEGER NOT NULL,
                previous_grade TEXT,
                grade_encoded_by INTEGER,
                grade_encoded_at TEXT,
                previous_grade_released INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users(user_id, role) VALUES (7, 'Registrar');
            INSERT INTO enrollment_requests VALUES (20, 30, 'Pending Grades');
            INSERT INTO enrollment_request_subjects VALUES (101, 20, NULL, NULL, NULL, 0);
            INSERT INTO enrollment_request_subjects VALUES (102, 20, NULL, NULL, NULL, 0);
        """)
        self.connection_proxy = _OpenConnection(self.connection)

    def tearDown(self):
        self.connection.close()

    def save(self, grades):
        with patch.object(workflow, "connect_db", return_value=self.connection_proxy), \
             patch.object(workflow, "_ensure_request_tables"), \
             patch.object(workflow, "registrar_can_access_student", return_value=(True, "")):
            return workflow.save_previous_subject_grades(7, 20, grades)

    def test_drop_is_an_approved_previous_grade_and_is_saved(self):
        self.assertIn("DROP", workflow.APPROVED_PREVIOUS_GRADES)
        success, message = self.save({"101": "DROP", "102": "2.00"})
        self.assertTrue(success, message)
        rows = self.connection.execute(
            "SELECT request_subject_id, previous_grade, grade_encoded_by "
            "FROM enrollment_request_subjects WHERE request_id = 20 "
            "ORDER BY request_subject_id"
        ).fetchall()
        self.assertEqual(rows, [(101, "DROP", 7), (102, "2.00", 7)])
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 20"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

    def test_encoded_drop_can_be_replaced_with_any_approved_grade(self):
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Previous Grades Encoded' "
            "WHERE request_id = 20"
        )
        self.connection.execute(
            "UPDATE enrollment_request_subjects SET previous_grade = 'DROP' "
            "WHERE request_subject_id = 101"
        )
        success, message = self.save({"101": "INC", "102": ""})
        self.assertTrue(success, message)
        grade = self.connection.execute(
            "SELECT previous_grade FROM enrollment_request_subjects "
            "WHERE request_subject_id = 101"
        ).fetchone()[0]
        self.assertEqual(grade, "INC")
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 20"
        ).fetchone()[0]
        self.assertEqual(status, "Previous Grades Encoded")

    def test_encoded_non_drop_grade_cannot_be_changed(self):
        self.connection.execute(
            "UPDATE enrollment_requests SET status = 'Previous Grades Encoded' "
            "WHERE request_id = 20"
        )
        self.connection.execute(
            "UPDATE enrollment_request_subjects SET previous_grade = '2.00' "
            "WHERE request_subject_id = 101"
        )
        success, message = self.save({"101": "3.00", "102": ""})
        self.assertFalse(success)
        self.assertIn("only subjects currently marked drop", message.lower())
        grade = self.connection.execute(
            "SELECT previous_grade FROM enrollment_request_subjects "
            "WHERE request_subject_id = 101"
        ).fetchone()[0]
        self.assertEqual(grade, "2.00")

    def test_drop_is_saved_but_missing_grades_remain_pending(self):
        success, message = self.save({"101": "DROP", "102": ""})
        self.assertTrue(success, message)
        rows = self.connection.execute(
            "SELECT previous_grade FROM enrollment_request_subjects "
            "WHERE request_id = 20 ORDER BY request_subject_id"
        ).fetchall()
        self.assertEqual(rows, [("DROP",), (None,)])
        status = self.connection.execute(
            "SELECT status FROM enrollment_requests WHERE request_id = 20"
        ).fetchone()[0]
        self.assertEqual(status, "Pending Grades")
        self.assertIn("remain in Pending Grades", message)


if __name__ == "__main__":
    unittest.main()
