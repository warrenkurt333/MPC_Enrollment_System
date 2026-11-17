
import sqlite3
import os
import BE_Grades

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_PATH = os.path.join(
    BASE_DIR,
    "database",
    "Enrollment_test.db"
)


# Connect only to the test database
def test_connect_db():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# Redirect BE_Grades database connections
BE_Grades.connect_db = test_connect_db


# Test configuration
STUDENT_RECORD_ID = 4
ACADEMIC_PERIOD_ID = 1
YEAR_LEVEL = "Second Year"
SEMESTER = "First Semester"


print("DATABASE:", DATABASE_PATH)
print("\nRunning assignment test...")

success, message = BE_Grades.assign_semester_subjects(
    student_record_id=STUDENT_RECORD_ID,
    academic_period_id=ACADEMIC_PERIOD_ID,
    year_level=YEAR_LEVEL,
    semester=SEMESTER
)

print("\nRESULT:")
print("Success:", success)
print("Message:", message)


# Verify saved records
connection = test_connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT
        s.subject_code,
        s.subject_title,
        ss.status
    FROM student_subjects ss
    JOIN curriculum_subjects cs
        ON ss.curriculum_subject_id = cs.curriculum_subject_id
    JOIN subjects s
        ON cs.subject_id = s.subject_id
    WHERE ss.student_record_id = ?
      AND ss.academic_period_id = ?
      AND cs.year_level = ?
      AND cs.semester = ?
    ORDER BY cs.display_order
""", (
    STUDENT_RECORD_ID,
    ACADEMIC_PERIOD_ID,
    YEAR_LEVEL,
    SEMESTER
))

print("\nSAVED SUBJECTS:")
for row in cursor.fetchall():
    print(row)

print("\nRunning duplicate assignment test...")

success, message = BE_Grades.assign_semester_subjects(
    student_record_id=STUDENT_RECORD_ID,
    academic_period_id=ACADEMIC_PERIOD_ID,
    year_level=YEAR_LEVEL,
    semester=SEMESTER
)

print("\nDUPLICATE TEST RESULT:")
print("Success:", success)
print("Message:", message)


connection.close()
