
import sqlite3
import hashlib
import secrets
from getpass import getpass

from DB_login import connect_db
from BE_Login import validate_password_strength
from BE_Email import normalize_mpc_email


def hash_password(password):
    salt = secrets.token_bytes(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        300000
    )

    return salt.hex() + "$" + hashed.hex()


def create_default_admin():

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT user_id FROM users WHERE role = ?",
            ("Admin",)
        )

        if cursor.fetchone():
            print("An Admin account already exists!")
            return

        full_name = input("Enter Admin Name: ").strip()
        email = input("Enter Admin Email: ").strip().lower()

        password = getpass("Enter Admin Password: ")
        confirm_password = getpass("Confirm Admin Password: ")

        if not full_name or not email or not password:
            print("All fields are required!")
            return

        email = normalize_mpc_email(email)
        if email is None:
            print("Please use an @mpc.edu.ph school email address.")
            return

        password_ok, password_message = validate_password_strength(password)
        if not password_ok:
            print(password_message)
            return

        if password != confirm_password:
            print("Passwords do not match!")
            return

        password_hash = hash_password(password)

        cursor.execute("""
            INSERT INTO users
            (full_name, email, password, role)
            VALUES (?, ?, ?, ?)
        """, (
            full_name,
            email,
            password_hash,
            "Admin"
        ))

        connection.commit()

        print("Default Admin account created successfully!")

    except sqlite3.IntegrityError:
        print("This email is already registered!")

    finally:
        connection.close()


if __name__ == "__main__":
    create_default_admin()
