"""Cross-module Hypothesis properties for the MPC Enrollment System.

These tests focus on deterministic validation and normalization contracts.
They do not connect to or modify the application's real SQLite database.
Run together with the existing suite using: python -m pytest -q
"""

import unittest
from unittest.mock import patch

from hypothesis import given, settings, strategies as st

from BE_AccountLifecycle import (
    ACCOUNT_STATUSES,
    ACADEMIC_STATUSES,
    set_account_status,
    set_student_academic_status,
)
from BE_Email import is_mpc_email, normalize_mpc_email
from BE_Login import validate_password_strength, verify_password
from BE_ProgramChairRules import _normalize_subject_reference


SAFE_SETTINGS = settings(max_examples=100, deadline=None)


class HypothesisEmailProperties(unittest.TestCase):
    @SAFE_SETTINGS
    @given(
        local=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._+-",
            min_size=1,
            max_size=40,
        )
    )
    def test_official_email_normalization_is_case_insensitive(self, local):
        email = f"{local}@MPC.EDU.PH"
        normalized = normalize_mpc_email(email)
        self.assertEqual(normalized, f"{local.lower()}@mpc.edu.ph")
        self.assertTrue(is_mpc_email(email))

    @SAFE_SETTINGS
    @given(
        email=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@._+- ",
            min_size=0,
            max_size=60,
        ).filter(lambda value: not (
            value.strip().lower().endswith("@mpc.edu.ph")
            and value.strip().count("@") == 1
            and value.strip().split("@", 1)[0]
        ))
    )
    def test_non_mpc_or_malformed_email_is_rejected(self, email):
        self.assertIsNone(normalize_mpc_email(email))
        self.assertFalse(is_mpc_email(email))


class HypothesisPasswordProperties(unittest.TestCase):
    @SAFE_SETTINGS
    @given(
        upper=st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
        lower=st.sampled_from("abcdefghijklmnopqrstuvwxyz"),
        digit=st.sampled_from("0123456789"),
        suffix=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            min_size=5,
            max_size=30,
        ),
    )
    def test_password_with_all_required_character_classes_is_accepted(
        self, upper, lower, digit, suffix
    ):
        password = upper + lower + digit + suffix
        valid, message = validate_password_strength(password)
        self.assertTrue(valid, message)
        self.assertEqual(message, "")

    @SAFE_SETTINGS
    @given(
        password=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyz0123456789",
            min_size=0,
            max_size=100,
        )
    )
    def test_password_without_uppercase_is_rejected(self, password):
        valid, message = validate_password_strength(password)
        self.assertFalse(valid)
        if len(password) < 8:
            self.assertIn("at least 8 characters", message)
        else:
            self.assertIn("uppercase", message)

    @SAFE_SETTINGS
    @given(
        malformed=st.one_of(
            st.none(),
            st.integers(),
            st.text(max_size=40).filter(lambda value: "$" not in value),
            st.sampled_from(["$", "not-a-hash", "zz$zz", "00$00"]),
        )
    )
    def test_malformed_password_hash_never_authenticates(self, malformed):
        self.assertFalse(verify_password("AnyPassword123", malformed))


class HypothesisAccountLifecycleProperties(unittest.TestCase):
    @SAFE_SETTINGS
    @given(
        status=st.text(min_size=0, max_size=40).filter(
            lambda value: value not in ACCOUNT_STATUSES
        )
    )
    def test_invalid_account_status_is_rejected_before_database_access(self, status):
        with patch("BE_AccountLifecycle.connect_db") as connect:
            result = set_account_status(1, 2, status)
        self.assertEqual(result, (False, "Invalid account status."))
        connect.assert_not_called()

    @SAFE_SETTINGS
    @given(
        status=st.text(min_size=0, max_size=50).filter(
            lambda value: value not in ACADEMIC_STATUSES
        )
    )
    def test_invalid_academic_status_is_rejected_before_database_access(self, status):
        with patch("BE_AccountLifecycle.connect_db") as connect:
            result = set_student_academic_status(1, 2, status)
        self.assertEqual(result, (False, "Invalid academic status."))
        connect.assert_not_called()


class HypothesisProgramChairNormalizationProperties(unittest.TestCase):
    @SAFE_SETTINGS
    @given(value=st.text(max_size=100))
    def test_subject_reference_normalization_is_idempotent(self, value):
        normalized = _normalize_subject_reference(value)
        self.assertEqual(_normalize_subject_reference(normalized), normalized)
        self.assertTrue(all(
            character.isascii() and character.isalnum()
            for character in normalized
        ))

    @SAFE_SETTINGS
    @given(
        prefix=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            min_size=1,
            max_size=20,
        ),
        separator=st.sampled_from([" ", "-", "_", ".", "/", ":"]),
        suffix=st.text(
            alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            min_size=1,
            max_size=20,
        ),
    )
    def test_subject_reference_ignores_formatting_separators(
        self, prefix, separator, suffix
    ):
        self.assertEqual(
            _normalize_subject_reference(prefix + separator + suffix),
            (prefix + suffix).upper(),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
