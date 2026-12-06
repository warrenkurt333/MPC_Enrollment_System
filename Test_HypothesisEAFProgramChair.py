"""Property-based tests for EAF money validation and Program Chair semester rules.

These tests exercise pure validation/normalization helpers and never touch the
application's persistent SQLite database.
"""

from decimal import Decimal

import unittest

from hypothesis import given, settings, strategies as st

from BE_EAF import _money
from BE_ProgramChair import (
    _normalize_semester,
    _subject_semester_violations,
)


SAFE_SETTINGS = settings(max_examples=120, deadline=None)


class HypothesisEAFMoneyProperties(unittest.TestCase):
    @SAFE_SETTINGS
    @given(
        amount=st.decimals(
            min_value=Decimal("0"),
            max_value=Decimal("1000000000"),
            places=4,
            allow_nan=False,
            allow_infinity=False,
        )
    )
    def test_nonnegative_finite_amounts_are_rounded_to_two_decimal_places(
        self, amount
    ):
        result = _money(amount, "Fee amount")
        self.assertEqual(result, amount.quantize(Decimal("0.01")))
        self.assertEqual(result.as_tuple().exponent, -2)
        self.assertGreaterEqual(result, Decimal("0"))

    @SAFE_SETTINGS
    @given(
        amount=st.decimals(
            min_value=Decimal("-1000000000"),
            max_value=Decimal("-0.0001"),
            places=4,
            allow_nan=False,
            allow_infinity=False,
        )
    )
    def test_negative_amounts_are_always_rejected(self, amount):
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            _money(amount, "Fee amount")

    @SAFE_SETTINGS
    @given(
        value=st.sampled_from(["NaN", "Infinity", "-Infinity", "sNaN"])
    )
    def test_non_finite_amount_strings_are_rejected(self, value):
        with self.assertRaisesRegex(ValueError, "must be a finite amount"):
            _money(value, "Fee amount")

    @SAFE_SETTINGS
    @given(value=st.text(max_size=40).filter(
        lambda item: not _is_decimal_text(item)
    ))
    def test_unparseable_amounts_are_rejected(self, value):
        with self.assertRaisesRegex(ValueError, "must be a valid amount"):
            _money(value, "Fee amount")


def _is_decimal_text(value):
    try:
        Decimal(value.strip() or "0")
        return True
    except Exception:
        return False


class HypothesisProgramChairSemesterProperties(unittest.TestCase):
    @SAFE_SETTINGS
    @given(
        alias=st.sampled_from([
            "1st Semester", "1st Sem", "First Semester", "First Sem",
            "firstsemester", "FIRSTSEMESTER", "FIRSTSEM",
        ])
    )
    def test_first_semester_aliases_normalize_to_same_value(self, alias):
        self.assertEqual(_normalize_semester(alias), "firstsemester")

    @SAFE_SETTINGS
    @given(
        alias=st.sampled_from([
            "2nd Semester", "2nd Sem", "Second Semester", "Second Sem",
            "secondsemester", "SECONDSEMESTER", "SECONDSEM",
        ])
    )
    def test_second_semester_aliases_normalize_to_same_value(self, alias):
        self.assertEqual(_normalize_semester(alias), "secondsemester")

    @SAFE_SETTINGS
    @given(
        academic_period=st.sampled_from([
            "1st Semester", "1st Sem", "First Semester", "First Sem",
        ]),
        subject_semester=st.sampled_from([
            "1st Semester", "1st Sem", "First Semester", "First Sem",
        ]),
        subject_code=st.text(
            alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-",
            min_size=1,
            max_size=12,
        ),
    )
    def test_equivalent_semester_aliases_never_create_violations(
        self, academic_period, subject_semester, subject_code
    ):
        violations = _subject_semester_violations(
            academic_period,
            [{"semester": subject_semester, "subject_code": subject_code}],
        )
        self.assertEqual(violations, [])

    @SAFE_SETTINGS
    @given(
        subject_code=st.text(
            alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-",
            min_size=1,
            max_size=12,
        )
    )
    def test_first_and_second_semester_mismatch_is_reported(self, subject_code):
        violations = _subject_semester_violations(
            "First Semester",
            [{"semester": "Second Semester", "subject_code": subject_code}],
        )
        self.assertEqual(len(violations), 1)
        self.assertIn(subject_code, violations[0])

    @SAFE_SETTINGS
    @given(subjects=st.lists(
        st.fixed_dictionaries({
            "semester": st.sampled_from([
                "2nd Semester", "2nd Sem", "Second Semester", "Second Sem",
            ]),
            "subject_code": st.text(
                alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-",
                min_size=1,
                max_size=12,
            ),
        }),
        min_size=0,
        max_size=25,
    ))
    def test_every_wrong_semester_subject_is_reported(self, subjects):
        violations = _subject_semester_violations("First Semester", subjects)
        self.assertEqual(len(violations), len(subjects))
        for subject in subjects:
            self.assertTrue(any(
                subject["subject_code"] in violation
                for violation in violations
            ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
