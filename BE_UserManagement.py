import hashlib
import secrets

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
            SET password = ?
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
