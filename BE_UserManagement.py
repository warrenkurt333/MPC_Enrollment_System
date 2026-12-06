import hashlib
import re
import secrets
import sqlite3

from BE_Email import normalize_mpc_email

from DB_login import connect_db, set_audit_actor
from BE_Login import validate_password_strength
from BE_RegistrarAssignments import (
    ADMIN_ASSIGNABLE_REGISTRAR_SLOTS,
    ensure_registrar_assignment_table,
    get_assignment_reassignment_blockers,
)


def hash_password(password):
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        300000
    )
    return salt.hex() + "$" + password_hash.hex()



def _record_password_reset_cooldown(cursor, target_user_id):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_cooldowns (
            user_id INTEGER PRIMARY KEY,
            last_reset_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        INSERT INTO password_reset_cooldowns (user_id, last_reset_at)
        VALUES (?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET last_reset_at = CURRENT_TIMESTAMP
    """, (target_user_id,))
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
        UPDATE password_reset_requests
        SET status = 'Completed', processed_at = CURRENT_TIMESTAMP,
            reset_at = CURRENT_TIMESTAMP
        WHERE user_id = ? AND status = 'Pending'
    """, (target_user_id,))


def get_program_chair_accounts(admin_user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()

        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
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
    password_ok, password_message = validate_password_strength(new_password)
    if not password_ok:
        return False, password_message

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()

        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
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

        _record_password_reset_cooldown(cursor, program_chair_user_id)
        connection.commit()
        return True, "Program Chair password reset successfully!"

    except Exception as error:
        connection.rollback()
        return False, f"Unable to reset password: {error}"

    finally:
        connection.close()


def reset_user_password(admin_user_id, target_user_id, new_password):
    """Admin-only password reset for Student, Registrar, or Program Chair."""
    password_ok, password_message = validate_password_strength(new_password)
    if not password_ok:
        return False, password_message

    try:
        target_user_id = int(target_user_id)
    except (TypeError, ValueError):
        return False, "Invalid account selected."

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."

        cursor.execute("""
            SELECT role FROM users
            WHERE user_id = ?
              AND role IN ('Student', 'Registrar', 'Program Chair')
        """, (target_user_id,))
        target = cursor.fetchone()
        if target is None:
            return False, "The selected account was not found or cannot be reset."

        cursor.execute("""
            UPDATE users
            SET password = ?,
                must_change_password = 1,
                security_question = NULL,
                security_answer_hash = NULL
            WHERE user_id = ?
              AND role IN ('Student', 'Registrar', 'Program Chair')
        """, (hash_password(new_password), target_user_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Password reset could not be completed."

        _record_password_reset_cooldown(cursor, target_user_id)
        connection.commit()
        return True, (
            f"{target[0]} password reset successfully. "
            "The user must complete account setup at the next login."
        )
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
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (user_id,))
        row = cursor.fetchone()
        if row is None:
            return False, "Account not found."
        if row[1] != "Active":
            return False, "This account is inactive or suspended."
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
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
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
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?",
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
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
    program_code=None,
    registrar_slot=None
):
    """Create Registrar or Program Chair accounts; Admin-only."""
    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    role = (role or "").strip()
    program_code = (program_code or "").strip()
    registrar_slot = (registrar_slot or "").strip()

    if not full_name or not email or not password:
        return False, "Please complete all required fields."
    normalized_email = normalize_mpc_email(email)
    if normalized_email is None:
        return False, "Please use an @mpc.edu.ph school email address."
    email = normalized_email
    password_ok, password_message = validate_password_strength(password)
    if not password_ok:
        return False, password_message
    if role not in ("Registrar", "Program Chair"):
        return False, "Only Registrar and Program Chair accounts can be created here."
    if role == "Program Chair" and not program_code:
        return False, "Select a program for the Program Chair."
    if role == "Registrar" and (not program_code or registrar_slot not in ADMIN_ASSIGNABLE_REGISTRAR_SLOTS):
        return False, "Select one program and exactly one valid Registrar slot."

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."

        program_id = None
        if role in ("Registrar", "Program Chair"):
            cursor.execute(
                "SELECT program_id FROM programs WHERE program_code = ?",
                (program_code,)
            )
            program = cursor.fetchone()
            if program is None:
                return False, "Selected program does not exist."
            program_id = program[0]

        if role == "Registrar":
            ensure_registrar_assignment_table(cursor)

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
        else:
            cursor.execute("""
                INSERT INTO registrar_assignments (user_id, program_id, slot)
                VALUES (?, ?, ?)
            """, (new_user_id, program_id, registrar_slot))

        connection.commit()
        return True, f"{role} account created successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        if role == "Program Chair":
            return False, "Email already exists or this program already has an assigned Program Chair."
        return False, "Email already exists or this Registrar slot is already assigned."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to create account: {error}"
    finally:
        connection.close()


def get_staff_accounts_by_role(admin_user_id, staff_role):
    """List the requested staff role with its program/slot assignment; Admin-only."""
    if staff_role not in ("Registrar", "Program Chair"):
        return False, "Invalid staff role."
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."
        ensure_registrar_assignment_table(cursor)
        connection.commit()
        cursor.execute("""
            SELECT u.user_id, u.full_name, u.email,
                   COALESCE(pc_program.program_code, ra_program.program_code, ''),
                   COALESCE(ra.slot, '')
            FROM users u
            LEFT JOIN program_chairs pc ON pc.user_id = u.user_id
            LEFT JOIN programs pc_program ON pc_program.program_id = pc.program_id
            LEFT JOIN registrar_assignments ra ON ra.user_id = u.user_id
            LEFT JOIN programs ra_program ON ra_program.program_id = ra.program_id
            WHERE u.role = ?
            ORDER BY u.full_name
        """, (staff_role,))
        return True, cursor.fetchall()
    except Exception as error:
        return False, f"Unable to load accounts: {error}"
    finally:
        connection.close()


def update_staff_account(
    admin_user_id, staff_user_id, staff_role, full_name, email,
    program_code=None, registrar_slot=None
):
    """Update staff profile and assignment, protecting unfinished transactions."""
    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    program_code = (program_code or "").strip()
    registrar_slot = (registrar_slot or "").strip()

    if staff_role not in ("Registrar", "Program Chair"):
        return False, "Invalid staff role."
    if not full_name or not email:
        return False, "Full name and email are required."
    normalized_email = normalize_mpc_email(email)
    if normalized_email is None:
        return False, "Please use an @mpc.edu.ph school email address."
    email = normalized_email
    if staff_role == "Program Chair" and not program_code:
        return False, "Select an assigned program."
    if staff_role == "Registrar" and (
        not program_code or registrar_slot not in ADMIN_ASSIGNABLE_REGISTRAR_SLOTS
    ):
        return False, "Select one program and exactly one valid Registrar slot."

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."

        cursor.execute(
            "SELECT user_id FROM users WHERE user_id = ? AND role = ?",
            (staff_user_id, staff_role)
        )
        if cursor.fetchone() is None:
            return False, f"{staff_role} account not found."

        cursor.execute("SELECT program_id FROM programs WHERE program_code = ?", (program_code,))
        program = cursor.fetchone()
        if program is None:
            return False, "Selected program does not exist."
        new_program_id = program[0]

        ensure_registrar_assignment_table(cursor)
        old_assignment = None
        if staff_role == "Registrar":
            cursor.execute("""
                SELECT program_id, slot FROM registrar_assignments
                WHERE user_id = ?
            """, (staff_user_id,))
            old_assignment = cursor.fetchone()
        else:
            cursor.execute("""
                SELECT program_id FROM program_chairs WHERE user_id = ?
            """, (staff_user_id,))
            old_assignment = cursor.fetchone()

        assignment_changed = (
            old_assignment is not None and (
                old_assignment[0] != new_program_id
                or (staff_role == "Registrar" and old_assignment[1] != registrar_slot)
            )
        )
        if assignment_changed:
            blockers = get_assignment_reassignment_blockers(
                cursor,
                old_assignment[0],
                old_assignment[1] if staff_role == "Registrar" else None
            )
            if blockers:
                preview = "; ".join(blockers[:3])
                extra = f" (+{len(blockers) - 3} more)" if len(blockers) > 3 else ""
                return False, (
                    "Reassignment is blocked while transactions are unfinished: "
                    + preview + extra
                )

        cursor.execute("""
            UPDATE users SET full_name = ?, email = ?
            WHERE user_id = ? AND role = ?
        """, (full_name, email, staff_user_id, staff_role))

        if staff_role == "Program Chair":
            if old_assignment is None:
                cursor.execute("""
                    INSERT INTO program_chairs (user_id, program_id)
                    VALUES (?, ?)
                """, (staff_user_id, new_program_id))
            else:
                cursor.execute("""
                    UPDATE program_chairs SET program_id = ?
                    WHERE user_id = ?
                """, (new_program_id, staff_user_id))
        else:
            if old_assignment is None:
                cursor.execute("""
                    INSERT INTO registrar_assignments (user_id, program_id, slot)
                    VALUES (?, ?, ?)
                """, (staff_user_id, new_program_id, registrar_slot))
            else:
                cursor.execute("""
                    UPDATE registrar_assignments
                    SET program_id = ?, slot = ?, assigned_at = CURRENT_TIMESTAMP
                    WHERE user_id = ?
                """, (new_program_id, registrar_slot, staff_user_id))

        connection.commit()
        return True, f"{staff_role} account updated successfully."
    except sqlite3.IntegrityError:
        connection.rollback()
        return False, (
            "Email already exists, the selected program/slot is occupied, "
            "or the Program Chair slot is already assigned."
        )
    except Exception as error:
        connection.rollback()
        return False, f"Unable to update account: {error}"
    finally:
        connection.close()


def delete_staff_account(admin_user_id, staff_user_id, staff_role):
    """Deactivate staff after scope checks while preserving historical user references."""
    if staff_role not in ("Registrar", "Program Chair"):
        return False, "Invalid staff role."
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id = ?", (admin_user_id,))
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."
        cursor.execute(
            "SELECT user_id FROM users WHERE user_id = ? AND role = ?",
            (staff_user_id, staff_role)
        )
        if cursor.fetchone() is None:
            return False, f"{staff_role} account not found."

        ensure_registrar_assignment_table(cursor)
        if staff_role == "Registrar":
            cursor.execute(
                "SELECT program_id, slot FROM registrar_assignments WHERE user_id = ?",
                (staff_user_id,)
            )
            assignment = cursor.fetchone()
            scope_slot = assignment[1] if assignment else None
        else:
            cursor.execute(
                "SELECT program_id FROM program_chairs WHERE user_id = ?",
                (staff_user_id,)
            )
            assignment = cursor.fetchone()
            scope_slot = None

        if assignment:
            blockers = get_assignment_reassignment_blockers(
                cursor, assignment[0], scope_slot
            )
            if blockers:
                preview = "; ".join(blockers[:3])
                extra = f" (+{len(blockers) - 3} more)" if len(blockers) > 3 else ""
                return False, (
                    "Deactivation is blocked while transactions are unfinished: "
                    + preview + extra
                )

        if staff_role == "Registrar":
            cursor.execute(
                "DELETE FROM registrar_assignments WHERE user_id = ?",
                (staff_user_id,)
            )
            former_role = "Former Registrar"
        else:
            cursor.execute(
                "DELETE FROM program_chairs WHERE user_id = ?",
                (staff_user_id,)
            )
            former_role = "Former Program Chair"

        cursor.execute("""
            UPDATE users
            SET role = ?
            WHERE user_id = ? AND role = ?
        """, (former_role, staff_user_id, staff_role))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, f"{staff_role} account could not be deactivated."

        connection.commit()
        return True, (
            f"{staff_role} account deactivated. Its assignment is now available, "
            "and historical records remain linked to the former account."
        )
    except Exception as error:
        connection.rollback()
        return False, f"Unable to deactivate account: {error}"
    finally:
        connection.close()
