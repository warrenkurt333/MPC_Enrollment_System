
import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_PATH = os.environ.get(
    "MPES_DATABASE_PATH",
    os.path.join(BASE_DIR, "database", "Enrollment.db")
)
DATABASE_PATH = os.path.abspath(DATABASE_PATH)

def connect_db():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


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

    # Add account-security fields safely to existing databases.
    # Existing password hashes and user records are preserved.
    cursor.execute("PRAGMA table_info(users)")
    user_columns = {row[1] for row in cursor.fetchall()}

    if "must_change_password" not in user_columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0
        """)

    if "security_question" not in user_columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN security_question TEXT
        """)

    if "security_answer_hash" not in user_columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN security_answer_hash TEXT
        """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            migration_id TEXT PRIMARY KEY,
            applied_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    migration_id = "2026_11_student_first_login_security_setup"
    cursor.execute(
        "SELECT migration_id FROM schema_migrations WHERE migration_id = ?",
        (migration_id,)
    )

    if cursor.fetchone() is None:
        # Existing student accounts complete the new setup once.
        cursor.execute("""
            UPDATE users
            SET must_change_password = 1
            WHERE role = 'Student'
        """)
        cursor.execute(
            "INSERT INTO schema_migrations (migration_id) VALUES (?)",
            (migration_id,)
        )

    # Extend first-login security to existing staff and Admin accounts.
    staff_migration_id = "2026_11_staff_first_login_security_setup"
    cursor.execute(
        "SELECT migration_id FROM schema_migrations WHERE migration_id = ?",
        (staff_migration_id,)
    )
    if cursor.fetchone() is None:
        cursor.execute("""
            UPDATE users
            SET must_change_password = 1
            WHERE role IN ('Registrar', 'Program Chair', 'Admin')
        """)
        cursor.execute(
            "INSERT INTO schema_migrations (migration_id) VALUES (?)",
            (staff_migration_id,)
        )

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
    



    connection.commit()
    connection.close()


if __name__ == "__main__":
    create_tables()
    print("Database and tables created successfully!")
