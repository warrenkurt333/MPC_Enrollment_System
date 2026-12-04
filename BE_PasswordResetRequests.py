import hashlib
import secrets
import sqlite3
from datetime import datetime, timezone

from DB_login import connect_db


COOLDOWN_DAYS = 14


def _ensure_reset_tables(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_requests (
            request_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            requested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            status TEXT NOT NULL DEFAULT 'Pending',
            processed_at TEXT,
            reset_at TEXT
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_password_reset_requests_status
        ON password_reset_requests(status, requested_at)
    """)
    # Preserve older duplicate requests as history while keeping only the
    # earliest request pending before the unique index is installed.
    cursor.execute("""
        UPDATE password_reset_requests
        SET status = 'Superseded', processed_at = CURRENT_TIMESTAMP
        WHERE status = 'Pending'
          AND request_id NOT IN (
              SELECT MIN(request_id)
              FROM password_reset_requests
              WHERE status = 'Pending'
              GROUP BY user_id
          )
    """)
    # Enforce one pending request per user even when two clients submit at once.
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_password_reset_one_pending_per_user
        ON password_reset_requests(user_id)
        WHERE status = 'Pending'
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_cooldowns (
            user_id INTEGER PRIMARY KEY,
            last_reset_at TEXT NOT NULL
        )
    """)


def request_password_reset(email):
    """Create one pending request; enforce 14 days from the last admin reset."""
    normalized_email = str(email or "").strip().lower()
    if not normalized_email or "@" not in normalized_email:
        return False, "Enter your registered school email first."

    connection = connect_db()
    cursor = connection.cursor()
    user_id = None
    try:
        _ensure_reset_tables(cursor)
        cursor.execute("""
            SELECT user_id, role, COALESCE(account_status, 'Active')
            FROM users WHERE LOWER(TRIM(email)) = ?
        """, (normalized_email,))
        user = cursor.fetchone()
        if not user or user[1] not in ("Student", "Registrar", "Program Chair") or user[2] != "Active":
            connection.commit()
            return True, (
                "If this email belongs to an active account, a reset request "
                "can be submitted. Contact the Admin if no request appears."
            )

        user_id = user[0]
        cursor.execute("""
            SELECT last_reset_at,
                   CAST(julianday(last_reset_at, '+14 days') - julianday('now') AS INTEGER)
            FROM password_reset_cooldowns
            WHERE user_id = ?
        """, (user_id,))
        cooldown = cursor.fetchone()
        if cooldown and cooldown[0]:
            cursor.execute("""
                SELECT (julianday(last_reset_at, '+14 days') - julianday('now')) * 24 * 60 * 60
                FROM password_reset_cooldowns WHERE user_id = ?
            """, (user_id,))
            remaining_seconds = cursor.fetchone()[0]
            if remaining_seconds is not None and remaining_seconds > 0:
                remaining_days = max(1, int((remaining_seconds + 86399) // 86400))
                connection.commit()
                return False, (
                    f"Password reset requests are available again in "
                    f"{remaining_days} day(s). The cooldown is 14 days after "
                    "the last administrator reset."
                )

        cursor.execute("""
            SELECT request_id FROM password_reset_requests
            WHERE user_id = ? AND status = 'Pending'
            ORDER BY request_id DESC LIMIT 1
        """, (user_id,))
        pending = cursor.fetchone()
        if pending:
            connection.commit()
            return True, "Your password reset request is already in the Admin Inbox."

        cursor.execute("""
            INSERT INTO password_reset_requests (user_id, status)
            VALUES (?, 'Pending')
        """, (user_id,))
        connection.commit()
        return True, "Your password reset request was sent to the Admin Inbox."
    except sqlite3.IntegrityError:
        connection.rollback()
        try:
            if user_id is not None:
                cursor.execute("""
                    SELECT request_id FROM password_reset_requests
                    WHERE user_id = ? AND status = 'Pending'
                    ORDER BY request_id DESC LIMIT 1
                """, (user_id,))
                if cursor.fetchone():
                    return True, "Your password reset request is already in the Admin Inbox."
        except sqlite3.Error:
            pass
        return False, "Unable to submit password reset request because of a database integrity conflict."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to submit password reset request: {error}"
    finally:
        connection.close()


def get_password_reset_button_state(email):
    """Return whether the login recovery button is available for this account."""
    normalized_email = str(email or "").strip().lower()
    if not normalized_email or "@" not in normalized_email:
        return True, "Forgot Password?"
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT u.user_id, c.last_reset_at
            FROM users u
            LEFT JOIN password_reset_cooldowns c ON c.user_id = u.user_id
            WHERE LOWER(TRIM(u.email)) = ?
              AND u.role IN ('Student', 'Registrar', 'Program Chair')
              AND COALESCE(u.account_status, 'Active') = 'Active'
        """, (normalized_email,))
        row = cursor.fetchone()
        if not row or not row[1]:
            return True, "Forgot Password?"
        cursor.execute("""
            SELECT (julianday(last_reset_at, '+14 days') - julianday('now')) * 86400
            FROM password_reset_cooldowns WHERE user_id = ?
        """, (row[0],))
        remaining = cursor.fetchone()[0]
        if remaining is None or remaining <= 0:
            return True, "Forgot Password?"
        days = max(1, int((remaining + 86399) // 86400))
        return False, f"Available in {days} day(s)"
    except sqlite3.Error:
        # Fail open for display only; request_password_reset still enforces cooldown.
        return True, "Forgot Password?"
    finally:
        connection.close()


def get_password_reset_requests(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (admin_user_id,))
        admin = cursor.fetchone()
        if not admin or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."
        _ensure_reset_tables(cursor)
        cursor.execute("""
            SELECT r.request_id, u.user_id, u.full_name, u.email, u.role,
                   r.requested_at, r.status
            FROM password_reset_requests r
            JOIN users u ON u.user_id = r.user_id
            WHERE r.status = 'Pending'
            ORDER BY r.requested_at ASC, r.request_id ASC
        """)
        rows = cursor.fetchall()
        connection.commit()
        return True, rows
    except Exception as error:
        connection.rollback()
        return False, f"Unable to load password reset inbox: {error}"
    finally:
        connection.close()


def process_password_reset_request(admin_user_id, request_id, new_password):
    """Reset password and close the request in one database transaction."""
    from BE_Login import validate_password_strength
    ok, message = validate_password_strength(new_password)
    if not ok:
        return False, message

    try:
        request_id = int(request_id)
    except (TypeError, ValueError):
        return False, "Invalid password reset request."

    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (admin_user_id,))
        admin = cursor.fetchone()
        if not admin or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."

        _ensure_reset_tables(cursor)
        cursor.execute("""
            SELECT r.user_id, r.status, u.role
            FROM password_reset_requests r
            JOIN users u ON u.user_id = r.user_id
            WHERE r.request_id = ?
        """, (request_id,))
        request = cursor.fetchone()
        if not request or request[1] != "Pending":
            return False, "This password reset request is no longer pending."
        target_user_id, _status, target_role = request
        if target_role not in ("Student", "Registrar", "Program Chair"):
            return False, "This account is not eligible for password reset."

        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", new_password.encode("utf-8"), salt, 300000
        )
        password_hash = salt.hex() + "$" + digest.hex()
        cursor.execute("""
            UPDATE users
            SET password = ?, must_change_password = 1,
                security_question = NULL, security_answer_hash = NULL
            WHERE user_id = ? AND role IN ('Student', 'Registrar', 'Program Chair')
              AND COALESCE(account_status, 'Active') = 'Active'
        """, (password_hash, target_user_id))
        if cursor.rowcount != 1:
            raise sqlite3.Error("The target account is inactive or unavailable.")

        cursor.execute("""
            INSERT INTO password_reset_cooldowns (user_id, last_reset_at)
            VALUES (?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET last_reset_at = CURRENT_TIMESTAMP
        """, (target_user_id,))
        cursor.execute("""
            UPDATE password_reset_requests
            SET status = 'Completed', processed_at = CURRENT_TIMESTAMP,
                reset_at = CURRENT_TIMESTAMP
            WHERE request_id = ? AND status = 'Pending'
        """, (request_id,))
        if cursor.rowcount != 1:
            raise sqlite3.Error("The reset request was already processed.")

        connection.commit()
        return True, (
            "Password reset successfully. Send the temporary password to the "
            "user through their registered school Gmail. The user must change "
            "the temporary password at next login. A 14-day request cooldown "
            "has started."
        )
    except Exception as error:
        connection.rollback()
        return False, f"Unable to complete password reset: {error}"
    finally:
        connection.close()
