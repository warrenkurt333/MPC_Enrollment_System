"""Student document submission, version history, and Registrar verification."""
import os
import re
import shutil
import uuid

from DB_login import connect_db, set_audit_actor
from BE_RegistrarAssignments import (
    normalize_program_code,
    normalize_year_level,
    get_student_routing_details,
)

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def _is_admin(cursor, user_id):
    row = cursor.execute(
        "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id=?",
        (user_id,)
    ).fetchone()
    return bool(row and row[0] == "Admin" and row[1] == "Active")


def _student_for_user(cursor, user_id):
    return cursor.execute("""
        SELECT st.student_record_id, st.program, st.year_level,
               COALESCE(st.academic_status, 'Continuing'),
               COALESCE(u.account_status, 'Active')
        FROM students st JOIN users u ON u.user_id=st.user_id
        WHERE st.user_id=? AND u.role='Student'
    """, (user_id,)).fetchone()


def _registrar_can_access(cursor, registrar_user_id, student_record_id,
                          academic_period_id=None):
    actor = cursor.execute(
        "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id=?",
        (registrar_user_id,)
    ).fetchone()
    if not actor or actor[1] != "Active":
        return False
    if actor[0] == "Admin":
        return True
    if actor[0] != "Registrar":
        return False
    assignment = cursor.execute("""
        SELECT p.program_code, ra.slot
        FROM registrar_assignments ra
        JOIN programs p ON p.program_id=ra.program_id
        WHERE ra.user_id=?
    """, (registrar_user_id,)).fetchone()
    student = cursor.execute("""
        SELECT program, year_level FROM students
        WHERE student_record_id=?
    """, (student_record_id,)).fetchone()
    if not assignment or not student:
        return False

    student_program = student[0]
    raw_level = str(student[1] or "").strip().casefold()
    student_slot = (
        "Transferee" if raw_level == "transferee"
        else "Irregular" if raw_level == "irregular"
        else normalize_year_level(student[1])
    )

    # Prefer the submitted enrollment classification when available. This
    # matters for transferees/irregulars whose profile year differs from routing.
    has_requests = cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='enrollment_requests'"
    ).fetchone()
    if has_requests and academic_period_id is not None:
        routing = get_student_routing_details(
            cursor, student_record_id, academic_period_id=academic_period_id
        )
        if routing and routing.get("slot"):
            student_program = routing["program"]
            student_slot = routing["slot"]

    return (
        normalize_program_code(assignment[0]) == normalize_program_code(student_program)
        and student_slot == assignment[1]
    )


def create_document_requirement(admin_user_id, document_code, document_name,
                                 program_code=None, year_level=None,
                                 academic_period_id=None, description=None,
                                 is_required=True):
    code = re.sub(r"[^A-Z0-9_-]", "", str(document_code or "").strip().upper())
    name = str(document_name or "").strip()
    if not code or not name:
        return False, "Document code and name are required."
    if year_level and year_level not in (
        "1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular", "Transferee"
    ):
        return False, "Invalid year level."
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        program_id = None
        if program_code:
            row = cursor.execute(
                "SELECT program_id FROM programs WHERE UPPER(REPLACE(REPLACE(TRIM(program_code), ' ', ''), char(9), '')) = ?",
                (normalize_program_code(program_code),)
            ).fetchone()
            if not row:
                return False, "Selected program does not exist."
            program_id = row[0]
        if academic_period_id is not None and not cursor.execute(
            "SELECT 1 FROM academic_periods WHERE academic_period_id=?",
            (academic_period_id,)
        ).fetchone():
            return False, "Academic period does not exist."
        cursor.execute("""
            INSERT INTO document_requirements
                (document_code, document_name, description, program_id,
                 year_level, academic_period_id, is_required, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (code, name, description, program_id, year_level,
              academic_period_id, int(bool(is_required)), admin_user_id))
        requirement_id = cursor.lastrowid
        connection.commit()
        return True, requirement_id
    except Exception as error:
        connection.rollback()
        return False, f"Unable to create document requirement: {error}"
    finally:
        connection.close()


def get_student_document_requirements(user_id, academic_period_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        student = _student_for_user(cursor, user_id)
        if not student or student[4] != "Active":
            return False, "Active student account not found."
        program = cursor.execute(
            "SELECT program_id FROM programs WHERE UPPER(REPLACE(REPLACE(TRIM(program_code), ' ', ''), char(9), '')) = ?",
            (normalize_program_code(student[1]),)
        ).fetchone()
        if not program:
            return False, "Student program is not configured."
        rows = cursor.execute("""
            SELECT r.requirement_id, r.document_code, r.document_name,
                   r.description, r.is_required,
                   d.document_id, d.version_number, d.status, d.uploaded_at
            FROM document_requirements r
            LEFT JOIN student_documents d ON d.document_id = (
                SELECT d2.document_id FROM student_documents d2
                WHERE d2.requirement_id=r.requirement_id
                  AND d2.student_record_id=?
                  AND d2.academic_period_id=?
                ORDER BY d2.version_number DESC LIMIT 1
            )
            WHERE r.is_active=1
              AND (r.program_id IS NULL OR r.program_id=?)
              AND (r.year_level IS NULL OR r.year_level=?)
              AND (r.academic_period_id IS NULL OR r.academic_period_id=?)
            ORDER BY r.document_name
        """, (student[0], academic_period_id, program[0], student[2], academic_period_id)).fetchall()
        connection.commit()
        return True, rows
    except Exception as error:
        connection.rollback()
        return False, f"Unable to load document requirements: {error}"
    finally:
        connection.close()


def submit_student_document(user_id, requirement_id, academic_period_id, source_path):
    connection = connect_db()
    set_audit_actor(connection, user_id)
    cursor = connection.cursor()
    stored_path = None
    try:
        student = _student_for_user(cursor, user_id)
        if not student or student[4] != "Active" or student[3] != "Continuing":
            return False, "Only active, continuing students may submit documents."
        requirement = cursor.execute("""
            SELECT document_code, program_id, year_level, academic_period_id, is_active
            FROM document_requirements WHERE requirement_id=?
        """, (requirement_id,)).fetchone()
        if not requirement or not requirement[4]:
            return False, "Document requirement is unavailable."
        program = cursor.execute(
            "SELECT program_id FROM programs WHERE UPPER(REPLACE(REPLACE(TRIM(program_code), ' ', ''), char(9), '')) = ?",
            (normalize_program_code(student[1]),)
        ).fetchone()
        if (requirement[1] is not None and (not program or program[0] != requirement[1])) or (
            requirement[2] and requirement[2] != student[2]
        ) or (requirement[3] is not None and requirement[3] != academic_period_id):
            return False, "This document requirement does not apply to your student record."
        if not cursor.execute(
            "SELECT 1 FROM academic_periods WHERE academic_period_id=?",
            (academic_period_id,)
        ).fetchone():
            return False, "Academic period does not exist."
        source_path = os.path.abspath(os.fspath(source_path))
        extension = os.path.splitext(source_path)[1].lower()
        if extension not in ALLOWED_EXTENSIONS or not os.path.isfile(source_path):
            return False, "Choose an existing PDF, PNG, or JPG document."
        file_size = os.path.getsize(source_path)
        if file_size <= 0 or file_size > MAX_DOCUMENT_BYTES:
            return False, "Document must be between 1 byte and 10 MB."
        with open(source_path, "rb") as document_file:
            signature = document_file.read(8)
        valid_signature = (
            (extension == ".pdf" and signature.startswith(b"%PDF-"))
            or (extension == ".png" and signature.startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10])))
            or (extension in (".jpg", ".jpeg") and signature.startswith(bytes([255, 216, 255])))
        )
        if not valid_signature:
            return False, "The selected file content does not match its PDF, PNG, or JPG extension."
        latest = cursor.execute("""
            SELECT version_number, status FROM student_documents
            WHERE requirement_id=? AND student_record_id=? AND academic_period_id=?
            ORDER BY version_number DESC LIMIT 1
        """, (requirement_id, student[0], academic_period_id)).fetchone()
        if latest and latest[1] not in ("For Correction", "Rejected"):
            return False, "A new version is allowed only after the Registrar requests correction or rejects the prior submission."
        version = (latest[0] + 1) if latest else 1
        default_storage_root = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), ".mpc_enrollment_system"
        )
        storage_dir = os.environ.get(
            "MPES_DOCUMENT_STORAGE_DIR",
            os.path.join(default_storage_root, "student_documents")
        )
        os.makedirs(storage_dir, exist_ok=True)
        stored_filename = f"{student[0]}_{requirement_id}_{uuid.uuid4().hex}{extension}"
        stored_path = os.path.join(storage_dir, stored_filename)
        shutil.copyfile(source_path, stored_path)
        cursor.execute("""
            INSERT INTO student_documents
                (requirement_id, student_record_id, academic_period_id,
                 version_number, original_filename, stored_filename,
                 file_extension, file_size, status, uploaded_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
        """, (requirement_id, student[0], academic_period_id, version,
              os.path.basename(source_path), stored_filename, extension,
              file_size, user_id))
        document_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO student_document_history
                (document_id, status, remarks, action_by)
            VALUES (?, 'Pending', 'Document submitted by student.', ?)
        """, (document_id, user_id))
        connection.commit()
        return True, document_id
    except Exception as error:
        connection.rollback()
        if stored_path and os.path.exists(stored_path):
            os.remove(stored_path)
        return False, f"Unable to submit document: {error}"
    finally:
        connection.close()


def get_documents_for_registrar(registrar_user_id, academic_period_id=None):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        role = cursor.execute(
            "SELECT role, COALESCE(account_status, 'Active') FROM users WHERE user_id=?",
            (registrar_user_id,)
        ).fetchone()
        if not role or role[0] not in ("Admin", "Registrar") or role[1] != "Active":
            return False, "Registrar authorization required."
        query = """
            SELECT d.document_id, d.student_record_id, u.full_name,
                   st.student_id, st.program, st.year_level,
                   r.document_name, d.original_filename, d.version_number,
                   d.status, d.uploaded_at, d.academic_period_id
            FROM student_documents d
            JOIN students st ON st.student_record_id=d.student_record_id
            JOIN users u ON u.user_id=st.user_id
            JOIN document_requirements r ON r.requirement_id=d.requirement_id
            WHERE d.version_number = (
                SELECT MAX(latest.version_number)
                FROM student_documents latest
                WHERE latest.requirement_id=d.requirement_id
                  AND latest.student_record_id=d.student_record_id
                  AND latest.academic_period_id=d.academic_period_id
            )
        """
        params = []
        if academic_period_id is not None:
            query += " AND d.academic_period_id=?"
            params.append(academic_period_id)
        query += " ORDER BY d.uploaded_at DESC, d.document_id DESC"
        rows = []
        for row in cursor.execute(query, params).fetchall():
            if _registrar_can_access(cursor, registrar_user_id, row[1], row[11]):
                rows.append(row)
        connection.commit()
        return True, rows
    except Exception as error:
        connection.rollback()
        return False, f"Unable to load submitted documents: {error}"
    finally:
        connection.close()


def review_student_document(registrar_user_id, document_id, decision, remarks=""):
    decision = str(decision or "").strip()
    remarks = str(remarks or "").strip()
    if decision not in ("Verified", "For Correction", "Rejected"):
        return False, "Select Verified, For Correction, or Rejected."
    if decision in ("For Correction", "Rejected") and not remarks:
        return False, "Remarks are required when returning or rejecting a document."
    connection = connect_db()
    set_audit_actor(connection, registrar_user_id)
    cursor = connection.cursor()
    try:
        document = cursor.execute("""
            SELECT d.student_record_id, d.status, d.version_number,
                   (SELECT MAX(newer.version_number)
                    FROM student_documents newer
                    WHERE newer.requirement_id=d.requirement_id
                      AND newer.student_record_id=d.student_record_id
                      AND newer.academic_period_id=d.academic_period_id),
                   d.academic_period_id
            FROM student_documents d
            WHERE d.document_id=?
        """, (document_id,)).fetchone()
        if not document:
            return False, "Document submission not found."
        if document[2] != document[3]:
            return False, "This submission is an older version and cannot be reviewed."
        if not _registrar_can_access(
            cursor, registrar_user_id, document[0], document[4]
        ):
            return False, "Access denied. This student is outside your assigned program/year."
        if document[1] not in ("Pending", "For Correction"):
            return False, "Only pending documents can be reviewed."
        actor = cursor.execute(
            "SELECT role FROM users WHERE user_id=?", (registrar_user_id,)
        ).fetchone()
        if actor[0] == "Registrar":
            cursor.execute("""
                UPDATE student_documents SET status=?
                WHERE document_id=?
            """, (decision, document_id))
        else:
            cursor.execute("""
                UPDATE student_documents SET status=?
                WHERE document_id=?
            """, (decision, document_id))
        cursor.execute("""
            INSERT INTO student_document_history
                (document_id, status, remarks, action_by)
            VALUES (?, ?, ?, ?)
        """, (document_id, decision, remarks or None, registrar_user_id))
        connection.commit()
        return True, "Document review saved."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to review document: {error}"
    finally:
        connection.close()


def get_student_document_history(user_id, document_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        student = _student_for_user(cursor, user_id)
        if not student:
            return False, "Student account not found."
        owner = cursor.execute("""
            SELECT student_record_id FROM student_documents WHERE document_id=?
        """, (document_id,)).fetchone()
        if not owner or owner[0] != student[0]:
            return False, "Document not found."
        rows = cursor.execute("""
            SELECT h.status, h.remarks, h.action_at, u.full_name
            FROM student_document_history h
            JOIN users u ON u.user_id=h.action_by
            WHERE h.document_id=? ORDER BY h.history_id
        """, (document_id,)).fetchall()
        connection.commit()
        return True, rows
    except Exception as error:
        connection.rollback()
        return False, f"Unable to load document history: {error}"
    finally:
        connection.close()


def get_document_storage_path(actor_user_id, document_id):
    """Return a stored file path only to its owner or an authorized Registrar/Admin."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        row = cursor.execute("""
            SELECT d.student_record_id, d.stored_filename, d.academic_period_id
            FROM student_documents d WHERE d.document_id=?
        """, (document_id,)).fetchone()
        if not row:
            return False, "Document not found."
        actor = cursor.execute(
            "SELECT role FROM users WHERE user_id=?", (actor_user_id,)
        ).fetchone()
        if not actor:
            return False, "Account not found."
        if actor[0] == "Student":
            student_account = _student_for_user(cursor, actor_user_id)
            if not student_account or student_account[4] != "Active":
                return False, "Account is inactive or suspended."
            owner = cursor.execute(
                "SELECT student_record_id FROM students WHERE user_id=?",
                (actor_user_id,)
            ).fetchone()
            if not owner or owner[0] != row[0]:
                return False, "Document not found."
        elif actor[0] in ("Registrar", "Admin"):
            if not _registrar_can_access(cursor, actor_user_id, row[0], row[2]):
                return False, "Access denied."
        else:
            return False, "Access denied."
        default_root = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), ".mpc_enrollment_system"
        )
        storage_root = os.path.abspath(os.environ.get(
            "MPES_DOCUMENT_STORAGE_DIR",
            os.path.join(default_root, "student_documents")
        ))
        path = os.path.abspath(os.path.join(storage_root, row[1]))
        if os.path.commonpath((storage_root, path)) != storage_root or not os.path.isfile(path):
            return False, "Stored document file is missing."
        return True, path
    except Exception as error:
        return False, f"Unable to access document: {error}"
    finally:
        connection.close()



def get_document_requirements_admin(admin_user_id):
    """List configured requirements for the Admin configuration screen."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        rows = cursor.execute("""
            SELECT r.requirement_id, r.document_code, r.document_name,
                   COALESCE(p.program_code, 'All Programs'),
                   COALESCE(r.year_level, 'All Years'),
                   r.academic_period_id, r.is_required, r.is_active
            FROM document_requirements r
            LEFT JOIN programs p ON p.program_id=r.program_id
            ORDER BY r.is_active DESC, r.document_name
        """).fetchall()
        return True, rows
    except Exception as error:
        return False, f"Unable to load document requirements: {error}"
    finally:
        connection.close()


def set_document_requirement_active(admin_user_id, requirement_id, is_active):
    """Admin-only soft disable/enable; historical submissions are retained."""
    connection = connect_db()
    set_audit_actor(connection, admin_user_id)
    cursor = connection.cursor()
    try:
        if not _is_admin(cursor, admin_user_id):
            return False, "Admin authorization required."
        cursor.execute("""
            UPDATE document_requirements SET is_active=?
            WHERE requirement_id=?
        """, (int(bool(is_active)), requirement_id))
        if cursor.rowcount != 1:
            connection.rollback()
            return False, "Document requirement not found."
        connection.commit()
        return True, "Document requirement updated."
    except Exception as error:
        connection.rollback()
        return False, f"Unable to update requirement: {error}"
    finally:
        connection.close()
