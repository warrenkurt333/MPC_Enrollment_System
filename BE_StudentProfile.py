"""Student profile details storage for the Student Portal."""

import re
from datetime import datetime

from DB_login import connect_db


PROFILE_FIELDS = (
    "student_name", "gender", "lrn", "email_address", "home_address",
    "contact_number", "civil_status", "birthdate", "birth_place",
    "year_major", "guardian_name", "guardian_relationship",
    "guardian_contact_number", "guardian_occupation",
)


def _ensure_student_profile_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_profile_details (
            user_id INTEGER PRIMARY KEY,
            student_name TEXT NOT NULL DEFAULT '',
            gender TEXT NOT NULL DEFAULT '',
            lrn TEXT NOT NULL DEFAULT '',
            email_address TEXT NOT NULL DEFAULT '',
            home_address TEXT NOT NULL DEFAULT '',
            contact_number TEXT NOT NULL DEFAULT '',
            civil_status TEXT NOT NULL DEFAULT '',
            birthdate TEXT NOT NULL DEFAULT '',
            birth_place TEXT NOT NULL DEFAULT '',
            year_major TEXT NOT NULL DEFAULT '',
            student_status TEXT NOT NULL DEFAULT '',
            guardian_name TEXT NOT NULL DEFAULT '',
            guardian_relationship TEXT NOT NULL DEFAULT '',
            guardian_contact_number TEXT NOT NULL DEFAULT '',
            guardian_occupation TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        )
    """)


def get_student_profile_details(user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users
            WHERE user_id = ?
        """, (user_id,))
        account = cursor.fetchone()
        if not account or account[0] != "Student":
            return False, "Access denied. Student account is required."
        if account[1] != "Active":
            return False, "Access denied. This student account is not active."
        _ensure_student_profile_table(cursor)
        cursor.execute(
            "SELECT " + ", ".join(PROFILE_FIELDS) +
            " FROM student_profile_details WHERE user_id = ?",
            (user_id,)
        )
        row = cursor.fetchone()
        connection.commit()
        if not row:
            return True, {}
        return True, dict(zip(PROFILE_FIELDS, row))
    except Exception as error:
        connection.rollback()
        error_message = str(error)
        if "LRN must be 12 digits and unique" in error_message:
            return False, "This LRN is invalid or is already registered to another student."
        return False, error_message
    finally:
        connection.close()


def save_student_profile_details(user_id, details):
    if not isinstance(details, dict):
        return False, "Invalid profile details."

    values = {
        field: str(details.get(field, "") or "").strip()
        for field in PROFILE_FIELDS
    }
    values["student_name"] = values["student_name"].upper()

    errors = []
    required_fields = {
        "student_name": "Student name",
        "gender": "Gender",
        "email_address": "Email address",
        "home_address": "Home address",
        "contact_number": "Contact number",
        "civil_status": "Civil status",
        "birthdate": "Birthdate",
        "birth_place": "Birth place",
        "guardian_name": "Guardian name",
        "guardian_relationship": "Guardian relationship",
        "guardian_contact_number": "Guardian contact number",
        "guardian_occupation": "Guardian occupation",
    }
    for field, label in required_fields.items():
        if not values[field] or values[field] == "Select":
            errors.append(f"{label} is required.")

    if values["student_name"] and not re.fullmatch(
        r"[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ .'-]*", values["student_name"]
    ):
        errors.append(
            "Student name may contain letters, spaces, periods, apostrophes, and hyphens only."
        )

    if values["gender"] and values["gender"] not in ("Male", "Female", "Select"):
        errors.append("Gender must be Male or Female.")

    if values["civil_status"] and values["civil_status"] not in (
        "Single", "Married", "Select"
    ):
        errors.append("Civil status must be Single or Married.")

    if values["email_address"] and not re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:[.][A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+",
        values["email_address"]
    ):
        errors.append("Enter a valid email address (example: name@example.com).")

    if values["lrn"] and not re.fullmatch(r"[0-9]{12}", values["lrn"]):
        errors.append("LRN must contain exactly 12 digits.")

    for field, label in (
        ("contact_number", "Contact number"),
        ("guardian_contact_number", "Guardian contact number"),
    ):
        number = values[field]
        if number:
            if not re.fullmatch(r"[+0-9() .-]+", number):
                errors.append(f"{label} may contain digits, +, spaces, hyphens, and parentheses only.")
            else:
                digit_count = len(re.sub(r"[^0-9]", "", number))
                if not 7 <= digit_count <= 15:
                    errors.append(f"{label} must contain 7 to 15 digits.")

    if values["birthdate"]:
        try:
            birth_date = datetime.strptime(values["birthdate"], "%d-%m-%Y").date()
            if birth_date > datetime.today().date():
                errors.append("Birthdate cannot be in the future.")
        except ValueError:
            errors.append("Birthdate must be a valid date in DD-MM-YYYY format.")

    if errors:
        return False, "Please correct the following:\n• " + "\n• ".join(errors)


    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users
            WHERE user_id = ?
        """, (user_id,))
        account = cursor.fetchone()
        if not account or account[0] != "Student":
            return False, "Access denied. Student account is required."
        if account[1] != "Active":
            return False, "Access denied. This student account is not active."
        _ensure_student_profile_table(cursor)
        columns = ", ".join(("user_id",) + PROFILE_FIELDS)
        placeholders = ", ".join("?" for _ in range(len(PROFILE_FIELDS) + 1))
        updates = ", ".join(
            f"{field} = excluded.{field}" for field in PROFILE_FIELDS
        )
        cursor.execute(
            f"""
            INSERT INTO student_profile_details ({columns})
            VALUES ({placeholders})
            ON CONFLICT(user_id) DO UPDATE SET
                {updates},
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id,) + tuple(values[field] for field in PROFILE_FIELDS)
        )
        connection.commit()
        return True, "Student profile saved successfully."
    except Exception as error:
        connection.rollback()
        error_message = str(error)
        if "LRN must be 12 digits and unique" in error_message:
            return False, "This LRN is invalid or is already registered to another student."
        return False, error_message
    finally:
        connection.close()
