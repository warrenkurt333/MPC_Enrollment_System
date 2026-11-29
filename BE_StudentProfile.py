"""Student profile details storage for the Student Portal."""

import re
from datetime import datetime

from DB_login import connect_db


PROFILE_FIELDS = (
    "student_name", "gender", "lrn", "email_address", "home_address",
    "contact_number", "civil_status", "birthdate", "birth_place",
    "year_major", "student_status", "guardian_name", "guardian_relationship",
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
        return False, str(error)
    finally:
        connection.close()


def save_student_profile_details(user_id, details):
    if not isinstance(details, dict):
        return False, "Invalid profile details."

    values = {field: str(details.get(field, "") or "").strip() for field in PROFILE_FIELDS}
    values["student_name"] = values["student_name"].upper()

    if not values["student_name"]:
        return False, "Please enter the student's full name."
    if values["gender"] and values["gender"] not in ("Male", "Female"):
        return False, "Gender must be Male or Female."
    if values["civil_status"] and values["civil_status"] not in ("Single", "Married"):
        return False, "Civil status must be Single or Married."
    if values["student_status"] and values["student_status"] not in ("NEW", "OLD"):
        return False, "Select NEW or OLD student status."
    if values["birthdate"]:
        try:
            datetime.strptime(values["birthdate"], "%m/%d/%Y")
        except ValueError:
            return False, "Birthdate must use MM/DD/YYYY format."
    if values["lrn"] and not re.fullmatch(r"\d{12}", values["lrn"]):
        return False, "LRN must contain exactly 12 digits."

    connection = connect_db()
    cursor = connection.cursor()
    try:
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
        return False, str(error)
    finally:
        connection.close()
