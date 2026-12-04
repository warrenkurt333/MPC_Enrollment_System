"""Tests for Registrar enrollment-request document aggregation."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as workflow


class EnrollmentRequestDocumentsTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:request_documents_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT
            );
            CREATE TABLE students (
                student_record_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                student_id TEXT,
                program TEXT,
                year_level TEXT
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY,
                school_year TEXT,
                semester TEXT
            );
            CREATE TABLE enrollment_requests (
                request_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER
            );
            CREATE TABLE enrollments (
                enrollment_id INTEGER PRIMARY KEY,
                student_record_id INTEGER,
                academic_period_id INTEGER
            );

            INSERT INTO users VALUES (10, 'Sample Student');
            INSERT INTO students
                VALUES (20, 10, '2026-0001', 'BSCpE', '2nd Year');
            INSERT INTO academic_periods
                VALUES (30, '2026-2027', 'First Semester');
            INSERT INTO enrollment_requests VALUES (40, 20, 30);
        """)
        self.anchor.commit()
        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.connection_patcher.start()
        self.addCleanup(self.connection_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def _patch_document_sources(self, eaf_result=(True, {"eaf_id": 70})):
        curriculum_patcher = patch(
            "BE_Curriculum.get_student_curriculum_grades",
            return_value=[("MATH101", "College Algebra")],
        )
        enrolled_date_patcher = patch(
            "BE_Curriculum.get_student_enrolled_date",
            return_value="2026-12-01",
        )
        eaf_patcher = patch(
            "BE_EAF.get_eaf_details",
            return_value=eaf_result,
        )
        return curriculum_patcher, enrolled_date_patcher, eaf_patcher

    def test_returns_details_error_without_opening_document_database(self):
        with patch(
            "BE_EnrollmentRequests.get_enrollment_request_details",
            return_value=(False, "Access denied."),
        ), patch("BE_EnrollmentRequests.connect_db") as connect:
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertFalse(ok)
        self.assertEqual(result, "Access denied.")
        connect.assert_not_called()

    def test_returns_message_when_student_record_is_missing(self):
        self.anchor.execute("DELETE FROM students WHERE student_record_id = 20")
        self.anchor.commit()
        with patch(
            "BE_EnrollmentRequests.get_enrollment_request_details",
            return_value=(True, {"request": (40,)}),
        ):
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertFalse(ok)
        self.assertEqual(result, "Student record for this request was not found.")

    def test_returns_database_error_when_document_query_fails(self):
        self.anchor.execute("DROP TABLE users")
        self.anchor.commit()
        with patch(
            "BE_EnrollmentRequests.get_enrollment_request_details",
            return_value=(True, {"request": (40,)}),
        ):
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertFalse(ok)
        self.assertIn("Unable to load student documents:", result)

    def test_loads_curriculum_and_enrollment_date_without_eaf_when_not_enrolled(self):
        sources = self._patch_document_sources()
        with (
            patch(
                "BE_EnrollmentRequests.get_enrollment_request_details",
                return_value=(True, {"request": (40,)}),
            ),
            sources[0],
            sources[1],
            sources[2] as eaf,
        ):
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertTrue(ok, result)
        self.assertEqual(
            result["student"],
            {
                "user_id": 10,
                "student_id": "2026-0001",
                "program": "BSCpE",
                "year_level": "2nd Year",
                "full_name": "Sample Student",
            },
        )
        self.assertEqual(result["curriculum"], [("MATH101", "College Algebra")])
        self.assertEqual(result["enrolled_date"], "2026-12-01")
        self.assertIsNone(result["eaf"])
        self.assertEqual(result["request_details"], {"request": (40,)})
        eaf.assert_not_called()

    def test_loads_eaf_details_when_enrollment_exists(self):
        self.anchor.execute(
            "INSERT INTO enrollments VALUES (70, 20, 30)"
        )
        self.anchor.commit()
        sources = self._patch_document_sources(eaf_result=(True, {"eaf_id": 70}))
        with (
            patch(
                "BE_EnrollmentRequests.get_enrollment_request_details",
                return_value=(True, {"request": (40,)}),
            ),
            sources[0],
            sources[1],
            sources[2] as eaf,
        ):
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertTrue(ok, result)
        self.assertEqual(result["eaf"], {"eaf_id": 70})
        eaf.assert_called_once_with(5, 70)

    def test_ignores_eaf_not_found_result(self):
        self.anchor.execute(
            "INSERT INTO enrollments VALUES (70, 20, 30)"
        )
        self.anchor.commit()
        sources = self._patch_document_sources(
            eaf_result=(False, "EAF record not found.")
        )
        with (
            patch(
                "BE_EnrollmentRequests.get_enrollment_request_details",
                return_value=(True, {"request": (40,)}),
            ),
            sources[0],
            sources[1],
            sources[2],
        ):
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertTrue(ok, result)
        self.assertIsNone(result["eaf"])

    def test_returns_other_eaf_error(self):
        self.anchor.execute(
            "INSERT INTO enrollments VALUES (70, 20, 30)"
        )
        self.anchor.commit()
        sources = self._patch_document_sources(
            eaf_result=(False, "Registrar assignment is no longer valid.")
        )
        with (
            patch(
                "BE_EnrollmentRequests.get_enrollment_request_details",
                return_value=(True, {"request": (40,)}),
            ),
            sources[0],
            sources[1],
            sources[2],
        ):
            ok, result = workflow.get_enrollment_request_documents(5, 40)

        self.assertFalse(ok)
        self.assertEqual(result, "Registrar assignment is no longer valid.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
