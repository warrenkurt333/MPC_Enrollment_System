"""Property-based tests for enrollment workflow status invariants."""

import sqlite3
import unittest

from hypothesis import given, settings, strategies as st

from BE_EnrollmentRequests import _ensure_request_tables, REQUEST_STATUSES


def _build_workflow_database():
    """Create an isolated in-memory database with production workflow triggers."""
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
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
    """)
    _ensure_request_tables(connection.cursor())
    connection.execute("""
        INSERT INTO enrollment_requests
            (student_record_id, academic_period_id, student_type, status)
        VALUES (1, 1, 'Regular', 'Pending Verification')
    """)
    connection.commit()
    return connection


WORKFLOW_STATUS_INPUTS = st.one_of(
    st.sampled_from(REQUEST_STATUSES),
    st.text(max_size=40),
)


class HypothesisEnrollmentProcessingTests(unittest.TestCase):
    """Generate status values and verify terminal workflow protections."""

    @settings(max_examples=80, deadline=None)
    @given(next_status=WORKFLOW_STATUS_INPUTS)
    def test_rejected_request_cannot_return_to_another_status(self, next_status):
        connection = _build_workflow_database()
        self.addCleanup(connection.close)

        connection.execute("""
            UPDATE enrollment_requests
            SET status = 'Rejected'
            WHERE request_id = 1
        """)
        connection.commit()

        if next_status == "Rejected":
            connection.execute("""
                UPDATE enrollment_requests SET status = ?
                WHERE request_id = 1
            """, (next_status,))
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM enrollment_requests WHERE request_id = 1"
                ).fetchone()[0],
                "Rejected",
            )
        else:
            with self.assertRaisesRegex(
                sqlite3.IntegrityError,
                "Invalid enrollment request status transition",
            ):
                connection.execute("""
                    UPDATE enrollment_requests SET status = ?
                    WHERE request_id = 1
                """, (next_status,))

            self.assertEqual(
                connection.execute(
                    "SELECT status FROM enrollment_requests WHERE request_id = 1"
                ).fetchone()[0],
                "Rejected",
            )

    @settings(max_examples=80, deadline=None)
    @given(next_status=WORKFLOW_STATUS_INPUTS)
    def test_enrolled_record_cannot_return_to_another_status(self, next_status):
        connection = _build_workflow_database()
        self.addCleanup(connection.close)

        connection.execute("""
            UPDATE enrollment_requests SET status = 'Pending Grades'
            WHERE request_id = 1
        """)
        connection.execute("""
            UPDATE enrollment_requests SET status = 'Previous Grades Encoded'
            WHERE request_id = 1
        """)
        connection.execute("""
            UPDATE enrollment_requests SET status = 'Program Chair Verified'
            WHERE request_id = 1
        """)
        connection.execute("""
            INSERT INTO enrollments
                (enrollment_id, student_record_id, academic_period_id, status)
            VALUES (1, 1, 1, 'Pending')
        """)
        connection.execute("""
            UPDATE enrollments SET status = 'For Assessment'
            WHERE enrollment_id = 1
        """)
        connection.execute("""
            UPDATE enrollments SET status = 'Enrolled'
            WHERE enrollment_id = 1
        """)
        connection.commit()

        if next_status == "Enrolled":
            connection.execute("""
                UPDATE enrollments SET status = ?
                WHERE enrollment_id = 1
            """, (next_status,))
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM enrollments WHERE enrollment_id = 1"
                ).fetchone()[0],
                "Enrolled",
            )
        else:
            with self.assertRaisesRegex(
                sqlite3.IntegrityError,
                "Invalid enrollment status transition",
            ):
                connection.execute("""
                    UPDATE enrollments SET status = ?
                    WHERE enrollment_id = 1
                """, (next_status,))

            self.assertEqual(
                connection.execute(
                    "SELECT status FROM enrollments WHERE enrollment_id = 1"
                ).fetchone()[0],
                "Enrolled",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
