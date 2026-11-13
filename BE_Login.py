
import hashlib

from DB_login import connect_db

def verify_password(password, stored_hash):

    salt_hex, hash_hex = stored_hash.split("$")

    salt = bytes.fromhex(salt_hex)

    new_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        300000
    )

    return new_hash.hex() == hash_hex



def login_user(email, password):

    if not email or not password:
        return False, "Please fill in all fields!"

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT user_id, full_name, password, role, email
            FROM users
            WHERE email = ?
        """, (email.strip().lower(),))
        
        user = cursor.fetchone()

        if user is None:
            return False, "Account not found!"

        user_id, full_name, stored_hash, role, user_email = user

        if not verify_password(password, stored_hash):
            return False, "Incorrect password!"

        user_data = {
            "user_id": user_id,
            "full_name": full_name,
            "email": user_email,
            "role": role,
            "program_id": None,
            "program_code": None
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
