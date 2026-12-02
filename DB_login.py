
import sqlite3
import os
import threading
from db_migrations import apply_migrations

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_PATH = os.environ.get(
    "MPES_DATABASE_PATH",
    os.path.join(BASE_DIR, "database", "Enrollment.db")
)
DATABASE_PATH = os.path.abspath(DATABASE_PATH)

_AUDIT_SCHEMA_LOCK = threading.RLock()
_AUDIT_SCHEMA_VERSIONS = {}

def _install_audit_schema(connection):
    """Install a centralized row-level audit trail for every application table."""
    cursor = connection.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_user_id INTEGER,
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT,
            old_values TEXT,
            new_values TEXT,
            occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_audit_log_entity
        ON audit_log(entity_type, entity_id, audit_id)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_audit_log_actor
        ON audit_log(actor_user_id, audit_id)
    """)

    # Audit and historical ledgers are append-only.
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_audit_log_update
        BEFORE UPDATE ON audit_log
        BEGIN
            SELECT RAISE(ABORT, 'Audit records are immutable');
        END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_audit_log_delete
        BEFORE DELETE ON audit_log
        BEGIN
            SELECT RAISE(ABORT, 'Audit records are immutable');
        END
    """)

    tables = cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
          AND name <> 'audit_log'
    """).fetchall()
    for (table_name,) in tables:
        columns = cursor.execute(
            'PRAGMA table_info("' + table_name.replace('"', '""') + '")'
        ).fetchall()
        if not columns:
            continue
        primary_keys = sorted(
            (column for column in columns if column[5]),
            key=lambda column: column[5]
        )
        if not primary_keys:
            continue

        if table_name == "enrollment_assessments":
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS protect_released_assessment_delete
                BEFORE DELETE ON enrollment_assessments
                WHEN OLD.status = 'Released'
                BEGIN
                    SELECT RAISE(ABORT, 'Released assessment history cannot be deleted');
                END
            """)

        if table_name == "grade_correction_history":
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS protect_grade_correction_history_update
                BEFORE UPDATE ON grade_correction_history
                BEGIN
                    SELECT RAISE(ABORT, 'Grade correction history is immutable');
                END
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS protect_grade_correction_history_delete
                BEFORE DELETE ON grade_correction_history
                BEGIN
                    SELECT RAISE(ABORT, 'Grade correction history is immutable');
                END
            """)

        if table_name in ("enrollment_request_revision_history",
                          "enrollment_request_revision_subjects"):
            safe_name = "".join(ch if ch.isalnum() else "_" for ch in table_name)
            cursor.execute(f'''
                CREATE TRIGGER IF NOT EXISTS "protect_{safe_name}_update"
                BEFORE UPDATE ON "{table_name}"
                BEGIN
                    SELECT RAISE(ABORT, 'Enrollment revision history is immutable');
                END
            ''')
            cursor.execute(f'''
                CREATE TRIGGER IF NOT EXISTS "protect_{safe_name}_delete"
                BEFORE DELETE ON "{table_name}"
                BEGIN
                    SELECT RAISE(ABORT, 'Enrollment revision history is immutable');
                END
            ''')

        if table_name == "enrollment_requests":
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS protect_released_request_delete
                BEFORE DELETE ON enrollment_requests
                WHEN OLD.status = 'Grades Released'
                BEGIN
                    SELECT RAISE(ABORT, 'Released enrollment history cannot be deleted');
                END
            """)

        if table_name == "student_subjects":
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS protect_finalized_student_subject_delete
                BEFORE DELETE ON student_subjects
                WHEN EXISTS (
                    SELECT 1 FROM enrollments e
                    WHERE e.student_record_id = OLD.student_record_id
                      AND e.academic_period_id = OLD.academic_period_id
                      AND e.status = 'Enrolled'
                )
                BEGIN
                    SELECT RAISE(ABORT, 'Finalized student subject history cannot be deleted');
                END
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS protect_finalized_student_subject_update
                BEFORE UPDATE ON student_subjects
                WHEN EXISTS (
                    SELECT 1 FROM enrollments e
                    WHERE e.student_record_id = OLD.student_record_id
                      AND e.academic_period_id = OLD.academic_period_id
                      AND e.status = 'Enrolled'
                )
                 AND (
                    NEW.student_record_id IS NOT OLD.student_record_id
                    OR NEW.curriculum_subject_id IS NOT OLD.curriculum_subject_id
                    OR NEW.academic_period_id IS NOT OLD.academic_period_id
                 )
                BEGIN
                    SELECT RAISE(ABORT, 'Finalized student subject history cannot be reassigned');
                END
            """)

        quoted_table = '"' + table_name.replace('"', '""') + '"'
        safe_table_name = "".join(ch if ch.isalnum() else "_" for ch in table_name)
        trigger_base = "audit_" + safe_table_name
        pk_old = "json_object(" + ", ".join(
            "'" + column[1].replace("'", "''") + "', OLD."
            + '"' + column[1].replace('"', '""') + '"'
            for column in primary_keys
        ) + ")"
        pk_new = "json_object(" + ", ".join(
            "'" + column[1].replace("'", "''") + "', NEW."
            + '"' + column[1].replace('"', '""') + '"'
            for column in primary_keys
        ) + ")"
        old_json = "json_object(" + ", ".join(
            "'" + column[1].replace("'", "''") + "', OLD."
            + '"' + column[1].replace('"', '""') + '"'
            for column in columns
        ) + ")"
        new_json = "json_object(" + ", ".join(
            "'" + column[1].replace("'", "''") + "', NEW."
            + '"' + column[1].replace('"', '""') + '"'
            for column in columns
        ) + ")"

        for operation, old_id, new_id, old_data, new_data in (
            ("INSERT", "NULL", pk_new, "NULL", new_json),
            ("UPDATE", pk_old, pk_new, old_json, new_json),
            ("DELETE", pk_old, "NULL", old_json, "NULL"),
        ):
            trigger_name = trigger_base + "_" + operation.lower()
            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS "{trigger_name}"
                AFTER {operation} ON {quoted_table}
                BEGIN
                    INSERT INTO audit_log (
                        actor_user_id, action, entity_type, entity_id,
                        old_values, new_values
                    ) VALUES (
                        audit_actor_id(), '{operation}',
                        '{table_name.replace("'", "''")}',
                        {new_id if operation == "INSERT" else old_id},
                        {old_data}, {new_data}
                    );
                END
            """)

    _install_relational_integrity_controls(connection)

def _table_exists(cursor, table_name):
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    return cursor.fetchone() is not None


def _install_relational_integrity_controls(connection):
    """Enforce relational rules; students is the authoritative student master."""
    cursor = connection.cursor()
    if _table_exists(cursor, "students") and _table_exists(cursor, "programs"):
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_student_program_insert
            BEFORE INSERT ON students
            WHEN NOT EXISTS (SELECT 1 FROM programs p
                WHERE UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                      UPPER(REPLACE(TRIM(NEW.program),' ','')))
            BEGIN SELECT RAISE(ABORT, 'Student program must match an existing program'); END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_student_program_update
            BEFORE UPDATE OF program ON students
            WHEN NOT EXISTS (SELECT 1 FROM programs p
                WHERE UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                      UPPER(REPLACE(TRIM(NEW.program),' ','')))
            BEGIN SELECT RAISE(ABORT, 'Student program must match an existing program'); END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_student_account_role
            BEFORE INSERT ON students
            WHEN NOT EXISTS (SELECT 1 FROM users u
                WHERE u.user_id=NEW.user_id AND u.role='Student')
            BEGIN SELECT RAISE(ABORT, 'A student master record requires a Student account'); END
        """)

    if _table_exists(cursor, "student_subjects"):
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_duplicate_student_subject_insert
            BEFORE INSERT ON student_subjects
            WHEN EXISTS (SELECT 1 FROM student_subjects x
                WHERE x.student_record_id=NEW.student_record_id
                  AND x.curriculum_subject_id=NEW.curriculum_subject_id
                  AND x.academic_period_id=NEW.academic_period_id)
            BEGIN SELECT RAISE(ABORT, 'This subject is already assigned to the student for this academic period'); END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_duplicate_student_subject_update
            BEFORE UPDATE OF student_record_id,curriculum_subject_id,academic_period_id
            ON student_subjects
            WHEN EXISTS (SELECT 1 FROM student_subjects x
                WHERE x.student_record_id=NEW.student_record_id
                  AND x.curriculum_subject_id=NEW.curriculum_subject_id
                  AND x.academic_period_id=NEW.academic_period_id
                  AND x.student_subject_id<>OLD.student_subject_id)
            BEGIN SELECT RAISE(ABORT, 'This subject is already assigned to the student for this academic period'); END
        """)
        cursor.execute("""
            SELECT 1 FROM student_subjects
            GROUP BY student_record_id,curriculum_subject_id,academic_period_id
            HAVING COUNT(*)>1 LIMIT 1
        """)
        if cursor.fetchone() is None:
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_student_subject_period
                ON student_subjects(student_record_id,curriculum_subject_id,academic_period_id)
            """)

        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_student_subject_program_insert
            BEFORE INSERT ON student_subjects
            WHEN NOT EXISTS (
                SELECT 1 FROM students st
                JOIN programs p ON UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                                     UPPER(REPLACE(TRIM(st.program),' ',''))
                JOIN curriculum_subjects cs ON cs.program_id=p.program_id
                WHERE st.student_record_id=NEW.student_record_id
                  AND cs.curriculum_subject_id=NEW.curriculum_subject_id
            )
            BEGIN SELECT RAISE(ABORT, 'Assigned subject must belong to the student program'); END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_student_subject_program_update
            BEFORE UPDATE OF student_record_id,curriculum_subject_id
            ON student_subjects
            WHEN NOT EXISTS (
                SELECT 1 FROM students st
                JOIN programs p ON UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                                     UPPER(REPLACE(TRIM(st.program),' ',''))
                JOIN curriculum_subjects cs ON cs.program_id=p.program_id
                WHERE st.student_record_id=NEW.student_record_id
                  AND cs.curriculum_subject_id=NEW.curriculum_subject_id
            )
            BEGIN SELECT RAISE(ABORT, 'Assigned subject must belong to the student program'); END
        """)


    if all(_table_exists(cursor, t) for t in
           ("student_section_assignments","program_sections","students","programs")):
        for suffix, operation, fields in (
            ("insert","INSERT",""),
            ("update","UPDATE OF section_id,student_record_id,academic_period_id",""),
        ):
            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS validate_student_section_{suffix}
                BEFORE {operation} ON student_section_assignments
                WHEN NOT EXISTS (
                    SELECT 1 FROM students st
                    JOIN programs p ON UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                                         UPPER(REPLACE(TRIM(st.program),' ',''))
                    JOIN program_sections sec ON sec.program_id=p.program_id
                    WHERE st.student_record_id=NEW.student_record_id
                      AND sec.section_id=NEW.section_id
                      AND sec.academic_period_id=NEW.academic_period_id
                )
                BEGIN SELECT RAISE(ABORT, 'Student, program, section, and academic period must match'); END
            """)

    if _table_exists(cursor, "enrollment_subject_approvals"):
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_subject_approval_references_insert
            BEFORE INSERT ON enrollment_subject_approvals
            WHEN NOT EXISTS (SELECT 1 FROM enrollments e WHERE e.enrollment_id=NEW.enrollment_id)
              OR NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id=NEW.sent_by)
              OR (NEW.section_id IS NOT NULL AND NOT EXISTS
                  (SELECT 1 FROM program_sections ps WHERE ps.section_id=NEW.section_id))
            BEGIN SELECT RAISE(ABORT, 'Subject approval contains an unknown enrollment, sender, or section'); END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_subject_approval_references_update
            BEFORE UPDATE OF enrollment_id,sent_by,section_id ON enrollment_subject_approvals
            WHEN NOT EXISTS (SELECT 1 FROM enrollments e WHERE e.enrollment_id=NEW.enrollment_id)
              OR NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id=NEW.sent_by)
              OR (NEW.section_id IS NOT NULL AND NOT EXISTS
                  (SELECT 1 FROM program_sections ps WHERE ps.section_id=NEW.section_id))
            BEGIN SELECT RAISE(ABORT, 'Subject approval contains an unknown enrollment, sender, or section'); END
        """)

    if _table_exists(cursor, "enrollment_subject_approval_items"):
        # Recreate these triggers so older databases receive the more precise
        # missing-reference checks as well as the cross-record consistency checks.
        cursor.execute("DROP TRIGGER IF EXISTS validate_subject_approval_item_refs_insert")
        cursor.execute("DROP TRIGGER IF EXISTS validate_subject_approval_item_refs_update")
        cursor.execute("""
            CREATE TRIGGER validate_subject_approval_item_refs_insert
            BEFORE INSERT ON enrollment_subject_approval_items
            WHEN NOT EXISTS (
                SELECT 1 FROM enrollment_subject_approvals
                WHERE approval_id = NEW.approval_id
            )
              OR NOT EXISTS (
                SELECT 1 FROM student_subjects
                WHERE student_subject_id = NEW.student_subject_id
            )
              OR NOT EXISTS (
                SELECT 1 FROM curriculum_subjects
                WHERE curriculum_subject_id = NEW.curriculum_subject_id
            )
            BEGIN
                SELECT RAISE(ABORT, 'Subject approval item references an unknown approval or subject');
            END
        """)
        cursor.execute("""
            CREATE TRIGGER validate_subject_approval_item_refs_update
            BEFORE UPDATE OF approval_id,student_subject_id,curriculum_subject_id
            ON enrollment_subject_approval_items
            WHEN NOT EXISTS (
                SELECT 1 FROM enrollment_subject_approvals
                WHERE approval_id = NEW.approval_id
            )
              OR NOT EXISTS (
                SELECT 1 FROM student_subjects
                WHERE student_subject_id = NEW.student_subject_id
            )
              OR NOT EXISTS (
                SELECT 1 FROM curriculum_subjects
                WHERE curriculum_subject_id = NEW.curriculum_subject_id
            )
            BEGIN
                SELECT RAISE(ABORT, 'Subject approval item references an unknown approval or subject');
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_subject_approval_item_scope_insert
            BEFORE INSERT ON enrollment_subject_approval_items
            WHEN EXISTS (
                SELECT 1
                FROM enrollment_subject_approvals a
                JOIN enrollments e ON e.enrollment_id = a.enrollment_id
                JOIN student_subjects ss ON ss.student_subject_id = NEW.student_subject_id
                WHERE a.approval_id = NEW.approval_id
                  AND (
                      ss.curriculum_subject_id <> NEW.curriculum_subject_id
                      OR e.student_record_id <> ss.student_record_id
                      OR e.academic_period_id <> ss.academic_period_id
                  )
            )
            BEGIN
                SELECT RAISE(ABORT, 'Subject approval item must match the enrollment student, period, and assigned curriculum subject');
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_subject_approval_item_scope_update
            BEFORE UPDATE OF approval_id,student_subject_id,curriculum_subject_id
            ON enrollment_subject_approval_items
            WHEN EXISTS (
                SELECT 1
                FROM enrollment_subject_approvals a
                JOIN enrollments e ON e.enrollment_id = a.enrollment_id
                JOIN student_subjects ss ON ss.student_subject_id = NEW.student_subject_id
                WHERE a.approval_id = NEW.approval_id
                  AND (
                      ss.curriculum_subject_id <> NEW.curriculum_subject_id
                      OR e.student_record_id <> ss.student_record_id
                      OR e.academic_period_id <> ss.academic_period_id
                  )
            )
            BEGIN
                SELECT RAISE(ABORT, 'Subject approval item must match the enrollment student, period, and assigned curriculum subject');
            END
        """)



def _ensure_audit_schema(connection):
    """Refresh audit triggers only when the database schema has changed."""
    database_key = os.path.abspath(DATABASE_PATH)
    with _AUDIT_SCHEMA_LOCK:
        schema_version = connection.execute(
            "PRAGMA schema_version"
        ).fetchone()[0]
        if _AUDIT_SCHEMA_VERSIONS.get(database_key) == schema_version:
            return
        _install_audit_schema(connection)
        _AUDIT_SCHEMA_VERSIONS[database_key] = connection.execute(
            "PRAGMA schema_version"
        ).fetchone()[0]


class AuditedConnection(sqlite3.Connection):
    """Install audit triggers only when tables change, not on every commit."""
    def commit(self):
        _ensure_audit_schema(self)
        super().commit()


def connect_db(actor_user_id=None):
    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=15.0,
        factory=AuditedConnection
    )
    connection.execute("PRAGMA busy_timeout = 15000")
    connection.execute("PRAGMA foreign_keys = ON")
    actor_context = {"user_id": actor_user_id, "grade_correction": 0}
    connection.create_function(
        "audit_actor_id", 0, lambda: actor_context["user_id"]
    )
    connection.create_function(
        "grade_correction_authorized", 0,
        lambda: actor_context["grade_correction"]
    )
    _ensure_audit_schema(connection)
    return connection


def set_audit_actor(connection, actor_user_id):
    """Set the authenticated actor for subsequent writes on this connection."""
    # Connection-local SQL function is re-registered with the requested actor.
    try:
        connection.create_function("audit_actor_id", 0, lambda: actor_user_id)
    except AttributeError:
        # Lightweight test connection proxies may not expose SQLite UDF APIs.
        return


def authorize_released_grade_correction(connection):
    """Allow one controlled correction workflow to update a released grade."""
    try:
        connection.create_function("grade_correction_authorized", 0, lambda: 1)
    except AttributeError:
        return


def create_tables():
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            student_id TEXT UNIQUE NOT NULL,
            program TEXT NOT NULL,
            year_level TEXT NOT NULL,
            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE
        )
    """)
    
    
    
    # Academic Periods Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS academic_periods (
            academic_period_id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_year TEXT NOT NULL,
            semester TEXT NOT NULL,
            UNIQUE(school_year, semester)
        )
    """)
    
    
    # Insert Initial Academic Period
    cursor.execute("""
        INSERT OR IGNORE INTO academic_periods
        (school_year, semester)
        VALUES (?, ?)
    """, ("2026-2027", "First Semester"))
    
    

    # Enrollments Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS enrollments (
            enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_record_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (student_record_id)
                REFERENCES students(student_record_id)
                ON DELETE CASCADE,

            FOREIGN KEY (academic_period_id)
                REFERENCES academic_periods(academic_period_id),

            UNIQUE(student_record_id, academic_period_id)
        )
    """)
    
    
    # Programs Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS programs (
            program_id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_code TEXT UNIQUE NOT NULL,
            program_name TEXT NOT NULL
        )
    """)

    # Insert Initial Programs
    cursor.execute("""
        INSERT OR IGNORE INTO programs
        (program_code, program_name)
        VALUES
        ('BSCpE', 'Bachelor of Science in Computer Engineering'),
        ('BSECE', 'Bachelor of Science in Electronics Engineering')
    """)
    
    
    # Program Chairs Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS program_chairs (
            program_chair_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            program_id INTEGER UNIQUE NOT NULL,

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE,

            FOREIGN KEY (program_id)
                REFERENCES programs(program_id)
                ON DELETE CASCADE
        )
    """)
    
    # Registrar Assignments Table
    # Each Registrar may own exactly one program and one workflow slot.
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
            FOREIGN KEY (user_id)
                REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (program_id)
                REFERENCES programs(program_id) ON DELETE CASCADE
        )
    """)

    # Subjects Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subjects (
            subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_code TEXT UNIQUE NOT NULL,
            subject_title TEXT NOT NULL,
            units INTEGER NOT NULL
        )
    """)


    # Curriculum Subjects Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS curriculum_subjects (
            curriculum_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
            program_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            year_level TEXT NOT NULL,
            semester TEXT NOT NULL,
            prerequisite TEXT,
            corequisite TEXT,
            display_order INTEGER,

            FOREIGN KEY (program_id)
                REFERENCES programs(program_id),

            FOREIGN KEY (subject_id)
                REFERENCES subjects(subject_id),

            UNIQUE(program_id, subject_id, year_level, semester)
        )
    """)
        
    # Student Subjects Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_subjects (
            student_subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_record_id INTEGER NOT NULL,
            curriculum_subject_id INTEGER NOT NULL,
            academic_period_id INTEGER NOT NULL,
            instructor_name TEXT,
            status TEXT DEFAULT 'Enrolled',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (student_record_id)
                REFERENCES students(student_record_id)
                ON DELETE CASCADE,

            FOREIGN KEY (curriculum_subject_id)
                REFERENCES curriculum_subjects(curriculum_subject_id),

            FOREIGN KEY (academic_period_id)
                REFERENCES academic_periods(academic_period_id)
        )
    """)
        

    # Grades Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS grades (
            grade_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_subject_id INTEGER UNIQUE NOT NULL,
            final_grade TEXT,
            is_released INTEGER DEFAULT 0,
            encoded_by INTEGER,
            encoded_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (student_subject_id)
                REFERENCES student_subjects(student_subject_id)
                ON DELETE CASCADE,

            FOREIGN KEY (encoded_by)
                REFERENCES users(user_id)
        )
    """)
    




    # Protect finalized academic records at the database boundary. The explicit
    # grade-correction workflow records its reason/history before authorizing
    # a released-grade update.
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_released_grade_delete
        BEFORE DELETE ON grades
        WHEN OLD.is_released = 1
        BEGIN
            SELECT RAISE(ABORT, 'Released grades are immutable and cannot be deleted');
        END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_released_grade_update
        BEFORE UPDATE ON grades
        WHEN OLD.is_released = 1
         AND (
            NEW.final_grade IS NOT OLD.final_grade
            OR NEW.student_subject_id IS NOT OLD.student_subject_id
            OR NEW.encoded_by IS NOT OLD.encoded_by
            OR NEW.encoded_at IS NOT OLD.encoded_at
            OR NEW.is_released IS NOT OLD.is_released
         )
         AND grade_correction_authorized() <> 1
        BEGIN
            SELECT RAISE(ABORT, 'Released grade changes require the authorized correction workflow');
        END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_finalized_enrollment_delete
        BEFORE DELETE ON enrollments
        WHEN OLD.status = 'Enrolled'
        BEGIN
            SELECT RAISE(ABORT, 'Finalized enrollment history cannot be deleted');
        END
    """)

    apply_migrations(connection)
    _install_audit_schema(connection)
    connection.commit()
    connection.close()


if __name__ == "__main__":
    create_tables()
    print("Database and tables created successfully!")
