"""Shared validation for official MPES login email addresses."""
import re

MPC_EMAIL_PATTERN = re.compile(r"[^@\s]+@mpc\.edu\.ph", re.IGNORECASE)


def normalize_mpc_email(email):
    """Return a normalized MPC email, or None when it is not an MPC address."""
    if not isinstance(email, str):
        return None
    normalized = email.strip().lower()
    if not normalized or not MPC_EMAIL_PATTERN.fullmatch(normalized):
        return None
    return normalized


def is_mpc_email(email):
    """Check whether an address belongs to the official MPC email domain."""
    return normalize_mpc_email(email) is not None
