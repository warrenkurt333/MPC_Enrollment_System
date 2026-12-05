"""Hypothesis tests for EAF draft input validation.

These properties exercise save_eaf_draft's validation boundary. Invalid input
must be rejected before the function opens or changes the application database.
"""

from decimal import Decimal, InvalidOperation
from unittest import TestCase
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

import BE_EAF as eaf


SAFE_SETTINGS = settings(max_examples=150, deadline=None)


def _is_valid_decimal_text(value):
    try:
        Decimal(str(value).strip() or "0")
        return True
    except (InvalidOperation, ValueError):
        return False


class HypothesisEAFDraftValidationProperties(TestCase):
    @SAFE_SETTINGS
    @given(
        category=st.text(max_size=40).filter(
            lambda value: value not in eaf.FEE_CATEGORIES
        )
    )
    def test_unsupported_fee_categories_are_rejected_before_database_access(
        self, category
    ):
        with patch.object(
            eaf,
            "connect_db",
            side_effect=AssertionError("Invalid input must not access the database"),
        ):
            saved, message = eaf.save_eaf_draft(
                1,
                1,
                [{
                    "category": category,
                    "description": "Generated fee",
                    "amount": "10.00",
                }],
                upon_enrollment="0.00",
            )

        self.assertFalse(saved)
        self.assertIn("valid fee category", message)

    @SAFE_SETTINGS
    @given(
        total_cents=st.integers(min_value=0, max_value=1_000_000),
        excess_cents=st.integers(min_value=1, max_value=100_000),
    )
    def test_upon_enrollment_above_generated_total_is_always_rejected(
        self, total_cents, excess_cents
    ):
        total = f"{total_cents // 100}.{total_cents % 100:02d}"
        upon_cents = total_cents + excess_cents
        upon = f"{upon_cents // 100}.{upon_cents % 100:02d}"

        with patch.object(
            eaf,
            "connect_db",
            side_effect=AssertionError("Invalid input must not access the database"),
        ):
            saved, message = eaf.save_eaf_draft(
                1,
                1,
                [{
                    "category": "Tuition Fee",
                    "description": "Generated tuition",
                    "amount": total,
                }],
                upon_enrollment=upon,
            )

        self.assertFalse(saved)
        self.assertIn("cannot exceed the total assessment", message)

    @SAFE_SETTINGS
    @given(
        amount=st.text(max_size=40).filter(
            lambda value: not _is_valid_decimal_text(value)
        )
    )
    def test_unparseable_fee_amounts_are_rejected_before_database_access(
        self, amount
    ):
        with patch.object(
            eaf,
            "connect_db",
            side_effect=AssertionError("Invalid input must not access the database"),
        ):
            saved, message = eaf.save_eaf_draft(
                1,
                1,
                [{
                    "category": "Tuition Fee",
                    "description": "Generated tuition",
                    "amount": amount,
                }],
                upon_enrollment="0.00",
            )

        self.assertFalse(saved)
        self.assertIn("must be a valid amount", message)


if __name__ == "__main__":
    import unittest

    unittest.main(verbosity=2)
