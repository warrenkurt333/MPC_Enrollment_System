
import hashlib
import os
import re
import sqlite3

from BE_Email import normalize_mpc_email

from DB_login import connect_db
from BE_Login import validate_password_strength


def hash_password(password):
    salt = os.urandom(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        300000
    )

    return salt.hex() + "$" + hashed.hex()


def add_student(admin_user_id, student_id, full_name, email, program, year_level, password):

    requested_program = program.strip()
    allowed_year_levels = {"1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"}

    if not all([
        str(student_id or "").strip(),
        str(full_name or "").strip(),
        str(email or "").strip(),
        str(program or "").strip(),
        str(year_level or "").strip(),
        password
    ]):
        return False, "Please complete all fields."
    normalized_email = normalize_mpc_email(email)
    if normalized_email is None:
        return False, "Please use an @mpc.edu.ph school email address."
    if not str(student_id).strip().isdigit():
        return False, "Student ID must contain numbers only."
    if year_level.strip() not in allowed_year_levels:
        return False, "Select a valid year level or classification."

    password_ok, password_message = validate_password_strength(password)
    if not password_ok:
        return False, password_message

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
            """,
            (admin_user_id,)
        )
        admin = cursor.fetchone()
        if admin is None or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Admin authorization required."

        program_key = requested_program.upper().replace(" ", "")
        legacy_aliases = {"CPE": "BSCPE", "ECE": "BSECE"}
        program_key = legacy_aliases.get(program_key, program_key)
        cursor.execute("""
            SELECT program_code FROM programs
            WHERE UPPER(REPLACE(TRIM(program_code), ' ', '')) = ?
        """, (program_key,))
        program_row = cursor.fetchone()
        if program_row is None:
            return False, "Selected program does not exist. Refresh the program list and try again."
        normalized_program = program_row[0]

        hashed_password = hash_password(password)

        cursor.execute("""
            INSERT INTO users (
                full_name, email, password, role, must_change_password
            )
            VALUES (?, ?, ?, ?, 1)
        """, (
            full_name.strip(),
            normalized_email,
            hashed_password,
            "Student"
        ))

        user_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO students (
                user_id,
                student_id,
                program,
                year_level
            )
            VALUES (?, ?, ?, ?)
        """, (
            user_id,
            student_id.strip(),
            normalized_program,
            year_level.strip()
        ))

        connection.commit()
        return True, "Student account created successfully!"

    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Email or Student ID already exists."

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()
