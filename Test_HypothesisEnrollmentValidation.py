"""Property-based tests for enrollment input and grade validation."""

import unittest
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

from BE_EnrollmentRequests import submit_student_enrollment_request
from BE_Grades import _is_passing_grade


class HypothesisEnrollmentValidationTests(unittest.TestCase):
    """Check generated enrollment inputs and grade values."""

    @settings(max_examples=60, deadline=None)
    @given(
        student_type=st.text(min_size=0, max_size=40).filter(
            lambda value: value.strip()
            not in {"1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"}
        )
    )
    def test_rejects_unsupported_student_classifications(self, student_type):
        with patch("BE_EnrollmentRequests.connect_db") as connect:
            success, message = submit_student_enrollment_request(
                100, student_type, []
            )

        self.assertFalse(success)
        self.assertIn("Select 1st Year", message)
        connect.assert_not_called()

    @settings(max_examples=60, deadline=None)
    @given(
        subject_entries=st.one_of(
            st.none(),
            st.booleans(),
            st.integers(),
            st.floats(allow_nan=False, allow_infinity=False),
            st.text(max_size=40),
            st.dictionaries(st.text(max_size=8), st.integers(), max_size=3),
        )
    )
    def test_rejects_non_list_or_tuple_subject_entries(self, subject_entries):
        with patch("BE_EnrollmentRequests.connect_db") as connect:
            success, message = submit_student_enrollment_request(
                100, "1st Year", subject_entries
            )

        self.assertFalse(success)
        self.assertEqual(
            message,
            "The submitted previous-subject list is invalid.",
        )
        connect.assert_not_called()

    @settings(max_examples=100, deadline=None)
    @given(
        grade=st.decimals(
            min_value="1.00",
            max_value="3.00",
            places=3,
            allow_nan=False,
            allow_infinity=False,
        )
    )
    def test_accepts_finite_numeric_grades_in_passing_range(self, grade):
        self.assertTrue(_is_passing_grade(str(grade)))

    @settings(max_examples=100, deadline=None)
    @given(
        grade=st.one_of(
            st.decimals(
                min_value="-100.00",
                max_value="0.99",
                places=2,
                allow_nan=False,
                allow_infinity=False,
            ),
            st.decimals(
                min_value="3.01",
                max_value="100.00",
                places=2,
                allow_nan=False,
                allow_infinity=False,
            ),
            st.sampled_from(["", "ABC", "INC", "5.00", "NaN", "Infinity", None]),
        )
    )
    def test_rejects_non_passing_or_non_numeric_grades(self, grade):
        self.assertFalse(_is_passing_grade(grade))


if __name__ == "__main__":
    unittest.main(verbosity=2)
