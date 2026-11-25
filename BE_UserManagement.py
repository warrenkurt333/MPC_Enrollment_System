import hashlib
import re
import secrets
import sqlite3

from DB_login import connect_db


def hash_password(password):
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        300000
    )
    return salt.hex() + "$" + password_hash.hex()


def get_program_chair_accounts(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()

        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required!"

        cursor.execute("""
            SELECT u.user_id, u.full_name, u.email, p.program_code
            FROM users u
            JOIN program_chairs pc ON u.user_id = pc.user_id
            JOIN programs p ON pc.program_id = p.program_id
            WHERE u.role = 'Program Chair'
            ORDER BY u.full_name
        """)
        return True, cursor.fetchall()

    finally:
        connection.close()


def reset_program_chair_password(
    admin_user_id,
    program_chair_user_id,
    new_password
):
    if not new_password or len(new_password) < 8:
        return False, "Password must be at least 8 characters!"

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()

        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required!"

        cursor.execute("""
            SELECT u.user_id
            FROM users u
            JOIN program_chairs pc ON u.user_id = pc.user_id
            WHERE u.user_id = ?
              AND u.role = 'Program Chair'
        """, (program_chair_user_id,))

        if cursor.fetchone() is None:
            return False, "Program Chair account not found!"

        password_hash = hash_password(new_password)
        cursor.execute("""
            UPDATE users
            SET password = ?,
                must_change_password = 1,
                security_question = NULL,
                security_answer_hash = NULL
            WHERE user_id = ?
              AND role = 'Program Chair'
        """, (password_hash, program_chair_user_id))

        connection.commit()
        return True, "Program Chair password reset successfully!"

    except Exception as error:
        connection.rollback()
        return False, f"Unable to reset password: {error}"

    finally:
        connection.close()



def get_management_user_role(user_id):
    """Return the role for a valid management dashboard session."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = cursor.fetchone()
        if row is None:
            return False, "Account not found."
        if row[0] not in ("Admin", "Registrar"):
            return False, "Management dashboard access denied."
        return True, row[0]
    finally:
        connection.close()


def get_staff_programs(admin_user_id):
    """List programs for Admin-only Program Chair account assignment."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required."
        cursor.execute(
            "SELECT program_code, program_name FROM programs ORDER BY program_code"
        )
        return True, cursor.fetchall()
    finally:
        connection.close()


def get_staff_accounts(admin_user_id):
    """List Registrar and Program Chair accounts for Admin review."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required."
        cursor.execute("""
            SELECT u.user_id, u.full_name, u.email, u.role,
                   COALESCE(p.program_code, '')
            FROM users u
            LEFT JOIN program_chairs pc ON pc.user_id = u.user_id
            LEFT JOIN programs p ON p.program_id = pc.program_id
            WHERE u.role IN ('Registrar', 'Program Chair')
            ORDER BY u.role, u.full_name
        """)
        return True, cursor.fetchall()
    finally:
        connection.close()


def create_staff_account(
    admin_user_id,
    full_name,
    email,
    password,
    role,
    program_code=None
):
    """Create only Registrar or Program Chair accounts; Admin-only."""
    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    role = (role or "").strip()
    program_code = (program_code or "").strip()

    if not full_name or not email or not password:
        return False, "Please complete all required fields."
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return False, "Please enter a valid school email address."
    if len(password) < 8:
        return False, "Password must be at least 8 characters."
    if role not in ("Registrar", "Program Chair"):
        return False, "Only Registrar and Program Chair accounts can be created here."
    if role == "Program Chair" and not program_code:
        return False, "Select a program for the Program Chair."

    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required."

        program_id = None
        if role == "Program Chair":
            cursor.execute(
                "SELECT program_id FROM programs WHERE program_code = ?",
                (program_code,)
            )
            program = cursor.fetchone()
            if program is None:
                return False, "Selected program does not exist."
            program_id = program[0]

        cursor.execute("""
            INSERT INTO users (
                full_name, email, password, role, must_change_password
            )
            VALUES (?, ?, ?, ?, 1)
        """, (full_name, email, hash_password(password), role))
        new_user_id = cursor.lastrowid

        if role == "Program Chair":
            cursor.execute("""
                INSERT INTO program_chairs (user_id, program_id)
                VALUES (?, ?)
            """, (new_user_id, program_id))

        connection.commit()
        return True, f"{role} account created successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        if role == "Program Chair":
            return False, "Email already exists or this program already has an assigned Program Chair."
        return False, "Email already exists."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to create account: {error}"
    finally:
        connection.close()



def get_staff_accounts_by_role(admin_user_id, staff_role):
    """List only the requested staff role; Admin-only."""
    if staff_role not in ("Registrar", "Program Chair"):
        return False, "Invalid staff role."
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required."
        cursor.execute("""
            SELECT u.user_id, u.full_name, u.email,
                   COALESCE(p.program_code, '')
            FROM users u
            LEFT JOIN program_chairs pc ON pc.user_id = u.user_id
            LEFT JOIN programs p ON p.program_id = pc.program_id
            WHERE u.role = ?
            ORDER BY u.full_name
        """, (staff_role,))
        return True, cursor.fetchall()
    except Exception as error:
        return False, f"Unable to load accounts: {error}"
    finally:
        connection.close()


def update_staff_account(admin_user_id, staff_user_id, staff_role,
                         full_name, email, program_code=None):
    """Update profile and, for Program Chairs, assigned program."""
    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    if staff_role not in ("Registrar", "Program Chair"):
        return False, "Invalid staff role."
    if not full_name or not email:
        return False, "Full name and email are required."
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return False, "Please enter a valid school email address."
    if staff_role == "Program Chair" and not (program_code or "").strip():
        return False, "Select an assigned program."
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required."
        cursor.execute("SELECT user_id FROM users WHERE user_id = ? AND role = ?",
                       (staff_user_id, staff_role))
        if cursor.fetchone() is None:
            return False, f"{staff_role} account not found."
        cursor.execute("""
            UPDATE users SET full_name = ?, email = ?
            WHERE user_id = ? AND role = ?
        """, (full_name, email, staff_user_id, staff_role))
        if staff_role == "Program Chair":
            cursor.execute("SELECT program_id FROM programs WHERE program_code = ?",
                           (program_code.strip(),))
            program = cursor.fetchone()
            if program is None:
                connection.rollback()
                return False, "Selected program does not exist."
            cursor.execute("""
                UPDATE program_chairs SET program_id = ?
                WHERE user_id = ?
            """, (program[0], staff_user_id))
        connection.commit()
        return True, f"{staff_role} account updated successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Email already exists or the selected program already has a Program Chair."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to update account: {error}"
    finally:
        connection.close()


def delete_staff_account(admin_user_id, staff_user_id, staff_role):
    """Delete only the selected staff role; linked records may prevent deletion."""
    if staff_role not in ("Registrar", "Program Chair"):
        return False, "Invalid staff role."
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin":
            return False, "Admin authorization required."
        cursor.execute("SELECT user_id FROM users WHERE user_id = ? AND role = ?",
                       (staff_user_id, staff_role))
        if cursor.fetchone() is None:
            return False, f"{staff_role} account not found."
        cursor.execute("DELETE FROM users WHERE user_id = ? AND role = ?",
                       (staff_user_id, staff_role))
        connection.commit()
        return True, f"{staff_role} account deleted successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, (
            "This account is linked to existing system records and cannot be deleted. "
            "Keep the account to preserve enrollment or grade history."
        )
    except Exception as error:
        connection.rollback()
        return False, f"Unable to delete account: {error}"
    finally:
        connection.close()
