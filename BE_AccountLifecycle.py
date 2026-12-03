"""Admin-controlled login account and student academic lifecycle management."""
from DB_login import connect_db, set_audit_actor


ACCOUNT_STATUSES = ("Active", "Inactive", "Suspended")
ACADEMIC_STATUSES = ("Continuing", "Graduated", "Transferred", "Leave of Absence", "Withdrawn")


def _admin(cursor, user_id):
    row = cursor.execute(
        "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id=?",
        (user_id,)
    ).fetchone()
    return bool(row and row[0] == "Admin" and row[1] == "Active")


def set_account_status(admin_user_id, target_user_id, status):
    """Enable/disable login without deleting the account or academic records."""
    if status not in ACCOUNT_STATUSES:
        return False, "Invalid account status."
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        target = cursor.execute(
            "SELECT role FROM users WHERE user_id=?", (target_user_id,)
        ).fetchone()
        if not target or target[0] != "Student":
            return False, "Student account not found. Use Staff Account Management for Registrar/Program Chair deactivation."
        cursor.execute(
            "UPDATE users SET account_status=? WHERE user_id=?",
            (status, target_user_id)
        )
        connection.commit()
        return True, f"Account status changed to {status}."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to update account status: {error}"
    finally:
        connection.close()


def set_student_academic_status(admin_user_id, student_user_id, status):
    """Update academic standing separately from the account's login status."""
    if status not in ACADEMIC_STATUSES:
        return False, "Invalid academic status."
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            UPDATE students SET academic_status=?
            WHERE user_id=? AND EXISTS (
                SELECT 1 FROM users WHERE users.user_id=students.user_id
                  AND users.role='Student'
            )
        """, (status, student_user_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Student record not found."
        connection.commit()
        return True, f"Student academic status changed to {status}."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to update academic status: {error}"
    finally:
        connection.close()


def get_student_lifecycle(admin_user_id, keyword=""):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        pattern = f"%{str(keyword or '').strip()}%"
        rows = cursor.execute("""
            SELECT u.user_id, st.student_id, u.full_name, u.email,
                   COALESCE(u.account_status, 'Active'),
                   COALESCE(st.academic_status, 'Continuing'),
                   st.program, st.year_level
            FROM students st JOIN users u ON u.user_id=st.user_id
            WHERE u.role='Student'
              AND (st.student_id LIKE ? OR u.full_name LIKE ? OR u.email LIKE ?)
            ORDER BY u.full_name COLLATE NOCASE
        """, (pattern, pattern, pattern)).fetchall()
        return True, rows
    except Exception as error:
        return False, f"Unable to load student lifecycle records: {error}"
    finally:
        connection.close()
