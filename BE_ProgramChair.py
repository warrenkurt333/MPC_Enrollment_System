
import sqlite3

from DB_login import connect_db
from BE_AddStudent import hash_password


def add_program_chair(full_name, email, password, program_code):

    if not full_name or not email or not password or not program_code:
        return False, "Please fill in all fields!"

    connection = connect_db()
    cursor = connection.cursor()

    try:

        # Find the selected program
        cursor.execute("""
            SELECT program_id
            FROM programs
            WHERE UPPER(program_code) = ?
        """, (program_code.strip().upper(),))

        program = cursor.fetchone()

        if program is None:
            return False, "Program not found!"

        program_id = program[0]

        # Hash the password
        hashed_password = hash_password(password)

        # Create user account
        cursor.execute("""
            INSERT INTO users
            (full_name, email, password, role)
            VALUES (?, ?, ?, ?)
        """, (
            full_name.strip(),
            email.strip().lower(),
            hashed_password,
            "Program Chair"
        ))

        user_id = cursor.lastrowid

        # Assign program to the chair
        cursor.execute("""
            INSERT INTO program_chairs
            (user_id, program_id)
            VALUES (?, ?)
        """, (user_id, program_id))

        connection.commit()

        return True, "Program Chair account created successfully!"

    except sqlite3.IntegrityError:
        connection.rollback()
        return False, "Email already exists or program already has an assigned chair!"

    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"

    finally:
        connection.close()


if __name__ == "__main__":

    from getpass import getpass

    print("=== Create Program Chair Test ===")

    full_name = input("Full Name: ")
    email = input("Email: ")
    password = getpass("Password: ")
    program_code = input("Program (BSCpE/BSECE): ")

    success, message = add_program_chair(
        full_name,
        email,
        password,
        program_code
    )

    if success:
        print("SUCCESS:", message)
    else:
        print("ERROR:", message)