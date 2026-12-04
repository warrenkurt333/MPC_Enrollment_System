"""Focused tests for academic-period and enrollment-control backend functions."""

import sqlite3
import unittest
from unittest.mock import patch

import BE_EnrollmentRequests as enrollment


class EnrollmentControlTests(unittest.TestCase):
    def setUp(self):
        self.db_uri = f"file:enrollment_control_{id(self)}?mode=memory&cache=shared"
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.executescript("""
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                role TEXT NOT NULL,
                account_status TEXT DEFAULT 'Active'
            );
            CREATE TABLE academic_periods (
                academic_period_id INTEGER PRIMARY KEY AUTOINCREMENT,
                school_year TEXT NOT NULL,
                semester TEXT NOT NULL,
                UNIQUE(school_year, semester)
            );
            INSERT INTO users(user_id, role, account_status)
            VALUES
                (1, 'Admin', 'Active'),
                (2, 'Registrar', 'Active'),
                (3, 'Admin', 'Inactive');
            INSERT INTO academic_periods(school_year, semester)
            VALUES ('2026-2027', 'First Semester');
        """)
        self.anchor.commit()

        self.connection_patcher = patch(
            "BE_EnrollmentRequests.connect_db",
            side_effect=lambda: sqlite3.connect(self.db_uri, uri=True),
        )
        self.audit_patcher = patch("BE_EnrollmentRequests.set_audit_actor")
        self.connection_patcher.start()
        self.audit_patcher.start()
        self.addCleanup(self.connection_patcher.stop)
        self.addCleanup(self.audit_patcher.stop)

    def tearDown(self):
        self.anchor.close()

    def _control_row(self):
        return self.anchor.execute("""
            SELECT is_open, academic_period_id, year_levels
            FROM enrollment_control WHERE control_id = 1
        """).fetchone()

    def test_create_academic_period_rejects_blank_school_year(self):
        ok, message = enrollment.create_academic_period(
            1, "   ", "First Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Enter a school year", message)

    def test_create_academic_period_rejects_unsupported_semester(self):
        ok, message = enrollment.create_academic_period(
            1, "2026-2027", "Third Semester"
        )
        self.assertFalse(ok)
        self.assertIn("Select First Semester", message)

    def test_create_academic_period_requires_active_admin(self):
        for user_id in (2, 3, 999):
            with self.subTest(user_id=user_id):
                ok, message = enrollment.create_academic_period(
                    user_id, "2027-2028", "First Semester"
                )
                self.assertFalse(ok)
                self.assertIn("active Admin", message)

        count = self.anchor.execute(
            "SELECT COUNT(*) FROM academic_periods"
        ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_create_academic_period_creates_and_normalizes_values(self):
        ok, result = enrollment.create_academic_period(
            1, " 2027-2028 ", "Second Semester"
        )
        self.assertTrue(ok, result)
        self.assertEqual(result["school_year"], "2027-2028")
        self.assertEqual(result["semester"], "Second Semester")
        self.assertGreater(result["academic_period_id"], 0)

    def test_create_academic_period_is_idempotent_for_duplicate_period(self):
        first_ok, first = enrollment.create_academic_period(
            1, "2026-2027", "First Semester"
        )
        second_ok, second = enrollment.create_academic_period(
            1, "2026-2027", "First Semester"
        )
        self.assertTrue(first_ok, first)
        self.assertTrue(second_ok, second)
        self.assertEqual(
            first["academic_period_id"], second["academic_period_id"]
        )
        count = self.anchor.execute("""
            SELECT COUNT(*) FROM academic_periods
            WHERE school_year = '2026-2027'
              AND semester = 'First Semester'
        """).fetchone()[0]
        self.assertEqual(count, 1)

    def test_control_details_returns_closed_default_and_period_list(self):
        details = enrollment.get_enrollment_control_details()
        self.assertFalse(details["is_open"])
        self.assertIsNone(details["academic_period_id"])
        self.assertEqual(details["year_levels"], ())
        self.assertEqual(len(details["periods"]), 1)
        self.assertEqual(
            details["periods"][0][1:],
            ("2026-2027", "First Semester"),
        )

    def test_set_enrollment_control_requires_active_admin(self):
        for user_id in (2, 3, 999):
            with self.subTest(user_id=user_id):
                ok, message = enrollment.set_enrollment_control(
                    user_id, True, 1, ["1st Year"]
                )
                self.assertFalse(ok)
                self.assertIn("active Admin", message)

    def test_open_enrollment_requires_period_and_valid_year_levels(self):
        cases = [
            (None, ["1st Year"], "Select a school year"),
            (999, ["1st Year"], "does not exist"),
            (1, [], "at least one valid year level"),
            (1, ["5th Year"], "at least one valid year level"),
        ]
        for period_id, years, expected_message in cases:
            with self.subTest(period_id=period_id, years=years):
                ok, message = enrollment.set_enrollment_control(
                    1, True, period_id, years
                )
                self.assertFalse(ok)
                self.assertIn(expected_message, message)

    def test_admin_can_open_enrollment_for_selected_year_levels(self):
        ok, message = enrollment.set_enrollment_control(
            1, True, 1, ["1st Year", "2nd Year", "1st Year"]
        )
        self.assertTrue(ok, message)
        self.assertIn("OPEN", message)
        self.assertEqual(self._control_row(), (1, 1, "1st Year|2nd Year"))

        self.assertTrue(enrollment.get_enrollment_control_status()[0])
        self.assertTrue(
            enrollment.get_enrollment_control_status("first year")[0]
        )
        self.assertTrue(
            enrollment.get_enrollment_control_status("2nd Year")[0]
        )
        self.assertFalse(
            enrollment.get_enrollment_control_status("3rd Year")[0]
        )

    def test_admin_can_close_enrollment_and_clear_year_levels(self):
        opened, open_message = enrollment.set_enrollment_control(
            1, True, 1, ["1st Year"]
        )
        self.assertTrue(opened, open_message)

        closed, close_message = enrollment.set_enrollment_control(
            1, False, 1
        )
        self.assertTrue(closed, close_message)
        self.assertIn("CLOSED", close_message)
        self.assertEqual(self._control_row(), (0, 1, ""))
        self.assertFalse(enrollment.get_enrollment_control_status()[0])

    def test_enrollment_status_returns_closed_when_year_level_is_not_allowed(self):
        ok, message = enrollment.set_enrollment_control(
            1, True, 1, ["4th Year"]
        )
        self.assertTrue(ok, message)

        allowed, _ = enrollment.get_enrollment_control_status("fourth year")
        denied, _ = enrollment.get_enrollment_control_status("1st Year")
        self.assertTrue(allowed)
        self.assertFalse(denied)


if __name__ == "__main__":
    unittest.main(verbosity=2)
