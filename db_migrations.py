"""Versioned, centralized SQLite schema migrations for MPC Enrollment System.

Migrations are additive and preserve legacy columns/records. Run through
DB_login.create_tables() after the base tables have been created.
"""
import re
import sqlite3


def _execute_script(cursor, script):
    """Execute a SQL script statement-by-statement without implicit commits.

    sqlite3.Connection.executescript() commits any pending transaction before
    running its script. Parsing complete SQL statements keeps DDL and trigger
    creation inside the migration savepoint instead.
    """
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            if statement.strip():
                cursor.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError("Incomplete SQL statement in migration script")


def _table_exists(cursor, name):
    return cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _columns(cursor, table):
    return {row[1] for row in cursor.execute(
        'PRAGMA table_info("' + table.replace('"', '""') + '")'
    ).fetchall()}


def _migration_202611_security_setup(connection):
    cursor = connection.cursor()
    if not _table_exists(cursor, "users"):
        return
    columns = _columns(cursor, "users")
    if "must_change_password" not in columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0"
        )
    if "security_question" not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN security_question TEXT")
    if "security_answer_hash" not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN security_answer_hash TEXT")

    legacy_migrations = (
        ("2026_11_student_first_login_security_setup", ("Student",)),
        ("2026_11_staff_first_login_security_setup",
         ("Registrar", "Program Chair", "Admin")),
    )
    for legacy_id, roles in legacy_migrations:
        if cursor.execute(
            "SELECT 1 FROM schema_migrations WHERE migration_id=?", (legacy_id,)
        ).fetchone():
            continue
        placeholders = ",".join("?" for _ in roles)
        cursor.execute(
            f"UPDATE users SET must_change_password=1 WHERE role IN ({placeholders})",
            roles
        )
        cursor.execute(
            "INSERT OR IGNORE INTO schema_migrations(migration_id) VALUES (?)",
            (legacy_id,)
        )


def _migration_202612_relational_architecture(connection):
    cursor = connection.cursor()

    # Normalize the student -> program relationship while retaining the legacy
    # program text field until application queries have been fully migrated.
    if _table_exists(cursor, "students") and _table_exists(cursor, "programs"):
        if "program_id" not in _columns(cursor, "students"):
            cursor.execute("""
                ALTER TABLE students ADD COLUMN program_id INTEGER
                REFERENCES programs(program_id)
            """)
        cursor.execute("""
            UPDATE students
            SET program_id = (
                SELECT p.program_id FROM programs p
                WHERE UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                      UPPER(REPLACE(TRIM(students.program),' ',''))
            )
            WHERE program_id IS NULL
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_students_program_id ON students(program_id)")
        _execute_script(cursor, """
            CREATE TRIGGER IF NOT EXISTS sync_student_program_id_insert
            AFTER INSERT ON students
            BEGIN
                UPDATE students
                SET program_id = (
                    SELECT p.program_id FROM programs p
                    WHERE UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                          UPPER(REPLACE(TRIM(NEW.program),' ',''))
                )
                WHERE student_record_id = NEW.student_record_id;
            END;
            CREATE TRIGGER IF NOT EXISTS sync_student_program_id_update
            AFTER UPDATE OF program ON students
            BEGIN
                UPDATE students
                SET program_id = (
                    SELECT p.program_id FROM programs p
                    WHERE UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                          UPPER(REPLACE(TRIM(NEW.program),' ',''))
                )
                WHERE student_record_id = NEW.student_record_id;
            END;
            CREATE TRIGGER IF NOT EXISTS validate_student_program_id_update
            BEFORE UPDATE OF program_id ON students
            WHEN NEW.program_id IS NOT (
                SELECT p.program_id FROM programs p
                WHERE UPPER(REPLACE(TRIM(p.program_code),' ','')) =
                      UPPER(REPLACE(TRIM(NEW.program),' ',''))
            )
            BEGIN
                SELECT RAISE(ABORT, 'Student program_id must match the canonical program code');
            END;
        """)

    # Replace free-text prerequisite/corequisite relationships with a
    # normalized, typed self-referencing table. Legacy text remains untouched.
    if _table_exists(cursor, "curriculum_subjects"):
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS curriculum_subject_relationships (
                relationship_id INTEGER PRIMARY KEY AUTOINCREMENT,
                curriculum_subject_id INTEGER NOT NULL,
                related_curriculum_subject_id INTEGER NOT NULL,
                relationship_type TEXT NOT NULL
                    CHECK (relationship_type IN ('Prerequisite','Corequisite')),
                FOREIGN KEY (curriculum_subject_id)
                    REFERENCES curriculum_subjects(curriculum_subject_id) ON DELETE CASCADE,
                FOREIGN KEY (related_curriculum_subject_id)
                    REFERENCES curriculum_subjects(curriculum_subject_id) ON DELETE RESTRICT,
                UNIQUE(curriculum_subject_id, related_curriculum_subject_id, relationship_type),
                CHECK (curriculum_subject_id <> related_curriculum_subject_id)
            )
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_curriculum_subject_relationship_insert
            BEFORE INSERT ON curriculum_subject_relationships
            WHEN NOT EXISTS (
                SELECT 1 FROM curriculum_subjects a
                JOIN curriculum_subjects b ON b.curriculum_subject_id=NEW.related_curriculum_subject_id
                WHERE a.curriculum_subject_id=NEW.curriculum_subject_id
                  AND a.program_id=b.program_id
            )
            BEGIN
                SELECT RAISE(ABORT, 'Prerequisite/corequisite subjects must belong to the same program');
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS validate_curriculum_subject_relationship_update
            BEFORE UPDATE OF curriculum_subject_id,related_curriculum_subject_id,relationship_type
            ON curriculum_subject_relationships
            WHEN NOT EXISTS (
                SELECT 1 FROM curriculum_subjects a
                JOIN curriculum_subjects b ON b.curriculum_subject_id=NEW.related_curriculum_subject_id
                WHERE a.curriculum_subject_id=NEW.curriculum_subject_id
                  AND a.program_id=b.program_id
            )
            BEGIN
                SELECT RAISE(ABORT, 'Prerequisite/corequisite subjects must belong to the same program');
            END
        """)

        # Safe automatic backfill only when legacy text exactly matches one
        # subject code in the same program. Ambiguous/free-form values are kept
        # in the original columns for manual review; no guessing is performed.
        for legacy_column, relation_type in (
            ("prerequisite", "Prerequisite"), ("corequisite", "Corequisite")
        ):
            if legacy_column in _columns(cursor, "curriculum_subjects"):
                cursor.execute(f"""
                    INSERT OR IGNORE INTO curriculum_subject_relationships
                        (curriculum_subject_id, related_curriculum_subject_id, relationship_type)
                    SELECT source.curriculum_subject_id, target.curriculum_subject_id, ?
                    FROM curriculum_subjects source
                    JOIN subjects legacy_subject
                      ON UPPER(TRIM(legacy_subject.subject_code)) =
                         UPPER(TRIM(source."{legacy_column}"))
                    JOIN curriculum_subjects target
                      ON target.subject_id=legacy_subject.subject_id
                     AND target.program_id=source.program_id
                    WHERE source."{legacy_column}" IS NOT NULL
                      AND TRIM(source."{legacy_column}") <> ''
                      AND source.curriculum_subject_id <> target.curriculum_subject_id
                """, (relation_type,))

    # A catalog provides a consistent, database-enforced status vocabulary.
    # Existing values are registered first so deployed records remain valid.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS workflow_status_catalog (
            entity_table TEXT NOT NULL,
            status_value TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            PRIMARY KEY(entity_table, status_value)
        )
    """)
    tables = cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name NOT LIKE 'sqlite_%'
    """).fetchall()
    for (table,) in tables:
        if table in ("workflow_status_catalog", "schema_migrations", "audit_log"):
            continue
        if "status" not in _columns(cursor, table):
            continue
        quoted = '"' + table.replace('"', '""') + '"'
        cursor.execute(f"""
            INSERT OR IGNORE INTO workflow_status_catalog(entity_table,status_value)
            SELECT ?, CAST(status AS TEXT) FROM {quoted}
            WHERE status IS NOT NULL
            GROUP BY CAST(status AS TEXT)
        """, (table,))
        # Empty tables have no established vocabulary yet; do not block their
        # first legitimate workflow insert. Register their statuses when data
        # exists and the migration is next versioned.
        if cursor.execute(
            "SELECT 1 FROM workflow_status_catalog WHERE entity_table=? LIMIT 1",
            (table,)
        ).fetchone() is None:
            continue
        safe = re.sub(r"[^A-Za-z0-9_]", "_", table)
        _execute_script(cursor, f"""
            CREATE TRIGGER IF NOT EXISTS status_catalog_{safe}_insert
            BEFORE INSERT ON {quoted}
            WHEN NEW.status IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM workflow_status_catalog
                WHERE entity_table='{table.replace("'", "''")}'
                  AND status_value=CAST(NEW.status AS TEXT) AND is_active=1
            )
            BEGIN
                SELECT RAISE(ABORT, 'Status is not registered for this record type');
            END;
            CREATE TRIGGER IF NOT EXISTS status_catalog_{safe}_update
            BEFORE UPDATE OF status ON {quoted}
            WHEN NEW.status IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM workflow_status_catalog
                WHERE entity_table='{table.replace("'", "''")}'
                  AND status_value=CAST(NEW.status AS TEXT) AND is_active=1
            )
            BEGIN
                SELECT RAISE(ABORT, 'Status is not registered for this record type');
            END;
        """)



def _migration_202612_student_data_management(connection):
    """Standardize grade projections, LRN uniqueness, and profile identity."""
    from decimal import Decimal, InvalidOperation

    cursor = connection.cursor()

    # Profile table is created centrally so integrity rules exist before the
    # student portal first opens. The legacy shape is retained for compatibility.
    if _table_exists(cursor, "users"):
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
        # users.full_name is the canonical account name; profile student_name
        # is a compatibility field kept synchronized with it.
        cursor.execute("""
            UPDATE student_profile_details
            SET student_name = (
                SELECT u.full_name FROM users u
                WHERE u.user_id=student_profile_details.user_id
            )
            WHERE EXISTS (
                SELECT 1 FROM users u
                WHERE u.user_id=student_profile_details.user_id
                  AND TRIM(COALESCE(u.full_name,'')) <> ''
            )
        """)
        _execute_script(cursor, """
            CREATE TRIGGER IF NOT EXISTS sync_profile_name_from_user
            AFTER UPDATE OF full_name ON users
            WHEN NEW.full_name IS NOT OLD.full_name
            BEGIN
                UPDATE student_profile_details
                SET student_name=NEW.full_name, updated_at=CURRENT_TIMESTAMP
                WHERE user_id=NEW.user_id;
            END;
            CREATE TRIGGER IF NOT EXISTS sync_user_name_from_profile_insert
            AFTER INSERT ON student_profile_details
            WHEN TRIM(COALESCE(NEW.student_name,'')) <> ''
            BEGIN
                UPDATE users SET full_name=NEW.student_name
                WHERE user_id=NEW.user_id AND full_name IS NOT NEW.student_name;
            END;
            CREATE TRIGGER IF NOT EXISTS sync_user_name_from_profile_update
            AFTER UPDATE OF student_name ON student_profile_details
            WHEN TRIM(COALESCE(NEW.student_name,'')) <> ''
             AND NEW.student_name IS NOT OLD.student_name
            BEGIN
                UPDATE users SET full_name=NEW.student_name
                WHERE user_id=NEW.user_id AND full_name IS NOT NEW.student_name;
            END;
        """)

        # LRN is optional in the profile, but when supplied it must be exactly
        # 12 digits and unique. Existing duplicate LRNs are not silently changed.
        _execute_script(cursor, """
            CREATE TRIGGER IF NOT EXISTS validate_profile_lrn_insert
            BEFORE INSERT ON student_profile_details
            WHEN TRIM(COALESCE(NEW.lrn,'')) <> ''
             AND (
                length(TRIM(NEW.lrn)) <> 12
                OR TRIM(NEW.lrn) GLOB '*[^0-9]*'
                OR EXISTS (
                    SELECT 1 FROM student_profile_details p
                    WHERE TRIM(p.lrn)=TRIM(NEW.lrn)
                )
             )
            BEGIN
                SELECT RAISE(ABORT, 'LRN must be 12 digits and unique');
            END;
            CREATE TRIGGER IF NOT EXISTS validate_profile_lrn_update
            BEFORE UPDATE OF lrn ON student_profile_details
            WHEN TRIM(COALESCE(NEW.lrn,'')) <> ''
             AND (
                length(TRIM(NEW.lrn)) <> 12
                OR TRIM(NEW.lrn) GLOB '*[^0-9]*'
                OR EXISTS (
                    SELECT 1 FROM student_profile_details p
                    WHERE TRIM(p.lrn)=TRIM(NEW.lrn)
                      AND p.user_id<>NEW.user_id
                )
             )
            BEGIN
                SELECT RAISE(ABORT, 'LRN must be 12 digits and unique');
            END;
        """)
        cursor.execute("""
            SELECT 1 FROM student_profile_details
            WHERE TRIM(COALESCE(lrn,'')) <> ''
            GROUP BY TRIM(lrn) HAVING COUNT(*) > 1 LIMIT 1
        """)
        if cursor.fetchone() is None:
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_student_profile_lrn
                ON student_profile_details(TRIM(lrn))
                WHERE TRIM(COALESCE(lrn,'')) <> ''
            """)

    # Keep the legacy grade string for compatibility, and add typed projections:
    # numeric marks use REAL; non-numeric marks (INC/DRP/etc.) use a text code.
    if _table_exists(cursor, "grades"):
        grade_columns = _columns(cursor, "grades")
        if "final_grade_numeric" not in grade_columns:
            cursor.execute("ALTER TABLE grades ADD COLUMN final_grade_numeric REAL")
        if "final_grade_symbol" not in grade_columns:
            cursor.execute("ALTER TABLE grades ADD COLUMN final_grade_symbol TEXT")

        # Keep typed projections current for all subsequent application writes.
        numeric_condition = """
            TRIM(COALESCE(NEW.final_grade,'')) <> ''
            AND TRIM(NEW.final_grade) NOT GLOB '*[^0-9.]*'
            AND TRIM(NEW.final_grade) NOT GLOB '*.*.*'
            AND TRIM(NEW.final_grade) GLOB '[0-9]*'
        """
        cursor.execute(f"""
            CREATE TRIGGER IF NOT EXISTS normalize_grade_after_insert
            AFTER INSERT ON grades
            BEGIN
                UPDATE grades
                SET final_grade_numeric = CASE
                        WHEN {numeric_condition} THEN CAST(TRIM(NEW.final_grade) AS REAL)
                        ELSE NULL END,
                    final_grade_symbol = CASE
                        WHEN TRIM(COALESCE(NEW.final_grade,'')) = '' THEN NULL
                        WHEN {numeric_condition} THEN NULL
                        ELSE UPPER(TRIM(NEW.final_grade)) END
                WHERE grade_id=NEW.grade_id;
            END
        """)
        cursor.execute(f"""
            CREATE TRIGGER IF NOT EXISTS normalize_grade_after_update
            AFTER UPDATE OF final_grade ON grades
            BEGIN
                UPDATE grades
                SET final_grade_numeric = CASE
                        WHEN {numeric_condition} THEN CAST(TRIM(NEW.final_grade) AS REAL)
                        ELSE NULL END,
                    final_grade_symbol = CASE
                        WHEN TRIM(COALESCE(NEW.final_grade,'')) = '' THEN NULL
                        WHEN {numeric_condition} THEN NULL
                        ELSE UPPER(TRIM(NEW.final_grade)) END
                WHERE grade_id=NEW.grade_id;
            END
        """)

        rows = cursor.execute(
            "SELECT grade_id, final_grade FROM grades WHERE final_grade IS NOT NULL"
        ).fetchall()
        for grade_id, raw_grade in rows:
            value = str(raw_grade).strip()
            if not value:
                continue
            try:
                numeric = Decimal(value)
                if not numeric.is_finite():
                    raise InvalidOperation
                cursor.execute("""
                    UPDATE grades
                    SET final_grade_numeric=?, final_grade_symbol=NULL
                    WHERE grade_id=?
                """, (float(numeric), grade_id))
            except (InvalidOperation, ValueError):
                cursor.execute("""
                    UPDATE grades
                    SET final_grade_numeric=NULL, final_grade_symbol=?
                    WHERE grade_id=?
                """, (value.upper(), grade_id))



def _migration_202612_fix_profile_lrn_upsert(connection):
    """Allow a profile UPSERT to retain its own LRN while rejecting other users' duplicates."""
    cursor = connection.cursor()
    if not _table_exists(cursor, "student_profile_details"):
        return

    # Recreate the INSERT trigger because the earlier version incorrectly
    # treated the same user's existing row as a duplicate during UPSERT.
    _execute_script(cursor, """
        DROP TRIGGER IF EXISTS validate_profile_lrn_insert;
        CREATE TRIGGER validate_profile_lrn_insert
        BEFORE INSERT ON student_profile_details
        WHEN TRIM(COALESCE(NEW.lrn,'')) <> ''
         AND (
            length(TRIM(NEW.lrn)) <> 12
            OR TRIM(NEW.lrn) GLOB '*[^0-9]*'
            OR EXISTS (
                SELECT 1 FROM student_profile_details p
                WHERE TRIM(p.lrn)=TRIM(NEW.lrn)
                  AND p.user_id<>NEW.user_id
            )
         )
        BEGIN
            SELECT RAISE(ABORT, 'LRN must be 12 digits and unique');
        END;

        DROP TRIGGER IF EXISTS validate_profile_lrn_update;
        CREATE TRIGGER validate_profile_lrn_update
        BEFORE UPDATE OF lrn ON student_profile_details
        WHEN TRIM(COALESCE(NEW.lrn,'')) <> ''
         AND (
            length(TRIM(NEW.lrn)) <> 12
            OR TRIM(NEW.lrn) GLOB '*[^0-9]*'
            OR EXISTS (
                SELECT 1 FROM student_profile_details p
                WHERE TRIM(p.lrn)=TRIM(NEW.lrn)
                  AND p.user_id<>NEW.user_id
            )
         )
        BEGIN
            SELECT RAISE(ABORT, 'LRN must be 12 digits and unique');
        END;
    """)


def _migration_202612_documents_and_account_lifecycle(connection):
    """Add document versioning and separate login/academic lifecycle statuses."""
    cursor = connection.cursor()
    if _table_exists(cursor, "users") and "account_status" not in _columns(cursor, "users"):
        cursor.execute("ALTER TABLE users ADD COLUMN account_status TEXT NOT NULL DEFAULT 'Active'")
    if _table_exists(cursor, "students") and "academic_status" not in _columns(cursor, "students"):
        cursor.execute("ALTER TABLE students ADD COLUMN academic_status TEXT NOT NULL DEFAULT 'Continuing'")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_account_status ON users(account_status, role)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_students_academic_status ON students(academic_status)")
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS validate_user_account_status_insert
        BEFORE INSERT ON users
        WHEN NEW.account_status NOT IN ('Active','Inactive','Suspended')
        BEGIN SELECT RAISE(ABORT, 'Invalid account status'); END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS validate_user_account_status_update
        BEFORE UPDATE OF account_status ON users
        WHEN NEW.account_status NOT IN ('Active','Inactive','Suspended')
        BEGIN SELECT RAISE(ABORT, 'Invalid account status'); END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS validate_student_academic_status_insert
        BEFORE INSERT ON students
        WHEN NEW.academic_status NOT IN ('Continuing','Graduated','Transferred','Leave of Absence','Withdrawn')
        BEGIN SELECT RAISE(ABORT, 'Invalid student academic status'); END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS validate_student_academic_status_update
        BEFORE UPDATE OF academic_status ON students
        WHEN NEW.academic_status NOT IN ('Continuing','Graduated','Transferred','Leave of Absence','Withdrawn')
        BEGIN SELECT RAISE(ABORT, 'Invalid student academic status'); END
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS document_requirements (
            requirement_id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_code TEXT NOT NULL,
            document_name TEXT NOT NULL,
            description TEXT,
            program_id INTEGER,
            year_level TEXT,
            academic_period_id INTEGER,
            is_required INTEGER NOT NULL DEFAULT 1 CHECK (is_required IN (0,1)),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            created_by INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (program_id) REFERENCES programs(program_id),
            FOREIGN KEY (academic_period_id) REFERENCES academic_periods(academic_period_id),
            FOREIGN KEY (created_by) REFERENCES users(user_id)
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_document_requirements_scope
        ON document_requirements(is_active, program_id, year_level, academic_period_id)
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_documents (
            document_id INTEGER PRIMARY KEY AUTOINCREMENT,
            requirement_id INTEGER NOT NULL,
            student_record_id INTEGER NOT NULL,
            academic_period_id INTEGER,
            version_number INTEGER NOT NULL,
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL UNIQUE,
            file_extension TEXT NOT NULL,
            file_size INTEGER NOT NULL CHECK (file_size > 0),
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK (status IN ('Pending','Verified','For Correction','Rejected')),
            uploaded_by INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (requirement_id) REFERENCES document_requirements(requirement_id),
            FOREIGN KEY (student_record_id) REFERENCES students(student_record_id),
            FOREIGN KEY (academic_period_id) REFERENCES academic_periods(academic_period_id),
            FOREIGN KEY (uploaded_by) REFERENCES users(user_id),
            UNIQUE(requirement_id, student_record_id, academic_period_id, version_number)
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_student_documents_student
        ON student_documents(student_record_id, academic_period_id, requirement_id, version_number)
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_document_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            status TEXT NOT NULL
                CHECK (status IN ('Pending','Verified','For Correction','Rejected')),
            remarks TEXT,
            action_by INTEGER NOT NULL,
            action_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (document_id) REFERENCES student_documents(document_id),
            FOREIGN KEY (action_by) REFERENCES users(user_id)
        )
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_student_document_history_document
        ON student_document_history(document_id, history_id)
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_student_document_history_update
        BEFORE UPDATE ON student_document_history
        BEGIN SELECT RAISE(ABORT, 'Document review history is immutable'); END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS protect_student_document_history_delete
        BEFORE DELETE ON student_document_history
        BEGIN SELECT RAISE(ABORT, 'Document review history is immutable'); END
    """)


MIGRATIONS = (
    ("2026_11_central_security_setup", _migration_202611_security_setup),
    ("2026_12_relational_architecture", _migration_202612_relational_architecture),
    ("2026_12_student_data_management", _migration_202612_student_data_management),
    ("2026_12_fix_profile_lrn_upsert", _migration_202612_fix_profile_lrn_upsert),
    ("2026_12_documents_account_lifecycle", _migration_202612_documents_and_account_lifecycle),
)


def apply_migrations(connection):
    """Apply the pending migration batch atomically using a savepoint."""
    cursor = connection.cursor()
    cursor.execute("SAVEPOINT mpes_apply_migrations")
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                migration_id TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for migration_id, migration in MIGRATIONS:
            if cursor.execute(
                "SELECT 1 FROM schema_migrations WHERE migration_id=?", (migration_id,)
            ).fetchone():
                continue
            migration(connection)
            cursor.execute(
                "INSERT INTO schema_migrations(migration_id) VALUES (?)", (migration_id,)
            )
        cursor.execute("RELEASE SAVEPOINT mpes_apply_migrations")
    except Exception:
        cursor.execute("ROLLBACK TO SAVEPOINT mpes_apply_migrations")
        cursor.execute("RELEASE SAVEPOINT mpes_apply_migrations")
        raise
