import hashlib
import hmac
import os
import sqlite3

import DB_login
from DB_login import connect_db


def initialize_login_database():
    """Create the application schema on first run without masking an empty DB."""
    database_path = DB_login.DATABASE_PATH

    if os.path.exists(database_path):
        if os.path.getsize(database_path) == 0:
            raise RuntimeError(
                "The configured MPES database file exists but is empty (0 bytes): "
                f"{database_path}. Startup was stopped to protect your data. "
                "Restore a verified database backup before signing in."
            )

        # SQLite automatically rolls back unfinished transactions after an
        # interrupted process. Before running schema migrations or creating
        # tables, verify that the existing database is structurally readable.
        # Never silently recreate or overwrite a damaged database at startup.
        try:
            with sqlite3.connect(database_path, timeout=15.0) as connection:
                result = connection.execute("PRAGMA quick_check").fetchone()
        except sqlite3.DatabaseError as error:
            raise RuntimeError(
                "The MPES database could not be opened safely after startup. "
                "Application initialization was stopped to protect existing data. "
                "Restore a verified backup before trying again."
            ) from error

        if not result or result[0] != "ok":
            detail = result[0] if result else "No integrity-check result returned"
            raise RuntimeError(
                "The MPES database failed its SQLite integrity check: "
                f"{detail}. Startup was stopped to protect existing data. "
                "Restore a verified database backup before signing in."
            )

    DB_login.create_tables()


PASSWORD_ITERATIONS = 300000
SECURITY_ANSWER_ITERATIONS = 300000


def validate_password_strength(password):
    """Require 8+ characters with uppercase, lowercase, and a digit."""
    if not isinstance(password, str) or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not any(character.isupper() for character in password):
        return False, "Password must contain at least one uppercase letter (A-Z)."
    if not any(character.islower() for character in password):
        return False, "Password must contain at least one lowercase letter (a-z)."
    if not any(character.isdigit() for character in password):
        return False, "Password must contain at least one number (0-9)."
    return True, ""


def hash_password(password):
    salt = os.urandom(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS
    )
    return salt.hex() + "$" + hashed.hex()


def verify_password(password, stored_hash):
    try:
        salt_hex, hash_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected_hash = bytes.fromhex(hash_hex)
        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            PASSWORD_ITERATIONS
        )
        return hmac.compare_digest(new_hash, expected_hash)
    except (AttributeError, TypeError, ValueError):
        return False


def hash_security_answer(answer):
    normalized_answer = answer.strip().casefold()
    salt = os.urandom(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        normalized_answer.encode("utf-8"),
        salt,
        SECURITY_ANSWER_ITERATIONS
    )
    return salt.hex() + "$" + hashed.hex()


def login_user(email, password):
    if not email or not password:
        return False, "Please fill in all fields!"

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                user_id, full_name, password, role, email,
                must_change_password, security_question,
                security_answer_hash, COALESCE(account_status, 'Active')
            FROM users
            WHERE email = ? COLLATE NOCASE
              AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
        """, (email.strip(),))

        user = cursor.fetchone()

        if user is None:
            return False, "Invalid email or password. Please check your details and try again."

        (
            user_id, full_name, stored_hash, role, user_email,
            must_change_password, security_question,
            security_answer_hash, account_status
        ) = user

        if account_status != "Active":
            return False, "This account is inactive or suspended. Please contact the system administrator."

        if not verify_password(password, stored_hash):
            return False, "Invalid email or password. Please check your details and try again."

        user_data = {
            "user_id": user_id,
            "full_name": full_name,
            "email": user_email,
            "role": role,
            "program_id": None,
            "program_code": None,
            "must_change_password": bool(must_change_password),
            "recovery_setup_complete": bool(
                security_question and security_answer_hash
            )
        }

        if role == "Student":
            cursor.execute("""
                SELECT student_id, program, year_level
                FROM students
                WHERE user_id = ?
            """, (user_id,))

            student = cursor.fetchone()

            if student is None:
                return False, "Student record not found!"

            user_data["student_id"] = student[0]
            user_data["program"] = student[1]
            user_data["year_level"] = student[2]

        if role == "Program Chair":
            cursor.execute("""
                SELECT programs.program_id, programs.program_code
                FROM program_chairs
                JOIN programs
                ON program_chairs.program_id = programs.program_id
                WHERE program_chairs.user_id = ?
            """, (user_id,))

            program = cursor.fetchone()

            if program is None:
                return False, "No program assigned to this Program Chair!"

            user_data["program_id"] = program[0]
            user_data["program_code"] = program[1]

        return True, user_data

    finally:
        connection.close()


def complete_first_login(user_id, new_password, question, answer):
    if not all([
        str(user_id).strip(),
        new_password,
        question and question.strip(),
        answer and answer.strip()
    ]):
        return False, "Please complete all first-login setup fields."

    password_ok, password_message = validate_password_strength(new_password)
    if not password_ok:
        return False, password_message

    if len(answer.strip()) < 2:
        return False, "Your security answer must contain at least 2 characters."

    password_hash = hash_password(new_password)
    answer_hash = hash_security_answer(answer)

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            UPDATE users
            SET password = ?,
                security_question = ?,
                security_answer_hash = ?,
                must_change_password = 0
            WHERE user_id = ?
              AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
              AND COALESCE(account_status, 'Active') = 'Active'
              AND must_change_password = 1
        """, (
            password_hash,
            question.strip(),
            answer_hash,
            user_id
        ))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "First-login setup is not pending for this account. "
                "Please sign in again."
            )

        connection.commit()
        return True, "Password and account recovery setup completed."

    except Exception as error:
        connection.rollback()
        return False, f"Unable to complete account setup: {error}"

    finally:
        connection.close()


def verify_security_answer(answer, stored_hash):
    try:
        salt_hex, hash_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected_hash = bytes.fromhex(hash_hex)
        normalized_answer = answer.strip().casefold()
        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            normalized_answer.encode("utf-8"),
            salt,
            SECURITY_ANSWER_ITERATIONS
        )
        return hmac.compare_digest(new_hash, expected_hash)
    except (AttributeError, TypeError, ValueError):
        return False


def get_account_security_question(email):
    if not email or not email.strip():
        return False, "Please enter your school email."

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT security_question
            FROM users
            WHERE email = ? COLLATE NOCASE AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
        """, (email.strip(),))
        row = cursor.fetchone()

        if row is None:
            return False, "Unable to verify this account. Check your details or contact the system administrator."

        if not row[0]:
            return False, (
                "Unable to verify this account. Check your details or contact "
                "the system administrator."
            )

        return True, row[0]

    finally:
        connection.close()


def reset_account_password(email, answer, new_password):
    if not all([
        email and email.strip(),
        answer and answer.strip(),
        new_password
    ]):
        return False, "Please complete all fields."

    password_ok, password_message = validate_password_strength(new_password)
    if not password_ok:
        return False, password_message

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT user_id, security_answer_hash
            FROM users
            WHERE email = ? COLLATE NOCASE AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
        """, (email.strip(),))
        row = cursor.fetchone()

        if row is None:
            return False, (
                "Unable to verify this account. Check your details or contact "
                "the system administrator."
            )

        user_id, stored_answer_hash = row

        if not stored_answer_hash or not verify_security_answer(
            answer, stored_answer_hash
        ):
            return False, "Unable to verify this account. Check your details or contact the system administrator."

        password_hash = hash_password(new_password)
        cursor.execute("""
            UPDATE users
            SET password = ?, must_change_password = 0
            WHERE user_id = ? AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
        """, (password_hash, user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Unable to update the password. Please try again."

        connection.commit()
        return True, "Password reset successfully. You may now sign in."

    except Exception as error:
        connection.rollback()
        return False, f"Unable to reset password: {error}"

    finally:
        connection.close()


def change_account_password(user_id, current_password, new_password):
    """Change the authenticated account password after verifying the current one."""
    if not user_id or not current_password or not new_password:
        return False, "Please complete all password fields."

    password_ok, password_message = validate_password_strength(new_password)
    if not password_ok:
        return False, password_message

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT password, role
            FROM users
            WHERE user_id = ?
              AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
              AND COALESCE(account_status, 'Active') = 'Active'
        """, (user_id,))
        account = cursor.fetchone()

        if account is None:
            return False, "Account not found or not authorized."

        stored_hash, _role = account
        if not verify_password(current_password, stored_hash):
            return False, "Current password is incorrect."

        if verify_password(new_password, stored_hash):
            return False, "Your new password must be different from your current password."

        new_hash = hash_password(new_password)
        cursor.execute("""
            UPDATE users
            SET password = ?, must_change_password = 0
            WHERE user_id = ?
              AND role IN ('Student', 'Registrar', 'Program Chair', 'Admin')
              AND COALESCE(account_status, 'Active') = 'Active'
        """, (new_hash, user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Unable to change password. Please try again."

        connection.commit()
        return True, "Password changed successfully."

    except Exception:
        connection.rollback()
        return False, "Unable to change password. Please try again."

    finally:
        connection.close()


# Backward-compatible aliases for older imports.
complete_student_first_login = complete_first_login
get_student_security_question = get_account_security_question
reset_student_password = reset_account_password
