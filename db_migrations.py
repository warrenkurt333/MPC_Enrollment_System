"""Versioned, centralized SQLite schema migrations for MPC Enrollment System.

Migrations are additive and preserve legacy columns/records. Run through
DB_login.create_tables() after the base tables have been created.
"""
import re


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
        cursor.executescript("""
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
        cursor.executescript(f"""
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


MIGRATIONS = (
    ("2026_11_central_security_setup", _migration_202611_security_setup),
    ("2026_12_relational_architecture", _migration_202612_relational_architecture),
)


def apply_migrations(connection):
    """Apply each unapplied migration once, atomically within caller transaction."""
    cursor = connection.cursor()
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
