"""Student enrollment request workflow and Registrar verification.

This module uses separate request tables so existing enrollments, assigned
subjects, and grades remain intact during the workflow migration.
"""
import sqlite3
from DB_login import connect_db, set_audit_actor
from BE_RegistrarAssignments import (
    registrar_can_access_student,
    normalize_program_code,
    normalize_year_level,
)


STUDENT_TYPES = ("1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular")
REQUEST_STATUSES = (
    "Pending Verification",
    "For Correction",
    "Pending Grades",
    "Previous Grades Encoded",
    "Program Chair Verified",
    "Rejected",
    "For Subject Assignment",
    "Subjects Assigned",
    "Grades Encoded",
    "Grades Released",
    "Abandoned",
)

ABANDONED_AFTER_DAYS = 30
ABANDONABLE_REQUEST_STATUSES = (
    "Pending Verification", "For Correction", "Pending Grades",
    "Previous Grades Encoded", "Program Chair Verified",
)


def _ensure_request_tables(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_requests (
            request_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_record_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            student_type TEXT NOT NULL
                CHECK (student_type IN ('Regular', 'Irregular')),
            student_classification TEXT,
            status TEXT NOT NULL DEFAULT 'Pending Verification',
            submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
            verified_by INTEGER,
            verified_at TEXT,
            verification_notes TEXT,
            program_chair_verified_by INTEGER,
            program_chair_verified_at TEXT,
            program_chair_decision TEXT,
            program_chair_reason TEXT,
            FOREIGN KEY (student_record_id)
                REFERENCES students(student_record_id) ON DELETE CASCADE,
            FOREIGN KEY (academic_period_id)
                REFERENCES academic_periods(academic_period_id),
            FOREIGN KEY (verified_by)
                REFERENCES users(user_id),
            UNIQUE(student_record_id, academic_period_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_request_subjects (
            request_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER NOT NULL,
            previous_student_subject_id INTEGER,
            subject_code TEXT NOT NULL,
            subject_title TEXT NOT NULL,
            student_reported_instructor TEXT,
            previous_school_year TEXT,
            previous_semester TEXT,
            previous_grade TEXT,
            grade_encoded_by INTEGER,
            grade_encoded_at TEXT,
            FOREIGN KEY (grade_encoded_by)
                REFERENCES users(user_id),
            FOREIGN KEY (request_id)
                REFERENCES enrollment_requests(request_id) ON DELETE CASCADE,
            FOREIGN KEY (previous_student_subject_id)
                REFERENCES student_subjects(student_subject_id)
                ON DELETE SET NULL
        )
    """)
    # Store the student's displayed classification separately from the
    # legacy Regular/Irregular workflow flag used by older records.
    cursor.execute("PRAGMA table_info(enrollment_requests)")
    request_columns = {row[1] for row in cursor.fetchall()}
    if "student_classification" not in request_columns:
        cursor.execute(
            "ALTER TABLE enrollment_requests ADD COLUMN student_classification TEXT"
        )
    if "last_activity_at" not in request_columns:
        cursor.execute("ALTER TABLE enrollment_requests ADD COLUMN last_activity_at TEXT")
        cursor.execute("""
            UPDATE enrollment_requests
            SET last_activity_at = COALESCE(submitted_at, CURRENT_TIMESTAMP)
            WHERE last_activity_at IS NULL
        """)
    for column_name, column_sql in (
        ("program_chair_verified_by", "INTEGER REFERENCES users(user_id)"),
        ("program_chair_verified_at", "TEXT"),
        ("program_chair_decision", "TEXT"),
        ("program_chair_reason", "TEXT"),
    ):
        if column_name not in request_columns:
            cursor.execute(
                f"ALTER TABLE enrollment_requests ADD COLUMN {column_name} {column_sql}"
            )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_request_status_history (
            status_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER NOT NULL,
            previous_status TEXT NOT NULL,
            new_status TEXT NOT NULL,
            changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (request_id) REFERENCES enrollment_requests(request_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS track_enrollment_request_status_activity
        AFTER UPDATE OF status ON enrollment_requests
        WHEN OLD.status IS NOT NEW.status
        BEGIN
            UPDATE enrollment_requests SET last_activity_at = CURRENT_TIMESTAMP
            WHERE request_id = NEW.request_id;
            INSERT INTO enrollment_request_status_history
                (request_id, previous_status, new_status)
            VALUES (NEW.request_id, OLD.status, NEW.status);
        END
    """)

    # Add grade fields safely to databases created before this workflow update.
    cursor.execute("PRAGMA table_info(enrollment_request_subjects)")
    existing_columns = {row[1] for row in cursor.fetchall()}
    for column_name, column_sql in (
        ("previous_school_year", "TEXT"),
        ("previous_semester", "TEXT"),
        ("previous_grade", "TEXT"),
        ("grade_encoded_by", "INTEGER REFERENCES users(user_id)"),
        ("grade_encoded_at", "TEXT"),
        ("previous_grade_released", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if column_name not in existing_columns:
            cursor.execute(
                f"ALTER TABLE enrollment_request_subjects "
                f"ADD COLUMN {column_name} {column_sql}"
            )

    # Move legacy verified requests into the explicit Pending Grades queue.
    cursor.execute("""
        UPDATE enrollment_requests
        SET status = 'Pending Grades'
        WHERE status = 'Verified'
    """)

    # Preserve each rejected/correction revision before a student resubmits.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_request_revision_history (
            revision_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER NOT NULL,
            revision_number INTEGER NOT NULL,
            student_type TEXT NOT NULL,
            student_classification TEXT,
            status TEXT NOT NULL,
            submitted_at TEXT,
            verified_by INTEGER,
            verified_at TEXT,
            verification_notes TEXT,
            program_chair_verified_by INTEGER,
            program_chair_verified_at TEXT,
            program_chair_decision TEXT,
            program_chair_reason TEXT,
            archived_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(request_id, revision_number),
            FOREIGN KEY (request_id)
                REFERENCES enrollment_requests(request_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_request_revision_subjects (
            revision_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
            revision_history_id INTEGER NOT NULL,
            source_request_subject_id INTEGER,
            previous_student_subject_id INTEGER,
            subject_code TEXT NOT NULL,
            subject_title TEXT NOT NULL,
            student_reported_instructor TEXT,
            previous_school_year TEXT,
            previous_semester TEXT,
            previous_grade TEXT,
            grade_encoded_by INTEGER,
            grade_encoded_at TEXT,
            previous_grade_released INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (revision_history_id)
                REFERENCES enrollment_request_revision_history(
                    revision_history_id
                ) ON DELETE CASCADE
        )
    """)

    cursor.execute("PRAGMA table_info(enrollment_request_revision_history)")
    revision_columns = {row[1] for row in cursor.fetchall()}
    if "student_classification" not in revision_columns:
        cursor.execute(
            "ALTER TABLE enrollment_request_revision_history "
            "ADD COLUMN student_classification TEXT"
        )

    for column_name, column_sql in (
        ("program_chair_verified_by", "INTEGER"),
        ("program_chair_verified_at", "TEXT"),
        ("program_chair_decision", "TEXT"),
        ("program_chair_reason", "TEXT"),
    ):
        if column_name not in revision_columns:
            cursor.execute(
                f"ALTER TABLE enrollment_request_revision_history "
                f"ADD COLUMN {column_name} {column_sql}"
            )

    cursor.execute("PRAGMA table_info(enrollment_request_revision_subjects)")
    revision_columns = {row[1] for row in cursor.fetchall()}
    for column_name in ("previous_school_year", "previous_semester"):
        if column_name not in revision_columns:
            cursor.execute(
                f"ALTER TABLE enrollment_request_revision_subjects "
                f"ADD COLUMN {column_name} TEXT"
            )

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_enrollment_requests_period_status
        ON enrollment_requests(academic_period_id, status)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_enrollment_requests_student
        ON enrollment_requests(student_record_id, academic_period_id)
    """)

    # Enforce one active request per student and academic period at the
    # database boundary, including concurrent/direct-SQL submissions.
    cursor.execute("DROP TRIGGER IF EXISTS prevent_duplicate_enrollment_request")
    cursor.execute("""
        CREATE TRIGGER prevent_duplicate_enrollment_request
        BEFORE INSERT ON enrollment_requests
        WHEN EXISTS (
            SELECT 1 FROM enrollment_requests
            WHERE student_record_id = NEW.student_record_id
              AND academic_period_id = NEW.academic_period_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'Duplicate enrollment request for academic period');
        END
    """)
    cursor.execute("DROP TRIGGER IF EXISTS prevent_enrollment_request_period_reassignment")
    cursor.execute("""
        CREATE TRIGGER prevent_enrollment_request_period_reassignment
        BEFORE UPDATE OF student_record_id, academic_period_id
        ON enrollment_requests
        WHEN EXISTS (
            SELECT 1 FROM enrollment_requests existing
            WHERE existing.student_record_id = NEW.student_record_id
              AND existing.academic_period_id = NEW.academic_period_id
              AND existing.request_id <> OLD.request_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'Duplicate enrollment request for academic period');
        END
    """)

    # Enforce the workflow graph in SQLite so every caller (including direct
    # SQL updates) must follow the same status transitions.
    cursor.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_status_transition")
    cursor.execute("""
        CREATE TRIGGER validate_enrollment_request_status_transition
        BEFORE UPDATE OF status ON enrollment_requests
        WHEN OLD.status IS NOT NEW.status
         AND NOT (
            (OLD.status = 'Pending Verification'
             AND NEW.status IN ('Pending Grades', 'For Correction', 'Rejected'))
            OR (OLD.status = 'For Correction'
                AND NEW.status = 'Pending Verification')
            OR (OLD.status = 'Pending Grades'
                AND NEW.status IN ('Previous Grades Encoded', 'For Correction', 'Rejected'))
            OR (OLD.status = 'Previous Grades Encoded'
                AND NEW.status = 'Program Chair Verified')
            OR (OLD.status = 'Program Chair Verified'
                AND NEW.status = 'Subjects Assigned')
            OR (OLD.status = 'Subjects Assigned'
                AND NEW.status = 'Grades Encoded')
            OR (OLD.status = 'Grades Encoded'
                AND NEW.status = 'Grades Released')
            OR (OLD.status = 'For Subject Assignment'
                AND NEW.status = 'Subjects Assigned')
            OR (OLD.status IN ('Pending Verification', 'For Correction',
                'Pending Grades', 'Previous Grades Encoded',
                'Program Chair Verified') AND NEW.status = 'Abandoned')
        )
        BEGIN
            SELECT RAISE(ABORT, 'Invalid enrollment request status transition');
        END
    """)

    # New enrollment requests must always enter through the student submission
    # stage. Update-transition guards alone do not protect direct SQL INSERTs.
    cursor.execute("DROP TRIGGER IF EXISTS validate_enrollment_request_initial_status")
    cursor.execute("""
        CREATE TRIGGER validate_enrollment_request_initial_status
        BEFORE INSERT ON enrollment_requests
        WHEN COALESCE(NEW.status, '') <> 'Pending Verification'
        BEGIN
            SELECT RAISE(ABORT, 'Enrollment requests must start at Pending Verification');
        END
    """)

    # Enrollment itself is created for assessment and becomes active only
    # after the Registrar releases the EAF. Enrolled is a terminal state here.
    cursor.execute("PRAGMA table_info(enrollments)")
    enrollment_columns = {row[1] for row in cursor.fetchall()}
    if {
        "status", "student_record_id", "academic_period_id"
    }.issubset(enrollment_columns):
        cursor.execute("DROP TRIGGER IF EXISTS require_verified_request_for_enrollment")
        cursor.execute("""
            CREATE TRIGGER require_verified_request_for_enrollment
            BEFORE INSERT ON enrollments
            WHEN NOT EXISTS (
                SELECT 1
                FROM enrollment_requests er
                WHERE er.student_record_id = NEW.student_record_id
                  AND er.academic_period_id = NEW.academic_period_id
                  AND er.status = 'Program Chair Verified'
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Enrollment requires a Program Chair verified request'
                );
            END
        """)
    if "status" in enrollment_columns:
        cursor.execute("DROP TRIGGER IF EXISTS validate_enrollment_initial_status")
        cursor.execute("""
            CREATE TRIGGER validate_enrollment_initial_status
            BEFORE INSERT ON enrollments
            WHEN COALESCE(NEW.status, '') NOT IN ('Pending', 'For Assessment')
            BEGIN
                SELECT RAISE(ABORT, 'Enrollments must start at Pending or For Assessment');
            END
        """)
        cursor.execute("DROP TRIGGER IF EXISTS validate_enrollment_status_transition")
        cursor.execute("""
            CREATE TRIGGER validate_enrollment_status_transition
            BEFORE UPDATE OF status ON enrollments
            WHEN OLD.status IS NOT NEW.status
             AND NOT (
                (OLD.status = 'Pending' AND NEW.status = 'For Assessment')
                OR (OLD.status = 'For Assessment' AND NEW.status = 'Enrolled')
            )
            BEGIN
                SELECT RAISE(ABORT, 'Invalid enrollment status transition');
            END
        """)


def _mark_abandoned_enrollment_requests(cursor):
    """Mark inactive pre-assignment requests abandoned after 30 days."""
    cursor.execute("PRAGMA table_info(enrollment_requests)")
    columns = {row[1] for row in cursor.fetchall()}
    activity_expression = (
        "COALESCE(last_activity_at, submitted_at, CURRENT_TIMESTAMP)"
        if "last_activity_at" in columns
        else "COALESCE(submitted_at, CURRENT_TIMESTAMP)"
    )
    placeholders = ", ".join("?" for _ in ABANDONABLE_REQUEST_STATUSES)
    cursor.execute(f"""
        UPDATE enrollment_requests SET status = 'Abandoned'
        WHERE status IN ({placeholders})
          AND datetime({activity_expression})
              <= datetime('now', '-{ABANDONED_AFTER_DAYS} days')
    """, ABANDONABLE_REQUEST_STATUSES)
    return cursor.rowcount


def _touch_enrollment_request_activity(cursor, request_id):
    """Refresh activity time when the migrated column is available."""
    cursor.execute("PRAGMA table_info(enrollment_requests)")
    if "last_activity_at" in {row[1] for row in cursor.fetchall()}:
        cursor.execute("""
            UPDATE enrollment_requests
            SET last_activity_at = CURRENT_TIMESTAMP
            WHERE request_id = ?
        """, (request_id,))


def _get_latest_student_enrolled_period(cursor, student_record_id, current_period):
    """Find the student's most recent enrolled term before the active term.

    Academic-period IDs are not chronological in legacy databases, so compare
    school-year start and semester order instead of relying on the ID value.
    """
    if not current_period:
        return None
    current_year = str(current_period[1] or "")[:4]
    current_semester = str(current_period[2] or "").strip().lower()
    cursor.execute("""
        SELECT ap.academic_period_id, ap.school_year, ap.semester
        FROM enrollments e
        JOIN academic_periods ap
          ON ap.academic_period_id = e.academic_period_id
        WHERE e.student_record_id = ?
          AND LOWER(TRIM(COALESCE(e.status, ''))) = 'enrolled'
          AND (
              CAST(SUBSTR(ap.school_year, 1, 4) AS INTEGER) <
                  CAST(? AS INTEGER)
              OR (
                  CAST(SUBSTR(ap.school_year, 1, 4) AS INTEGER) =
                      CAST(? AS INTEGER)
                  AND CASE
                      WHEN LOWER(ap.semester) LIKE '%second%' THEN 2
                      WHEN LOWER(ap.semester) LIKE '%summer%' THEN 3
                      WHEN LOWER(ap.semester) LIKE '%first%' THEN 1
                      ELSE 0
                  END < CASE
                      WHEN ? LIKE '%second%' THEN 2
                      WHEN ? LIKE '%summer%' THEN 3
                      WHEN ? LIKE '%first%' THEN 1
                      ELSE 0
                  END
              )
          )
        ORDER BY
            CAST(SUBSTR(ap.school_year, 1, 4) AS INTEGER) DESC,
            CASE
                WHEN LOWER(ap.semester) LIKE '%second%' THEN 2
                WHEN LOWER(ap.semester) LIKE '%summer%' THEN 3
                WHEN LOWER(ap.semester) LIKE '%first%' THEN 1
                ELSE 0
            END DESC,
            e.enrollment_id DESC
        LIMIT 1
    """, (
        student_record_id, current_year, current_year,
        current_semester, current_semester, current_semester
    ))
    return cursor.fetchone()


def _get_student_and_period(cursor, user_id):
    cursor.execute("""
        SELECT st.student_record_id, st.program, st.year_level
        FROM students st
        JOIN users u ON u.user_id = st.user_id
        WHERE st.user_id = ? AND u.role = 'Student'
          AND COALESCE(u.account_status, 'Active') = 'Active'
    """, (user_id,))
    student = cursor.fetchone()
    if not student:
        return None, None, None

    _ensure_enrollment_control_table(cursor)
    cursor.execute("""
        SELECT academic_period_id
        FROM enrollment_control
        WHERE control_id = 1
    """)
    selected_period = cursor.fetchone()
    if selected_period and selected_period[0]:
        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            WHERE academic_period_id = ?
        """, (selected_period[0],))
    else:
        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            ORDER BY CAST(SUBSTR(school_year, 1, 4) AS INTEGER) DESC,
                     CASE
                         WHEN LOWER(semester) LIKE '%second%' THEN 2
                         WHEN LOWER(semester) LIKE '%summer%' THEN 3
                         WHEN LOWER(semester) LIKE '%first%' THEN 1
                         ELSE 0
                     END DESC,
                     academic_period_id DESC
            LIMIT 1
        """)
    current_period = cursor.fetchone()
    if not current_period:
        return student, None, None

    previous_period = _get_latest_student_enrolled_period(
        cursor, student[0], current_period
    )
    return student, current_period, previous_period


def _ensure_enrollment_control_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollment_control (
            control_id INTEGER PRIMARY KEY CHECK (control_id = 1),
            is_open INTEGER NOT NULL DEFAULT 0,
            updated_by INTEGER,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            academic_period_id INTEGER,
            year_levels TEXT NOT NULL DEFAULT '',
            FOREIGN KEY (updated_by) REFERENCES users(user_id),
            FOREIGN KEY (academic_period_id)
                REFERENCES academic_periods(academic_period_id)
        )
    """)
    cursor.execute("PRAGMA table_info(enrollment_control)")
    columns = {row[1] for row in cursor.fetchall()}
    if "academic_period_id" not in columns:
        cursor.execute("""
            ALTER TABLE enrollment_control
            ADD COLUMN academic_period_id INTEGER
                REFERENCES academic_periods(academic_period_id)
        """)
    if "year_levels" not in columns:
        cursor.execute("""
            ALTER TABLE enrollment_control
            ADD COLUMN year_levels TEXT NOT NULL DEFAULT ''
        """)
    cursor.execute("""
        INSERT OR IGNORE INTO enrollment_control (control_id, is_open)
        VALUES (1, 0)
    """)


def create_academic_period(admin_user_id, school_year, semester):
    """Create an academic period; only an Admin may manage enrollment periods."""
    school_year = str(school_year or "").strip()
    semester = str(semester or "").strip()
    allowed_semesters = ("First Semester", "Second Semester", "Summer")
    if not school_year:
        return False, "Enter a school year (example: 2026-2027)."
    if semester not in allowed_semesters:
        return False, "Select First Semester, Second Semester, or Summer."

    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (admin_user_id,))
        account = cursor.fetchone()
        if not account or account[0] != "Admin" or account[1] != "Active":
            return False, "Access denied. An active Admin account is required to add an academic period."
        cursor.execute("""
            INSERT OR IGNORE INTO academic_periods (school_year, semester)
            VALUES (?, ?)
        """, (school_year, semester))
        cursor.execute("""
            SELECT academic_period_id FROM academic_periods
            WHERE school_year = ? AND semester = ?
        """, (school_year, semester))
        period = cursor.fetchone()
        connection.commit()
        return True, {
            "academic_period_id": period[0],
            "school_year": school_year,
            "semester": semester,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_enrollment_control_details():
    """Return the current control setting and all configured academic periods."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_enrollment_control_table(cursor)
        cursor.execute("""
            SELECT is_open, updated_at, academic_period_id, year_levels
            FROM enrollment_control WHERE control_id = 1
        """)
        control = cursor.fetchone()
        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            ORDER BY academic_period_id DESC
        """)
        periods = cursor.fetchall()
        connection.commit()
        return {
            "is_open": bool(control and control[0]),
            "updated_at": control[1] if control else None,
            "academic_period_id": control[2] if control else None,
            "year_levels": tuple(x for x in (control[3] or "").split("|") if x) if control else (),
            "periods": periods,
        }
    except sqlite3.Error as error:
        connection.rollback()
        print("Error reading enrollment control details:", error)
        return {
            "is_open": False, "updated_at": None,
            "academic_period_id": None, "year_levels": (), "periods": [],
        }
    finally:
        connection.close()


def get_enrollment_control_status(year_level=None):
    """Return whether student enrollment requests are currently open."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_enrollment_control_table(cursor)
        cursor.execute("SELECT is_open, updated_at, year_levels FROM enrollment_control WHERE control_id = 1")
        row = cursor.fetchone()
        connection.commit()
        if not row or not row[0]:
            return False, (row[1] if row else None)
        if year_level is not None:
            aliases = {"first year": "1st Year", "second year": "2nd Year", "third year": "3rd Year", "fourth year": "4th Year"}
            normalized = aliases.get(str(year_level).strip().casefold(), str(year_level).strip())
            if normalized not in (row[2] or "").split("|"):
                return False, row[1]
        return True, row[1]
    except sqlite3.Error as error:
        connection.rollback()
        print("Error reading enrollment control:", error)
        return False, None
    finally:
        connection.close()


def set_enrollment_control(admin_user_id, is_open, academic_period_id=None, year_levels=None):
    """Allow only Admin to open/close enrollment for a selected academic period."""
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (admin_user_id,))
        account = cursor.fetchone()
        if not account or account[0] != "Admin" or account[1] != "Active":
            return False, "Access denied. An active Admin account is required to open or close enrollment."
        _ensure_enrollment_control_table(cursor)
        if is_open:
            if not academic_period_id:
                return False, "Select a school year and semester before opening enrollment."
            cursor.execute("""
                SELECT academic_period_id FROM academic_periods
                WHERE academic_period_id = ?
            """, (academic_period_id,))
            if not cursor.fetchone():
                return False, "The selected academic period does not exist."
            allowed_years = {"1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"}
            selected_years = tuple(dict.fromkeys(str(value).strip() for value in (year_levels or ())))
            if not selected_years or any(value not in allowed_years for value in selected_years):
                return False, "Select at least one valid year level before opening enrollment."
        else:
            selected_years = None
        cursor.execute("""
            UPDATE enrollment_control
            SET is_open = ?, updated_by = ?, updated_at = CURRENT_TIMESTAMP,
                academic_period_id = COALESCE(?, academic_period_id),
                year_levels = CASE
                    WHEN ? = 1 THEN ?
                    WHEN ? IS NOT NULL THEN ''
                    ELSE year_levels
                END
            WHERE control_id = 1
        """, (1 if is_open else 0, admin_user_id, academic_period_id,
              1 if is_open else 0, "|".join(selected_years or ()),
              academic_period_id if not is_open else None))
        connection.commit()
        return True, ("Enrollment is now OPEN." if is_open else "Enrollment is now CLOSED.")
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def _is_released_passing_grade(value):
    """Return True only for a released numeric grade from 1.00 to 3.00."""
    try:
        from decimal import Decimal, InvalidOperation
        grade = Decimal(str(value).strip())
        return grade.is_finite() and Decimal("1.00") <= grade <= Decimal("3.00")
    except (InvalidOperation, ValueError, TypeError):
        return False


def _normalize_subject_code(value):
    """Normalize a subject code, ignoring letter case and internal whitespace."""
    return "".join(str(value or "").split()).upper()


def _find_student_curriculum_subject(cursor, program_code, subject_code):
    """Find a subject in the student's own curriculum, like the checklist."""
    cursor.execute("""
        SELECT s.subject_id, s.subject_code, s.subject_title
        FROM programs p
        JOIN curriculum_subjects cs ON cs.program_id = p.program_id
        JOIN subjects s ON s.subject_id = cs.subject_id
        WHERE UPPER(REPLACE(TRIM(p.program_code), ' ', ''))
                  = UPPER(REPLACE(TRIM(?), ' ', ''))
          AND UPPER(REPLACE(REPLACE(TRIM(s.subject_code), ' ', ''), char(9), '')) = ?
        LIMIT 1
    """, (program_code, subject_code))
    return cursor.fetchone()



def _classification_year_rank(value):
    normalized = normalize_year_level(value)
    return {"1st Year": 1, "2nd Year": 2, "3rd Year": 3, "4th Year": 4}.get(normalized)


def _get_classification_missing_subjects(cursor, user_id, classification):
    """Check every required curriculum subject from earlier year levels."""
    classification = str(classification or "").strip()
    is_irregular = classification == "Irregular"
    target_rank = _classification_year_rank(classification)
    if not is_irregular and target_rank is None:
        return {"missing": [], "total": 0, "error": "Select a valid year-level classification."}
    cursor.execute("""
        SELECT st.student_record_id, st.program
        FROM students st JOIN users u ON u.user_id = st.user_id
        WHERE st.user_id = ? AND u.role = 'Student'
          AND COALESCE(u.account_status, 'Active') = 'Active'
    """, (user_id,))
    student = cursor.fetchone()
    if not student:
        return {"missing": [], "total": 0, "error": "Active student record not found."}

    # Irregular is the valid path when a student's curriculum is incomplete.
    # Existing released grades do not disqualify the student from Irregular;
    # they only prevent restarting as 1st Year. Higher year levels are checked
    # below against all required subjects from earlier curriculum years.
    if is_irregular:
        return {
            "missing": [], "total": 0,
            "existing_released_grades": None, "error": None,
        }

    # A student with released grades cannot restart as a new 1st Year student.
    if target_rank == 1:
        cursor.execute("""
            SELECT COUNT(DISTINCT subject_code)
            FROM (
                SELECT s.subject_code AS subject_code
                FROM student_subjects ss
                JOIN grades g ON g.student_subject_id = ss.student_subject_id
                JOIN curriculum_subjects cs
                  ON cs.curriculum_subject_id = ss.curriculum_subject_id
                JOIN programs p ON p.program_id = cs.program_id
                JOIN subjects s ON s.subject_id = cs.subject_id
                WHERE ss.student_record_id = ?
                  AND UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                      UPPER(REPLACE(TRIM(?), ' ', ''))
                  AND g.is_released = 1
                  AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                UNION
                SELECT s.subject_code AS subject_code
                FROM enrollment_requests er
                JOIN enrollment_request_subjects ers
                  ON ers.request_id = er.request_id
                JOIN programs p
                  ON UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                     UPPER(REPLACE(TRIM(?), ' ', ''))
                JOIN subjects s
                  ON UPPER(REPLACE(TRIM(s.subject_code), ' ', '')) =
                     UPPER(REPLACE(TRIM(ers.subject_code), ' ', ''))
                JOIN curriculum_subjects cs
                  ON cs.program_id = p.program_id
                 AND cs.subject_id = s.subject_id
                WHERE er.student_record_id = ?
                  AND er.status = 'Grades Released'
                  AND COALESCE(ers.previous_grade_released, 0) = 1
            ) released_history
        """, (student[0], student[1], student[1], student[0]))
        released_grade_count = int(cursor.fetchone()[0] or 0)
        if released_grade_count:
            return {
                "missing": [], "total": released_grade_count,
                "existing_released_grades": released_grade_count,
                "error": (
                    f"Cannot select {classification}. We found "
                    f"{released_grade_count} subject(s) with released grades "
                    "in your curriculum. Choose the year level supported by "
                    "your completed curriculum subjects, or ask the Registrar "
                    "to review your academic records."
                ),
            }
        return {
            "missing": [], "total": 0,
            "existing_released_grades": 0, "error": None,
        }

    cursor.execute("PRAGMA table_info(curriculum_subjects)")
    columns = {row[1] for row in cursor.fetchall()}
    filters = []
    if "is_required" in columns:
        filters.append("COALESCE(cs.is_required, 1) = 1")
    if "is_active" in columns:
        filters.append("COALESCE(cs.is_active, 1) = 1")
    curriculum_filter = (" AND " + " AND ".join(filters)) if filters else ""

    cursor.execute(f"""
        SELECT cs.curriculum_subject_id, cs.year_level, cs.semester,
               s.subject_code, s.subject_title,
               COALESCE(
                   (
                       SELECT g.final_grade
                       FROM student_subjects ss
                       JOIN grades g ON g.student_subject_id = ss.student_subject_id
                       WHERE ss.student_record_id = ?
                         AND ss.curriculum_subject_id = cs.curriculum_subject_id
                         AND g.is_released = 1
                         AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                       ORDER BY ss.created_at ASC, ss.student_subject_id DESC
                       LIMIT 1
                   ),
                   (
                       SELECT ers.previous_grade
                       FROM enrollment_requests er
                       JOIN enrollment_request_subjects ers ON ers.request_id = er.request_id
                       WHERE er.student_record_id = ?
                         AND er.status = 'Grades Released'
                         AND COALESCE(ers.previous_grade_released, 0) = 1
                         AND UPPER(TRIM(ers.subject_code)) = UPPER(TRIM(s.subject_code))
                         AND NOT EXISTS (
                             SELECT 1 FROM student_subjects ss_drop
                             WHERE ss_drop.student_record_id = ?
                               AND ss_drop.curriculum_subject_id = cs.curriculum_subject_id
                               AND UPPER(TRIM(COALESCE(ss_drop.status, ''))) = 'DROP'
                         )
                       ORDER BY er.request_id DESC, ers.request_subject_id DESC
                       LIMIT 1
                   )
               ) AS released_grade
        FROM programs p
        JOIN curriculum_subjects cs ON cs.program_id = p.program_id
        JOIN subjects s ON s.subject_id = cs.subject_id
        WHERE UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
              UPPER(REPLACE(TRIM(?), ' ', ''))
        {curriculum_filter}
        ORDER BY cs.display_order, s.subject_code
    """, (student[0], student[0], student[0], student[1]))
    rows = cursor.fetchall()

    def year_rank(value):
        return {
            "1st year": 1, "first year": 1,
            "2nd year": 2, "second year": 2,
            "3rd year": 3, "third year": 3,
            "4th year": 4, "fourth year": 4,
        }.get(str(value or "").strip().casefold())

    required = [
        row for row in rows
        if year_rank(row[1]) is not None and year_rank(row[1]) < target_rank
    ]
    if not required:
        return {
            "missing": [], "total": 0,
            "error": "No required subjects were found in the earlier-year curriculum. Please contact the Registrar or Program Chair to verify the curriculum setup.",
        }
    missing = []
    for row in required:
        if not _is_released_passing_grade(row[5]):
            missing.append({
                "year_level": row[1], "semester": row[2],
                "subject_code": row[3], "subject_title": row[4],
                "grade": row[5],
            })
    return {"missing": missing, "total": len(required), "error": None}


def get_student_classification_eligibility(user_id, classification):
    """Return whether released passing grades support the requested classification."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        result = _get_classification_missing_subjects(cursor, user_id, classification)
        connection.commit()
        if result["error"] or result["missing"]:
            return False, result
        return True, result
    except sqlite3.Error as error:
        connection.rollback()
        return False, {"missing": [], "total": 0,
                       "error": f"Unable to validate curriculum grades: {error}"}
    finally:
        connection.close()


def _determine_previous_term_classification(
    cursor, student_record_id, period_id, year_level=None
):
    """Derive classification from completed required curriculum years.

    Only released passing grades (1.00-3.00) count. A year is completed
    when every active/required subject in that curriculum year has such a
    grade, regardless of the term in which the grade was earned.
    """
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'students'")
    if not cursor.fetchone():
        # Compatibility path for legacy/minimal database fixtures.
        profile_year = normalize_year_level(year_level) or "Irregular"
        if not period_id:
            return profile_year, False
        cursor.execute("""
            SELECT enrollment_id FROM enrollments
            WHERE student_record_id = ? AND academic_period_id = ?
              AND status = 'Enrolled'
            ORDER BY enrollment_id DESC LIMIT 1
        """, (student_record_id, period_id))
        if not cursor.fetchone():
            return profile_year, False
        cursor.execute("""
            SELECT ss.status, g.final_grade, g.is_released
            FROM student_subjects ss
            LEFT JOIN grades g ON g.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ? AND ss.academic_period_id = ?
        """, (student_record_id, period_id))
        subjects = cursor.fetchall()
        completed = bool(subjects) and all(
            str(status or "").strip().upper() != "DROP"
            and bool(released)
            and _is_released_passing_grade(grade)
            for status, grade, released in subjects
        )
        return (profile_year if completed else "Irregular"), True
    cursor.execute("""
        SELECT program
        FROM students
        WHERE student_record_id = ?
    """, (student_record_id,))
    student = cursor.fetchone()
    if not student or not student[0]:
        return "1st Year", bool(period_id)

    program_code = student[0]
    cursor.execute("PRAGMA table_info(curriculum_subjects)")
    curriculum_columns = {row[1] for row in cursor.fetchall()}
    if not curriculum_columns:
        return normalize_year_level(year_level) or "1st Year", bool(period_id)

    filters = []
    if "is_required" in curriculum_columns:
        filters.append("COALESCE(cs.is_required, 1) = 1")
    if "is_active" in curriculum_columns:
        filters.append("COALESCE(cs.is_active, 1) = 1")
    curriculum_filter = (" AND " + " AND ".join(filters)) if filters else ""

    cursor.execute(f"""
        SELECT cs.year_level, cs.curriculum_subject_id,
               COALESCE(
                   (
                       SELECT g.final_grade
                       FROM student_subjects ss
                       JOIN grades g ON g.student_subject_id = ss.student_subject_id
                       WHERE ss.student_record_id = ?
                         AND ss.curriculum_subject_id = cs.curriculum_subject_id
                         AND g.is_released = 1
                         AND UPPER(TRIM(COALESCE(ss.status, ''))) <> 'DROP'
                       ORDER BY ss.student_subject_id DESC
                       LIMIT 1
                   ),
                   (
                       SELECT ers.previous_grade
                       FROM enrollment_requests er
                       JOIN enrollment_request_subjects ers
                         ON ers.request_id = er.request_id
                       JOIN subjects prior_subject
                         ON UPPER(REPLACE(TRIM(prior_subject.subject_code), ' ', '')) =
                            UPPER(REPLACE(TRIM(ers.subject_code), ' ', ''))
                       WHERE er.student_record_id = ?
                         AND er.status = 'Grades Released'
                         AND COALESCE(ers.previous_grade_released, 0) = 1
                         AND prior_subject.subject_id = cs.subject_id
                       ORDER BY er.request_id DESC, ers.request_subject_id DESC
                       LIMIT 1
                   )
               ) AS released_grade
        FROM programs p
        JOIN curriculum_subjects cs ON cs.program_id = p.program_id
        WHERE UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
              UPPER(REPLACE(TRIM(?), ' ', ''))
        {curriculum_filter}
    """, (student_record_id, student_record_id, program_code))
    rows = cursor.fetchall()

    def rank(value):
        return {
            "1st year": 1, "first year": 1,
            "2nd year": 2, "second year": 2,
            "3rd year": 3, "third year": 3,
            "4th year": 4, "fourth year": 4,
        }.get(str(value or "").strip().casefold())

    year_subjects = {1: [], 2: [], 3: [], 4: []}
    has_any_released_grade = False
    for year_value, _curriculum_subject_id, grade in rows:
        year = rank(year_value)
        if year is None:
            continue
        year_subjects[year].append(grade)
        if grade is not None:
            has_any_released_grade = True

    # No released grade history means the student is starting the curriculum.
    if not has_any_released_grade:
        return "1st Year", bool(period_id)

    completed_years = 0
    for year in range(1, 5):
        subjects = year_subjects[year]
        if not subjects or not all(_is_released_passing_grade(g) for g in subjects):
            break
        completed_years = year

    if completed_years == 0:
        return "Irregular", bool(period_id)
    if completed_years >= 4:
        return "4th Year", bool(period_id)
    return ("2nd Year", "3rd Year", "4th Year")[completed_years - 1], bool(period_id)


def get_student_enrollment_context(user_id):
    """Return current period, previous period, and student's prior subjects."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        student, current_period, previous_period = _get_student_and_period(
            cursor, user_id
        )
        connection.commit()
        if not student:
            return False, "Student record not found."
        if not current_period:
            return False, "No academic period is configured."

        previous_subjects = []
        previous_enrollment_type = None
        has_previous_enrolled = False
        if previous_period:
            cursor.execute("""
                SELECT e.enrollment_id, er.student_type,
                       COUNT(ss.student_subject_id)
                FROM enrollments e
                LEFT JOIN enrollment_requests er
                    ON er.student_record_id = e.student_record_id
                   AND er.academic_period_id = e.academic_period_id
                LEFT JOIN student_subjects ss
                    ON ss.student_record_id = e.student_record_id
                   AND ss.academic_period_id = e.academic_period_id
                WHERE e.student_record_id = ?
                  AND e.academic_period_id = ?
                  AND e.status = 'Enrolled'
                GROUP BY e.enrollment_id, er.student_type
                ORDER BY e.enrollment_id DESC
                LIMIT 1
            """, (student[0], previous_period[0]))
            prior_enrollment = cursor.fetchone()
            if prior_enrollment:
                has_previous_enrolled = True
                previous_enrollment_type = prior_enrollment[1]
                if prior_enrollment[2]:
                    cursor.execute("""
                        SELECT
                            ss.student_subject_id,
                            sub.subject_code,
                            sub.subject_title,
                            COALESCE(ss.instructor_name, '')
                        FROM student_subjects ss
                        JOIN curriculum_subjects cs
                            ON cs.curriculum_subject_id = ss.curriculum_subject_id
                        JOIN subjects sub ON sub.subject_id = cs.subject_id
                        WHERE ss.student_record_id = ?
                          AND ss.academic_period_id = ?
                        ORDER BY cs.display_order, sub.subject_code
                    """, (student[0], previous_period[0]))
                    previous_subjects = cursor.fetchall()

        recommended_classification, has_previous_enrolled = (
            _determine_previous_term_classification(
                cursor, student[0], previous_period[0] if previous_period else None,
                student[2]
            )
        )
        required_student_type = (
            "Irregular" if recommended_classification == "Irregular" else "Regular"
        )
        allowed_student_types = (required_student_type,)

        cursor.execute("""
            SELECT request_id, student_type, status, submitted_at,
                   verification_notes, student_classification
            FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
        """, (student[0], current_period[0]))
        existing_request = cursor.fetchone()
        is_correction_resubmission = bool(
            existing_request and existing_request[2] == "For Correction"
        )
        _ensure_enrollment_control_table(cursor)
        cursor.execute("""
            SELECT is_open, year_levels FROM enrollment_control WHERE control_id = 1
        """)
        control = cursor.fetchone()
        open_year_levels = tuple(
            value for value in (control[1] or "").split("|") if value
        ) if control else ()
        enrollment_open = is_correction_resubmission or bool(
            control and control[0] and open_year_levels
        )

        return True, {
            "student_record_id": student[0],
            "program": student[1],
            "current_period": current_period,
            "previous_period": previous_period,
            "enrollment_open": enrollment_open,
            "open_year_levels": open_year_levels,
            "previous_subjects": previous_subjects,
            "has_previous_enrolled": has_previous_enrolled,
            "previous_enrollment_type": previous_enrollment_type,
            "required_student_type": required_student_type,
            "allowed_student_types": allowed_student_types,
            "recommended_classification": recommended_classification,
            "requires_manual_subject_history": not bool(previous_subjects),
            "existing_request": existing_request,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_student_enrollment_request_for_correction(user_id):
    """Load the student's saved request entries only while it is For Correction."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        student, current_period, _previous_period = _get_student_and_period(
            cursor, user_id
        )
        if not student or not current_period:
            return False, "Student record or current academic period not found."

        cursor.execute("""
            SELECT request_id, status
            FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
        """, (student[0], current_period[0]))
        request = cursor.fetchone()
        if not request:
            return False, "No enrollment request was found for correction."
        if request[1] != "For Correction":
            return False, "This enrollment request is not open for student correction."

        cursor.execute("""
            SELECT previous_student_subject_id, subject_code, subject_title,
                   student_reported_instructor, previous_school_year,
                   previous_semester
            FROM enrollment_request_subjects
            WHERE request_id = ?
            ORDER BY request_subject_id
        """, (request[0],))
        subjects = cursor.fetchall()
        connection.commit()
        return True, {
            "request_id": request[0],
            "status": request[1],
            "subjects": subjects,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def _archive_enrollment_request_revision(cursor, request_id):
    """Snapshot the current request and its subjects before a resubmission."""
    cursor.execute("""
        SELECT student_type, student_classification, status, submitted_at,
               verified_by, verified_at, verification_notes,
               program_chair_verified_by, program_chair_verified_at,
               program_chair_decision, program_chair_reason
        FROM enrollment_requests
        WHERE request_id = ?
    """, (request_id,))
    request = cursor.fetchone()
    if not request:
        raise ValueError("Enrollment request to archive was not found.")

    cursor.execute("""
        SELECT COALESCE(MAX(revision_number), 0) + 1
        FROM enrollment_request_revision_history
        WHERE request_id = ?
    """, (request_id,))
    revision_number = cursor.fetchone()[0]
    cursor.execute("""
        INSERT INTO enrollment_request_revision_history
            (request_id, revision_number, student_type, student_classification,
             status, submitted_at, verified_by, verified_at, verification_notes,
             program_chair_verified_by, program_chair_verified_at,
             program_chair_decision, program_chair_reason)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (request_id, revision_number, *request))
    history_id = cursor.lastrowid

    cursor.execute("""
        INSERT INTO enrollment_request_revision_subjects
            (revision_history_id, source_request_subject_id,
             previous_student_subject_id, subject_code, subject_title,
             student_reported_instructor, previous_school_year,
             previous_semester, previous_grade, grade_encoded_by,
             grade_encoded_at, previous_grade_released)
        SELECT ?, request_subject_id, previous_student_subject_id,
               subject_code, subject_title, student_reported_instructor,
               previous_school_year, previous_semester, previous_grade,
               grade_encoded_by, grade_encoded_at, previous_grade_released
        FROM enrollment_request_subjects
        WHERE request_id = ?
        ORDER BY request_subject_id
    """, (history_id, request_id))
    return history_id


def submit_student_enrollment_request(
    user_id, student_type, subject_entries
):
    """Submit prior-subject details for the student's latest academic period."""
    student_type = str(student_type or "").strip()
    if student_type not in STUDENT_TYPES:
        return False, "Select 1st Year, 2nd Year, 3rd Year, 4th Year, or Irregular."

    if not isinstance(subject_entries, (list, tuple)):
        return False, "The submitted previous-subject list is invalid."
    entries = subject_entries
    if any(not isinstance(item, dict) for item in entries):
        return False, "Each previous-subject entry must be a valid form entry."
    connection = connect_db()
    set_audit_actor(connection, user_id)
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        student, current_period, previous_period = _get_student_and_period(
            cursor, user_id
        )
        if not student:
            return False, "Student record not found."
        account_state = cursor.execute("""
            SELECT COALESCE(u.account_status, 'Active'),
                   COALESCE(st.academic_status, 'Continuing')
            FROM users u JOIN students st ON st.user_id=u.user_id
            WHERE u.user_id=?
        """, (user_id,)).fetchone()
        if not account_state or account_state[0] != "Active":
            return False, "Your account is inactive or suspended. Please contact the Registrar."
        if account_state[1] != "Continuing":
            return False, f"Your academic status is {account_state[1]}. New enrollment requests are not allowed."
        if not current_period:
            return False, "No academic period is configured."
        cursor.execute("""
            SELECT request_id, status FROM enrollment_requests
            WHERE student_record_id = ? AND academic_period_id = ?
        """, (student[0], current_period[0]))
        existing = cursor.fetchone()
        if existing and existing[1] != "For Correction":
            return False, (
                "An enrollment request already exists for this academic period. "
                "Duplicate enrollment submissions are not allowed."
            )
        is_correction_resubmission = bool(
            existing and existing[1] == "For Correction"
        )

        _ensure_enrollment_control_table(cursor)
        cursor.execute("SELECT is_open, year_levels FROM enrollment_control WHERE control_id = 1")
        enrollment_control = cursor.fetchone()
        permitted_years = (enrollment_control[1] or "").split("|") if enrollment_control else []
        if not is_correction_resubmission and (
            not enrollment_control or not enrollment_control[0]
        ):
            return False, "Enrollment is currently closed. Please wait for the Admin to open enrollment."

        # Validate the selected classification against required earlier-year
        # curriculum subjects. All such subjects must have released passing grades.
        eligibility = _get_classification_missing_subjects(cursor, user_id, student_type)
        if eligibility["error"]:
            return False, eligibility["error"]
        if eligibility["missing"]:
            first_missing = eligibility["missing"][0]
            return False, (
                f"Cannot select {student_type}. {len(eligibility['missing'])} "
                f"required earlier-year subject(s) still need released passing grades. "
                f"First missing: {first_missing['subject_code']} - "
                f"{first_missing['subject_title']} "
                f"({first_missing['year_level']}, {first_missing['semester']})."
            )

        enrollment_year = (
            student_type if student_type != "Irregular"
            else (normalize_year_level(student[2]) or str(student[2]).strip())
        )
        if not is_correction_resubmission and enrollment_year not in permitted_years:
            return False, (
                f"Enrollment is not open for {student_type}. "
                "Please wait for the Admin to open the corresponding year level."
            )

        # Keep the existing database values for backward compatibility and
        # Registrar routing: year-level classifications are stored as Regular.
        stored_student_type = (
            "Irregular" if student_type == "Irregular" else "Regular"
        )

        prepared = []
        prior = []
        if previous_period:
            cursor.execute("""
                SELECT ss.student_subject_id, sub.subject_code,
                       sub.subject_title, COALESCE(ss.instructor_name, '')
                FROM student_subjects ss
                JOIN curriculum_subjects cs
                    ON cs.curriculum_subject_id = ss.curriculum_subject_id
                JOIN subjects sub ON sub.subject_id = cs.subject_id
                WHERE ss.student_record_id = ?
                  AND ss.academic_period_id = ?
                ORDER BY cs.display_order, sub.subject_code
            """, (student[0], previous_period[0]))
            prior = cursor.fetchall()

        if prior:
            supplied = {}
            additional_entries = []
            for item in entries:
                if "previous_student_subject_id" not in item:
                    additional_entries.append(item)
                    continue
                try:
                    previous_subject_id = int(item["previous_student_subject_id"])
                except (KeyError, TypeError, ValueError):
                    return False, "The submitted previous-subject list is invalid."
                if previous_subject_id in supplied:
                    return False, "Duplicate previous-subject entries are not allowed."
                instructor_value = item.get("instructor", "")
                if not isinstance(instructor_value, str):
                    return False, "Enter a valid previous instructor name."
                supplied[previous_subject_id] = instructor_value.strip()

            expected_ids = {subject[0] for subject in prior}
            if set(supplied) != expected_ids:
                return False, "Keep all recorded previous subjects and enter each instructor name."

            for subject in prior:
                instructor = supplied.get(subject[0], "")
                if not instructor:
                    return False, (
                        f"Please enter the previous instructor for "
                        f"{subject[1]} - {subject[2]}."
                    )
                prepared.append((
                    subject[0], subject[1], subject[2], instructor,
                    previous_period[1], previous_period[2]
                ))
            entries_to_validate = additional_entries
        else:
            if not entries:
                return False, "Add at least one subject you previously took."
            entries_to_validate = entries

        for item in entries_to_validate:
            code_value = item.get("subject_code", "")
            instructor_value = item.get("instructor", "")
            start_year_value = item.get("school_year_start", "")
            end_year_value = item.get("school_year_end", "")
            # Backward compatibility for older clients that sent "2024-2025".
            if not start_year_value and not end_year_value:
                legacy_school_year = str(item.get("school_year", "")).strip()
                if "-" in legacy_school_year:
                    start_year_value, end_year_value = [
                        part.strip() for part in legacy_school_year.split("-", 1)
                    ]
            semester_value = item.get("semester", "")
            if not all(isinstance(value, str) for value in (
                code_value, instructor_value, start_year_value,
                end_year_value, semester_value
            )):
                return False, "All previous-subject details must be valid text."
            code = _normalize_subject_code(code_value)
            instructor = instructor_value.strip()
            start_year = start_year_value.strip()
            end_year = end_year_value.strip()
            semester = semester_value.strip()
            if not all((code, instructor, start_year, end_year, semester)):
                return False, (
                    "Complete the subject code, instructor, both school-year "
                    "years, and semester for every added subject."
                )
            if (
                not start_year.isdigit() or not end_year.isdigit()
                or len(start_year) != 4 or len(end_year) != 4
                or int(end_year) != int(start_year) + 1
            ):
                return False, "Enter a valid School Year range, for example 2024 - 2025."
            if semester not in ("First Semester", "Second Semester", "Summer"):
                return False, "Select a valid semester for every previous subject."

            catalog_subject = _find_student_curriculum_subject(cursor, student[1], code)
            if not catalog_subject:
                return False, (
                    f"Invalid subject code: {code}. Please check the subject "
                    "code against your program's Curriculum Checklist before submitting."
                )
            prepared.append((
                None, catalog_subject[1], catalog_subject[2], instructor,
                f"{start_year}-{end_year}", semester
            ))

        cursor.execute("""
            SELECT enrollment_id FROM enrollments
            WHERE student_record_id = ? AND academic_period_id = ?
            LIMIT 1
        """, (student[0], current_period[0]))
        if cursor.fetchone():
            return False, (
                "An enrollment record already exists for this academic period. "
                "Duplicate enrollment is not allowed."
            )

        if existing:
            request_id = existing[0]
            # Keep the previous decision, Registrar feedback, and submitted
            # subject/grade details before replacing the active revision.
            _archive_enrollment_request_revision(cursor, request_id)
            _touch_enrollment_request_activity(cursor, request_id)
            cursor.execute("""
                UPDATE enrollment_requests
                SET student_type = ?, student_classification = ?,
                    status = 'Pending Verification',
                    submitted_at = CURRENT_TIMESTAMP,
                    verified_by = NULL, verified_at = NULL,
                    verification_notes = NULL
                WHERE request_id = ?
                  AND status = 'For Correction'
            """, (stored_student_type, student_type, request_id))
            if cursor.rowcount != 1:
                connection.rollback()
                return False, (
                    "This enrollment request is no longer awaiting correction. "
                    "Refresh the enrollment page and review its current status."
                )
            cursor.execute(
                "DELETE FROM enrollment_request_subjects WHERE request_id = ?",
                (request_id,)
            )
        else:
            cursor.execute("""
                INSERT INTO enrollment_requests
                    (student_record_id, academic_period_id, student_type,
                     student_classification)
                VALUES (?, ?, ?, ?)
            """, (student[0], current_period[0], stored_student_type, student_type))
            request_id = cursor.lastrowid

        cursor.executemany("""
            INSERT INTO enrollment_request_subjects
                (request_id, previous_student_subject_id,
                 subject_code, subject_title, student_reported_instructor,
                 previous_school_year, previous_semester)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [
            (request_id, previous_id, code, title, instructor,
             school_year, semester)
            for previous_id, code, title, instructor, school_year, semester in prepared
        ])
        connection.commit()
        return True, {
            "request_id": request_id,
            "status": "Pending Verification",
            "subject_count": len(prepared),
        }
    except sqlite3.IntegrityError as error:
        connection.rollback()
        error_text = str(error).lower()
        if "unique constraint failed" in error_text and (
            "enrollment_requests.student_record_id" in error_text
            or "enrollment_requests.academic_period_id" in error_text
        ):
            return False, (
                "An enrollment request already exists for this academic period. "
                "Duplicate enrollment submissions are not allowed."
            )
        return False, f"Database error: {error}"
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_registrar_enrollment_requests(
    registrar_user_id, status="All", page=1, page_size=10
):
    """Return one database-paginated page within the caller's authorized scope."""
    try:
        page = max(1, int(page))
        page_size = min(50, max(1, int(page_size)))
    except (TypeError, ValueError):
        return False, "Invalid page settings."

    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (registrar_user_id,))
        role = cursor.fetchone()
        if not role or role[0] not in ("Admin", "Registrar") or role[1] != "Active":
            return False, "Access denied."

        _mark_abandoned_enrollment_requests(cursor)
        where_parts = []
        params = []
        if status and status != "All":
            where_parts.append("er.status = ?")
            params.append(status)

        if role[0] == "Registrar":
            cursor.execute("""
                SELECT p.program_code, ra.slot
                FROM registrar_assignments ra
                JOIN programs p ON p.program_id = ra.program_id
                WHERE ra.user_id = ?
            """, (registrar_user_id,))
            assignment = cursor.fetchone()
            if not assignment:
                return False, "Access denied. No Registrar program and slot are assigned."

            program_code, assigned_slot = assignment
            where_parts.append(
                "UPPER(REPLACE(REPLACE(st.program, ' ', ''), char(9), '')) = ?"
            )
            params.append(normalize_program_code(program_code))

            classification_slot = """
                CASE
                    WHEN LOWER(TRIM(er.student_type)) = 'irregular'
                        THEN 'Irregular'
                    WHEN LOWER(TRIM(er.student_type)) = 'transferee'
                        THEN 'Transferee'
                    WHEN LOWER(TRIM(er.student_type)) = 'regular' THEN
                        CASE
                            WHEN LOWER(REPLACE(TRIM(er.student_classification), ' ', '')) =
                                 LOWER(REPLACE(TRIM(st.year_level), ' ', ''))
                                THEN er.student_classification
                            ELSE CASE LOWER(REPLACE(REPLACE(TRIM(st.year_level), ' ', ''), char(9), ''))
                                WHEN '1styear' THEN '1st Year'
                                WHEN 'firstyear' THEN '1st Year'
                                WHEN '1year' THEN '1st Year'
                                WHEN '2ndyear' THEN '2nd Year'
                                WHEN 'secondyear' THEN '2nd Year'
                                WHEN '2year' THEN '2nd Year'
                                WHEN '3rdyear' THEN '3rd Year'
                                WHEN 'thirdyear' THEN '3rd Year'
                                WHEN '3year' THEN '3rd Year'
                                WHEN '4thyear' THEN '4th Year'
                                WHEN 'fourthyear' THEN '4th Year'
                                WHEN '4year' THEN '4th Year'
                                ELSE NULL
                            END
                        END
                    WHEN er.student_classification IN
                        ('1st Year', '2nd Year', '3rd Year', '4th Year', 'Irregular')
                        THEN er.student_classification
                    ELSE NULL
                END
            """
            where_parts.append(f"({classification_slot}) = ?")
            params.append(assigned_slot)

        where_sql = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""
        from_sql = """
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = er.academic_period_id
        """
        cursor.execute("SELECT COUNT(*) " + from_sql + where_sql, params)
        total = cursor.fetchone()[0]
        offset = (page - 1) * page_size
        cursor.execute("""
            SELECT er.request_id, st.student_record_id, st.student_id,
                   u.full_name, st.program, st.year_level,
                   CASE
                       WHEN LOWER(TRIM(er.student_type)) = 'irregular'
                           THEN 'Irregular'
                       WHEN LOWER(TRIM(er.student_type)) = 'regular'
                           THEN COALESCE(er.student_classification, st.year_level)
                       WHEN LOWER(TRIM(er.student_type)) = 'transferee'
                           THEN 'Transferee'
                       WHEN er.student_classification IN
                           ('1st Year', '2nd Year', '3rd Year', '4th Year', 'Irregular')
                           THEN er.student_classification
                       ELSE st.year_level
                   END AS student_classification,
                   ap.school_year, ap.semester,
                   er.status, er.submitted_at, er.verification_notes
        """ + from_sql + where_sql + """
            ORDER BY er.submitted_at DESC, er.request_id DESC
            LIMIT ? OFFSET ?
        """, params + [page_size, offset])
        rows = cursor.fetchall()
        connection.commit()
        return True, {
            "rows": rows,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_enrollment_request_details(registrar_user_id, request_id):
    """Return request details only when the caller owns its assigned route."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (registrar_user_id,))
        role = cursor.fetchone()
        if not role or role[0] not in ("Admin", "Registrar") or role[1] != "Active":
            return False, "Access denied."
        cursor.execute("""
            SELECT er.request_id, st.student_id, u.full_name,
                   CASE
                       WHEN LOWER(TRIM(er.student_type)) = 'irregular'
                           THEN 'Irregular'
                       WHEN LOWER(TRIM(er.student_type)) = 'regular'
                           THEN COALESCE(er.student_classification, st.year_level)
                       WHEN LOWER(TRIM(er.student_type)) = 'transferee'
                           THEN 'Transferee'
                       WHEN er.student_classification IN
                           ('1st Year', '2nd Year', '3rd Year', '4th Year', 'Irregular')
                           THEN er.student_classification
                       ELSE st.year_level
                   END AS student_classification,
                   er.status, er.verification_notes,
                   ap.school_year, ap.semester,
                   (
                       SELECT e.status
                       FROM enrollments e
                       WHERE e.student_record_id = er.student_record_id
                         AND e.academic_period_id = er.academic_period_id
                       ORDER BY e.enrollment_id DESC
                       LIMIT 1
                   ) AS enrollment_status,
                   er.student_record_id
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = er.academic_period_id
            WHERE er.request_id = ?
        """, (request_id,))
        request = cursor.fetchone()
        if not request:
            return False, "Enrollment request not found."
        allowed, reason = registrar_can_access_student(
            cursor, registrar_user_id, request[9], request_id=request_id
        )
        if not allowed:
            return False, reason
        cursor.execute("""
            SELECT ers.request_subject_id, ers.previous_student_subject_id,
                   ers.subject_code, ers.subject_title,
                   ers.student_reported_instructor,
                   COALESCE(previous_ss.instructor_name, ''),
                   ers.previous_school_year, ers.previous_semester
            FROM enrollment_request_subjects ers
            LEFT JOIN student_subjects previous_ss
                ON previous_ss.student_subject_id =
                   ers.previous_student_subject_id
            WHERE ers.request_id = ?
            ORDER BY ers.request_subject_id
        """, (request_id,))
        subjects = cursor.fetchall()
        connection.commit()
        return True, {"request": request, "subjects": subjects}
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()



def get_enrollment_request_documents(registrar_user_id, request_id):
    """Load checklist and EAF documents after enforcing the request's route."""
    ok, details = get_enrollment_request_details(
        registrar_user_id, request_id
    )
    if not ok:
        return False, details

    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT st.user_id, st.student_id, st.program, st.year_level,
                   u.full_name, er.academic_period_id,
                   (
                       SELECT e.enrollment_id
                       FROM enrollments e
                       WHERE e.student_record_id = er.student_record_id
                         AND e.academic_period_id = er.academic_period_id
                       ORDER BY e.enrollment_id DESC
                       LIMIT 1
                   ) AS enrollment_id
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = st.user_id
            WHERE er.request_id = ?
        """, (request_id,))
        student = cursor.fetchone()
        if not student:
            return False, "Student record for this request was not found."
        connection.commit()
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Unable to load student documents: {error}"
    finally:
        connection.close()

    from BE_Curriculum import (
        get_student_curriculum_grades, get_student_enrolled_date
    )
    from BE_EAF import get_eaf_details

    curriculum = get_student_curriculum_grades(student[0], student[2], allow_inactive=True)
    enrolled_date = get_student_enrolled_date(student[0], allow_inactive=True)
    eaf_data = None
    if student[6] is not None:
        eaf_ok, eaf_result = get_eaf_details(registrar_user_id, student[6])
        if eaf_ok:
            eaf_data = eaf_result
        elif "not found" not in str(eaf_result).casefold():
            return False, eaf_result

    return True, {
        "student": {
            "user_id": student[0], "student_id": student[1],
            "program": student[2], "year_level": student[3],
            "full_name": student[4],
        },
        "curriculum": curriculum,
        "enrolled_date": enrolled_date,
        "eaf": eaf_data,
        "request_details": details,
    }


def review_enrollment_request(
    registrar_user_id, request_id, decision, notes=""
):
    """Review a request only if it belongs to the Registrar's exact assignment."""
    decision = str(decision or "").strip()
    notes = str(notes or "").strip()
    allowed = {
        "Pending Grades": ("Pending Verification", "For Correction"),
        "For Correction": ("Pending Verification", "For Correction"),
        "Rejected": ("Pending Verification", "For Correction"),
    }
    if decision not in allowed:
        return False, "Invalid review decision."
    if decision in ("For Correction", "Rejected") and not notes:
        return False, "Please provide a note for this decision."

    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (registrar_user_id,))
        role = cursor.fetchone()
        if not role or role[0] not in ("Admin", "Registrar") or role[1] != "Active":
            return False, "Only Admin or Registrar can review requests."
        cursor.execute("""
            SELECT student_record_id, status
            FROM enrollment_requests WHERE request_id = ?
        """, (request_id,))
        current = cursor.fetchone()
        if not current or current[1] not in allowed[decision]:
            return False, "This request is not awaiting Registrar review."
        permitted, reason = registrar_can_access_student(
            cursor, registrar_user_id, current[0], request_id=request_id
        )
        if not permitted:
            return False, reason
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = ?, verified_by = ?, verified_at = CURRENT_TIMESTAMP,
                verification_notes = ?
            WHERE request_id = ? AND status = ?
        """, (
            decision, registrar_user_id, notes or None, request_id, current[1]
        ))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "This enrollment request changed while it was being reviewed. "
                "Refresh the Registrar queue and review its current status."
            )
        connection.commit()
        return True, f"Request marked as {decision}."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_student_enrollment_request_status(user_id):
    """Return the latest request status for the logged-in student."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        student, current_period, _previous = _get_student_and_period(
            cursor, user_id
        )
        if not student or not current_period:
            connection.commit()
            return None
        cursor.execute("""
            SELECT er.request_id, er.student_type, er.status,
                   er.submitted_at, er.verified_at, er.verification_notes,
                   ap.school_year, ap.semester,
                   (
                       SELECT e.status
                       FROM enrollments e
                       WHERE e.student_record_id = er.student_record_id
                         AND e.academic_period_id = er.academic_period_id
                       ORDER BY e.enrollment_id DESC
                       LIMIT 1
                   ) AS enrollment_status
            FROM enrollment_requests er
            JOIN academic_periods ap
                ON ap.academic_period_id = er.academic_period_id
            WHERE er.student_record_id = ? AND er.academic_period_id = ?
        """, (student[0], current_period[0]))
        result = cursor.fetchone()
        connection.commit()
        return result
    except sqlite3.Error as error:
        connection.rollback()
        print("Error loading enrollment request status:", error)
        return None
    finally:
        connection.close()


# Previous academic grades are stored on the request-subject records so both
# Registrar and Program Chair can review history, including transferee subjects.
APPROVED_PREVIOUS_GRADES = (
    "1.00", "1.25", "1.50", "1.75", "2.00", "2.25",
    "2.50", "2.75", "3.00", "4.00", "5.00", "INC", "DROP"
)


def get_registrar_previous_grade_queue(registrar_user_id):
    """List only previous-grade requests routed to this Registrar's assignment."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (registrar_user_id,))
        role = cursor.fetchone()
        if not role or role[0] not in ("Admin", "Registrar") or role[1] != "Active":
            return False, "Access denied."
        _mark_abandoned_enrollment_requests(cursor)
        cursor.execute("""
            SELECT er.request_id, st.student_record_id, st.student_id,
                   u.full_name, st.program, st.year_level, er.student_type,
                   ap.school_year, ap.semester, er.status,
                   COUNT(ers.request_subject_id) AS subject_count,
                   SUM(CASE WHEN ers.previous_grade IS NOT NULL THEN 1 ELSE 0 END)
                       AS graded_count
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = er.academic_period_id
            LEFT JOIN enrollment_request_subjects ers
                ON ers.request_id = er.request_id
            WHERE er.status = 'Pending Grades'
               OR (
                    er.status = 'Previous Grades Encoded'
                    AND EXISTS (
                        SELECT 1
                        FROM enrollment_request_subjects pending_drop
                        WHERE pending_drop.request_id = er.request_id
                          AND UPPER(TRIM(COALESCE(pending_drop.previous_grade, ''))) = 'DROP'
                    )
               )
            GROUP BY er.request_id
            ORDER BY er.submitted_at, er.request_id
        """)
        rows = cursor.fetchall()
        visible = []
        for row in rows:
            allowed, _reason = registrar_can_access_student(
                cursor, registrar_user_id, row[1], request_id=row[0]
            )
            if allowed:
                visible.append(row)
        connection.commit()
        return True, visible
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_enrollment_request_grade_subjects(user_id, request_id):
    """Return previous subjects for authorized Registrar/Program Chair review."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (user_id,))
        role = cursor.fetchone()
        if not role or role[1] != "Active":
            return False, "Access denied. User account is inactive or unavailable."

        cursor.execute("""
            SELECT st.program, st.student_record_id
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            WHERE er.request_id = ?
        """, (request_id,))
        request = cursor.fetchone()
        if not request:
            return False, "Enrollment request not found."

        if role[0] == "Admin":
            pass
        elif role[0] == "Registrar":
            permitted, reason = registrar_can_access_student(
                cursor, user_id, request[1], request_id=request_id
            )
            if not permitted:
                return False, reason
        elif role[0] == "Program Chair":
            cursor.execute("""
                SELECT p.program_code
                FROM program_chairs pc
                JOIN programs p ON p.program_id = pc.program_id
                WHERE pc.user_id = ?
            """, (user_id,))
            assigned = cursor.fetchone()
            if (
                not assigned
                or normalize_program_code(assigned[0])
                != normalize_program_code(request[0])
            ):
                return False, "Access denied. This student is outside your assigned program."
        else:
            return False, "Access denied."

        cursor.execute("""
            SELECT request_subject_id, subject_code, subject_title,
                   student_reported_instructor, previous_grade,
                   grade_encoded_at, previous_school_year, previous_semester
            FROM enrollment_request_subjects
            WHERE request_id = ?
            ORDER BY request_subject_id
        """, (request_id,))
        rows = cursor.fetchall()
        connection.commit()
        return True, rows
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()

def save_previous_subject_grades(registrar_user_id, request_id, grade_map):
    """Save available previous grades and keep missing subjects pending."""
    values = {
        str(key): str(value or "").strip().upper()
        for key, value in (grade_map or {}).items()
    }
    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT role, COALESCE(account_status, 'Active')
            FROM users WHERE user_id = ?
        """, (registrar_user_id,))
        role = cursor.fetchone()
        if not role or role[0] not in ("Admin", "Registrar") or role[1] != "Active":
            return False, "Only Registrar or Admin can encode previous grades."
        cursor.execute("""
            SELECT student_record_id, status
            FROM enrollment_requests WHERE request_id = ?
        """, (request_id,))
        request = cursor.fetchone()
        if not request or request[1] not in (
            "Pending Grades", "Previous Grades Encoded"
        ):
            return False, (
                "Only requests in Pending Grades or Previous Grades Encoded "
                "can be updated."
            )
        permitted, reason = registrar_can_access_student(
            cursor, registrar_user_id, request[0], request_id=request_id
        )
        if not permitted:
            return False, reason
        cursor.execute("""
            SELECT request_subject_id, previous_grade
            FROM enrollment_request_subjects WHERE request_id = ?
        """, (request_id,))
        subjects = cursor.fetchall()
        if not subjects:
            cursor.execute("""
                UPDATE enrollment_requests
                SET status = 'Previous Grades Encoded'
                WHERE request_id = ? AND status = ?
            """, (request_id, request[1]))
            if cursor.rowcount != 1:
                connection.rollback()
                return False, (
                    "The enrollment request changed while previous grades were "
                    "being saved. Refresh the request and try again."
                )
            connection.commit()
            return True, "No previous subjects were submitted. Request advanced for Program Chair verification."
        subject_ids = {str(row[0]) for row in subjects}
        if set(values) - subject_ids:
            return False, "The submitted grade list contains an unknown subject."
        supplied = {
            subject_id: grade for subject_id, grade in values.items()
            if grade
        }
        if not supplied:
            return False, "Enter at least one grade before saving."
        if any(grade not in APPROVED_PREVIOUS_GRADES for grade in supplied.values()):
            return False, "One or more grades are invalid."

        current_grades = {
            str(row[0]): str(row[1] or "").strip().upper()
            for row in subjects
        }
        if request[1] == "Previous Grades Encoded":
            # After encoding is complete, only DROP entries remain editable.
            invalid_changes = [
                subject_id for subject_id, grade in supplied.items()
                if current_grades.get(subject_id) != grade
                and current_grades.get(subject_id) != "DROP"
            ]
            if invalid_changes:
                return False, (
                    "This request is no longer in Pending Grades. After "
                    "previous grades have been encoded, only subjects currently "
                    "marked DROP can be changed."
                )

        changed_count = 0
        for subject_id, grade in supplied.items():
            if current_grades.get(subject_id) == grade:
                cursor.execute("""
                    UPDATE enrollment_request_subjects
                    SET previous_grade_released = 1
                    WHERE request_subject_id = ? AND request_id = ?
                      AND previous_grade = ?
                """, (int(subject_id), request_id, grade))
                continue
            cursor.execute("""
                UPDATE enrollment_request_subjects
                SET previous_grade = ?, grade_encoded_by = ?,
                    grade_encoded_at = CURRENT_TIMESTAMP,
                    previous_grade_released = 1
                WHERE request_subject_id = ? AND request_id = ?
            """, (grade, registrar_user_id, int(subject_id), request_id))
            changed_count += cursor.rowcount

        cursor.execute("""
            SELECT COUNT(*) FROM enrollment_request_subjects
            WHERE request_id = ? AND (previous_grade IS NULL OR TRIM(previous_grade) = '')
        """, (request_id,))
        pending_count = cursor.fetchone()[0]
        next_status = (
            "Previous Grades Encoded"
            if request[1] == "Previous Grades Encoded" or not pending_count
            else "Pending Grades"
        )
        _touch_enrollment_request_activity(cursor, request_id)
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = ?
            WHERE request_id = ? AND status = ?
        """, (next_status, request_id, request[1]))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "The enrollment request changed while previous grades were "
                "being saved. Refresh the request and try again."
            )
        connection.commit()
        if request[1] == "Previous Grades Encoded":
            return True, (
                f"{changed_count} DROP subject(s) updated. The request remains "
                "in Previous Grades Encoded for its existing Program Chair workflow."
            )
        if pending_count:
            return True, (
                f"{changed_count} grade(s) saved and released. {pending_count} subject(s) "
                "remain in Pending Grades; the request stays in the Registrar queue."
            )
        return True, f"All {len(subjects)} previous-subject grade(s) saved and released. Request advanced for Program Chair verification."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_program_chair_verification_queue(program_chair_user_id):
    """List requests whose previous academic history is ready for chair review."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT p.program_code
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users u ON u.user_id = pc.user_id
            WHERE pc.user_id = ? AND u.role = 'Program Chair'
              AND COALESCE(u.account_status, 'Active') = 'Active'
        """, (program_chair_user_id,))
        assignment = cursor.fetchone()
        if not assignment:
            return False, "Access denied. Program Chair account not found."
        _mark_abandoned_enrollment_requests(cursor)
        cursor.execute("""
            SELECT er.request_id, st.student_record_id, st.student_id,
                   u.full_name, st.program, st.year_level, er.student_type,
                   ap.school_year, ap.semester, er.status,
                   COUNT(ers.request_subject_id) AS subject_count
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            JOIN users u ON u.user_id = st.user_id
            JOIN academic_periods ap
                ON ap.academic_period_id = er.academic_period_id
            LEFT JOIN enrollment_request_subjects ers
                ON ers.request_id = er.request_id
            WHERE UPPER(REPLACE(TRIM(st.program), ' ', '')) = UPPER(REPLACE(TRIM(?), ' ', ''))
              AND er.status = 'Previous Grades Encoded'
            GROUP BY er.request_id
            ORDER BY er.submitted_at, er.request_id
        """, (assignment[0],))
        rows = cursor.fetchall()
        connection.commit()
        return True, rows
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def verify_enrollment_request_by_program_chair(program_chair_user_id, request_id, notes=""):
    """Verify previous-subject details and grades before subject assignment."""
    connection = connect_db()
    set_audit_actor(connection, program_chair_user_id)
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT p.program_code
            FROM program_chairs pc
            JOIN programs p ON p.program_id = pc.program_id
            JOIN users u ON u.user_id = pc.user_id
            WHERE pc.user_id = ? AND u.role = 'Program Chair'
              AND COALESCE(u.account_status, 'Active') = 'Active'
        """, (program_chair_user_id,))
        assignment = cursor.fetchone()
        if not assignment:
            return False, "Access denied."
        cursor.execute("""
            SELECT er.status, st.program
            FROM enrollment_requests er
            JOIN students st ON st.student_record_id = er.student_record_id
            WHERE er.request_id = ?
        """, (request_id,))
        request = cursor.fetchone()
        if not request or request[0] not in ("Previous Grades Encoded", "Program Chair Verified"):
            return False, "This request is not ready for Program Chair verification."
        if normalize_program_code(request[1]) != normalize_program_code(assignment[0]):
            return False, "This student is outside your assigned program."
        if request[0] == "Program Chair Verified":
            return True, (
                "Previous academic history has already been verified. "
                "Subject assignment is available."
            )
        _touch_enrollment_request_activity(cursor, request_id)
        cursor.execute("""
            UPDATE enrollment_requests
            SET status = 'Program Chair Verified',
                program_chair_verified_by = ?,
                program_chair_verified_at = CURRENT_TIMESTAMP,
                program_chair_decision = 'Verified',
                program_chair_reason = ?
            WHERE request_id = ?
              AND status = 'Previous Grades Encoded'
        """, (program_chair_user_id, str(notes or "").strip() or None, request_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, (
                "This enrollment request changed during verification. "
                "Refresh the verification queue and try again."
            )
        connection.commit()
        return True, "Previous academic history verified. Subject assignment is now available."
    except sqlite3.Error as error:
        connection.rollback()
        return False, f"Database error: {error}"
    finally:
        connection.close()


def get_student_enrollment_history_grades(user_id):
    """Return previous-subject grades and release state for Enrollment Status."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        _ensure_request_tables(cursor)
        student, current_period, _previous = _get_student_and_period(cursor, user_id)
        if not student or not current_period:
            connection.commit()
            return []
        cursor.execute("""
            SELECT ers.subject_code, ers.subject_title,
                   ers.student_reported_instructor, ers.previous_grade,
                   ers.grade_encoded_at, er.status,
                   COALESCE(ers.previous_grade_released, 0)
            FROM enrollment_requests er
            JOIN enrollment_request_subjects ers ON ers.request_id = er.request_id
            WHERE er.student_record_id = ? AND er.academic_period_id = ?
            ORDER BY ers.request_subject_id
        """, (student[0], current_period[0]))
        rows = cursor.fetchall()
        connection.commit()
        return rows
    except sqlite3.Error as error:
        connection.rollback()
        return []
    finally:
        connection.close()
