"""Shared Registrar assignment rules and authorization helpers.

A Registrar is assigned to exactly one program and one workflow slot.
Program Chair assignments remain separate and program-wide.
"""

import re

from DB_login import connect_db


REGISTRAR_SLOTS = (
    "1st Year",
    "2nd Year",
    "3rd Year",
    "4th Year",
    "Irregular",
    "Transferee",  # Retained for legacy routing and existing assignments.
)

# Slots that Admin may assign to newly created or updated Registrar accounts.
ADMIN_ASSIGNABLE_REGISTRAR_SLOTS = (
    "1st Year",
    "2nd Year",
    "3rd Year",
    "4th Year",
    "Irregular",
)

OPEN_REQUEST_STATUSES = (
    "Pending Verification",
    "For Correction",
    "Rejected",
    "Pending Grades",
    "Verified",  # Legacy status retained only for unfinished pre-migration records.
    "Previous Grades Encoded",
    "Program Chair Verified",
    "For Subject Assignment",
    "Subjects Assigned",
    "Grades Encoded",
)

OPEN_ENROLLMENT_STATUSES = ("Pending", "For Assessment")


def normalize_program_code(value):
    """Normalize historical program spellings without editing student rows."""
    compact = re.sub(r"\s+", "", str(value or "")).upper()
    aliases = {
        "BSCPE": "BSCPE",
        "BSECE": "BSECE",
    }
    return aliases.get(compact, compact)


def normalize_year_level(value):
    """Return a canonical year slot for common historical year-level spellings."""
    compact = re.sub(r"\s+", "", str(value or "")).lower()
    mapping = {
        "1styear": "1st Year",
        "firstyear": "1st Year",
        "1year": "1st Year",
        "2ndyear": "2nd Year",
        "secondyear": "2nd Year",
        "2year": "2nd Year",
        "3rdyear": "3rd Year",
        "thirdyear": "3rd Year",
        "3year": "3rd Year",
        "4thyear": "4th Year",
        "fourthyear": "4th Year",
        "4year": "4th Year",
    }
    return mapping.get(compact)


def normalize_student_slot(student_type, year_level):
    """Resolve a submitted classification into one Registrar assignment slot."""
    classification = str(student_type or "").strip().casefold()
    if classification == "irregular":
        return "Irregular"
    if classification == "transferee":
        return "Transferee"
    direct_year_slot = normalize_year_level(student_type)
    if direct_year_slot:
        return direct_year_slot
    if classification == "regular":
        return normalize_year_level(year_level)
    return None


def ensure_registrar_assignment_table(cursor):
    """Create the assignment table for both new and existing databases."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS registrar_assignments (
            assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            program_id INTEGER NOT NULL,
            slot TEXT NOT NULL CHECK (
                slot IN (
                    '1st Year', '2nd Year', '3rd Year', '4th Year',
                    'Irregular', 'Transferee'
                )
            ),
            assigned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(program_id, slot),
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (program_id) REFERENCES programs(program_id) ON DELETE CASCADE
        )
    """)


def get_registrar_assignment(cursor, user_id):
    """Return (program_id, program_code, slot) or None."""
    ensure_registrar_assignment_table(cursor)
    cursor.execute("""
        SELECT ra.program_id, p.program_code, ra.slot
        FROM registrar_assignments ra
        JOIN programs p ON p.program_id = ra.program_id
        JOIN users u ON u.user_id = ra.user_id
        WHERE ra.user_id = ? AND u.role = 'Registrar'
          AND COALESCE(u.account_status, 'Active') = 'Active'
    """, (user_id,))
    return cursor.fetchone()


def _ensure_student_classification_column(cursor):
    """Add the optional displayed-classification field to legacy request tables."""
    cursor.execute("PRAGMA table_info(enrollment_requests)")
    columns = {row[1] for row in cursor.fetchall()}
    if columns and "student_classification" not in columns:
        cursor.execute(
            "ALTER TABLE enrollment_requests ADD COLUMN student_classification TEXT"
        )


def get_student_routing_details(cursor, student_record_id,
                                request_id=None, academic_period_id=None):
    """Return student program/year and the relevant submitted classification."""
    cursor.execute("""
        SELECT program, year_level
        FROM students
        WHERE student_record_id = ?
    """, (student_record_id,))
    student = cursor.fetchone()
    if not student:
        return None

    _ensure_student_classification_column(cursor)
    cursor.execute("PRAGMA table_info(enrollment_requests)")
    has_classification_column = any(
        row[1] == "student_classification" for row in cursor.fetchall()
    )
    selected_columns = (
        "student_type, student_classification"
        if has_classification_column else "student_type, NULL"
    )
    if request_id is not None:
        cursor.execute(f"""
            SELECT {selected_columns}
            FROM enrollment_requests
            WHERE request_id = ? AND student_record_id = ?
        """, (request_id, student_record_id))
    elif academic_period_id is not None:
        cursor.execute(f"""
            SELECT {selected_columns}
            FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
            ORDER BY request_id DESC
            LIMIT 1
        """, (student_record_id, academic_period_id))
    else:
        return None
    request = cursor.fetchone()
    if not request:
        return None

    legacy_type, saved_classification = request
    normalized_type = str(legacy_type or "").strip().casefold()
    if normalized_type == "regular":
        # The student's profile year is authoritative for Regular routing.
        # Older requests may contain a stale submitted classification.
        student_type = normalize_year_level(student[1]) or saved_classification
    elif normalized_type == "irregular":
        student_type = "Irregular"
    elif normalized_type == "transferee":
        student_type = "Transferee"
    else:
        student_type = saved_classification or legacy_type

    if not student_type:
        return None
    return {
        "program": student[0],
        "year_level": student[1],
        "student_type": student_type,
        "slot": normalize_student_slot(student_type, student[1]),
    }


def registrar_can_access_student(cursor, user_id, student_record_id,
                                 request_id=None, academic_period_id=None,
                                 allow_admin=True):
    """Enforce exact program+slot access; Admin may bypass the Registrar scope."""
    cursor.execute("""
        SELECT role, COALESCE(account_status, 'Active')
        FROM users WHERE user_id = ?
    """, (user_id,))
    user = cursor.fetchone()
    if not user:
        return False, "Access denied. User account not found."
    if user[1] != "Active":
        return False, "Access denied. This account is inactive or suspended."
    if allow_admin and user[0] == "Admin":
        return True, None
    if user[0] != "Registrar":
        return False, "Access denied. Registrar authorization is required."

    assignment = get_registrar_assignment(cursor, user_id)
    if not assignment:
        return False, "Access denied. No Registrar program and slot are assigned."

    routing = get_student_routing_details(
        cursor, student_record_id,
        request_id=request_id,
        academic_period_id=academic_period_id,
    )
    if not routing or not routing["slot"]:
        return False, "Access denied. The student's classification or year level cannot be routed."

    if normalize_program_code(routing["program"]) != normalize_program_code(assignment[1]):
        return False, "Access denied. This student belongs to another program."
    if routing["slot"] != assignment[2]:
        return False, "Access denied. This student belongs to another Registrar slot."
    return True, None


def get_assignment_reassignment_blockers(cursor, program_id, slot=None):
    """List unfinished transactions before changing a Registrar or Chair assignment.

    Historical completed Enrolled/Grades Released records do not block reassignment.
    Unknown routing on an unfinished request is treated conservatively as a blocker.
    """
    cursor.execute(
        "SELECT program_code FROM programs WHERE program_id = ?",
        (program_id,),
    )
    program = cursor.fetchone()
    if not program:
        return ["The selected program does not exist."]
    target_program = normalize_program_code(program[0])
    blockers = []

    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
        ("enrollment_requests",),
    )
    has_requests = cursor.fetchone() is not None
    if has_requests:
        _ensure_student_classification_column(cursor)
        cursor.execute("""
            SELECT er.request_id,
                   CASE
                       WHEN LOWER(TRIM(er.student_type)) = 'regular'
                           THEN er.student_type
                       ELSE COALESCE(er.student_classification, er.student_type)
                   END AS classification,
                   er.status,
                   st.program, st.year_level
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            WHERE er.status IN ({})
              AND NOT EXISTS (
                  SELECT 1
                  FROM enrollments completed
                  WHERE completed.student_record_id = er.student_record_id
                    AND completed.academic_period_id = er.academic_period_id
                    AND completed.status = 'Enrolled'
              )
        """.format(",".join("?" for _ in OPEN_REQUEST_STATUSES)), OPEN_REQUEST_STATUSES)
        for request_id, student_type, status, student_program, year_level in cursor.fetchall():
            if normalize_program_code(student_program) != target_program:
                continue
            routed_slot = normalize_student_slot(student_type, year_level)
            if slot is None or routed_slot == slot or routed_slot is None:
                blockers.append(
                    f"Enrollment request #{request_id} ({status})"
                )

    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
        ("enrollment_assessments",),
    )
    has_eaf_table = cursor.fetchone() is not None
    eaf_join = (
        "LEFT JOIN enrollment_assessments ea ON ea.enrollment_id = e.enrollment_id"
        if has_eaf_table else
        "LEFT JOIN (SELECT NULL AS enrollment_id, NULL AS status) ea ON 1 = 0"
    )
    request_join = (
        "LEFT JOIN enrollment_requests er "
        "ON er.student_record_id = e.student_record_id "
        "AND er.academic_period_id = e.academic_period_id"
        if has_requests else
        "LEFT JOIN (SELECT NULL AS student_record_id, NULL AS academic_period_id, "
        "NULL AS student_type) er ON 1 = 0"
    )
    cursor.execute("""
        SELECT e.enrollment_id, e.status, st.program, st.year_level,
               er.student_type, ea.status
        FROM enrollments e
        JOIN students st ON st.student_record_id = e.student_record_id
        """ + request_join + " " + eaf_join + """
        WHERE e.status IN ({}) OR ea.status = 'Draft'
    """.format(",".join("?" for _ in OPEN_ENROLLMENT_STATUSES)),
        OPEN_ENROLLMENT_STATUSES)
    for enrollment_id, enrollment_status, student_program, year_level, student_type, eaf_status in cursor.fetchall():
        if normalize_program_code(student_program) != target_program:
            continue
        routed_slot = normalize_student_slot(student_type, year_level)
        unfinished = (
            enrollment_status in OPEN_ENROLLMENT_STATUSES
            or eaf_status == "Draft"
        )
        if unfinished and (
            slot is None or routed_slot == slot or routed_slot is None
        ):
            blockers.append(
                f"Enrollment #{enrollment_id} ({enrollment_status}; EAF: {eaf_status or 'Not Started'})"
            )

    return blockers


def get_staff_assignment_summary(admin_user_id):
    """Return Registrar account rows with program and slot for Admin management."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (admin_user_id,))
        admin = cursor.fetchone()
        if not admin or admin[0] != "Admin" or admin[1] != "Active":
            return False, "Access denied. An active Admin account is required."
        ensure_registrar_assignment_table(cursor)
        cursor.execute("""
            SELECT u.user_id, u.full_name, u.email,
                   COALESCE(p.program_code, ''), COALESCE(ra.slot, '')
            FROM users u
            LEFT JOIN registrar_assignments ra ON ra.user_id = u.user_id
            LEFT JOIN programs p ON p.program_id = ra.program_id
            WHERE u.role = 'Registrar'
            ORDER BY u.full_name COLLATE NOCASE
        """)
        return True, cursor.fetchall()
    except Exception as error:
        return False, f"Unable to load Registrar assignments: {error}"
    finally:
        connection.close()
