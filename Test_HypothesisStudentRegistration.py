"""Property-based tests for Admin-created student account validation."""

import unittest
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

from BE_AddStudent import add_student


class HypothesisStudentRegistrationTests(unittest.TestCase):
    """Exercise registration input validation with generated values."""

    @settings(max_examples=50, deadline=None)
    @given(
        student_id=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_. ",
            min_size=1,
            max_size=30,
        ).filter(lambda value: bool(value.strip())),
    )
    def test_rejects_non_numeric_student_ids(self, student_id):
        with patch("BE_AddStudent.connect_db") as connect:
            success, message = add_student(
                1,
                student_id,
                "Hypothesis Student",
                "hypothesis@mpc.edu.ph",
                "BSCpE",
                "1st Year",
                "StrongPass2026",
            )

        self.assertFalse(success)
        self.assertEqual(message, "Student ID must contain numbers only.")
        connect.assert_not_called()

    @settings(max_examples=50, deadline=None)
    @given(
        year_level=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -_",
            min_size=1,
            max_size=30,
        ).filter(
            lambda value: value.strip()
            and value.strip()
            not in {"1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"}
        ),
    )
    def test_rejects_unsupported_year_levels(self, year_level):
        with patch("BE_AddStudent.connect_db") as connect:
            success, message = add_student(
                1,
                "123456",
                "Hypothesis Student",
                "hypothesis@mpc.edu.ph",
                "BSCpE",
                year_level,
                "StrongPass2026",
            )

        self.assertFalse(success)
        self.assertEqual(
            message,
            "Select a valid year level or classification.",
        )
        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
