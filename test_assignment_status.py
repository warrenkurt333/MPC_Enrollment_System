import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_PATH = os.path.join(
    BASE_DIR,
    "database",
    "Enrollment_test.db"
)

connection = sqlite3.connect(DATABASE_PATH)
cursor = connection.cursor()



print("STUDENTS:")
cursor.execute("""
    SELECT
        student_record_id,
        student_id,
        program,
        year_level
    FROM students
    ORDER BY student_record_id
""")

for row in cursor.fetchall():
    print(row)

print("\nACADEMIC PERIODS:")
cursor.execute("""
    SELECT academic_period_id, school_year, semester
    FROM academic_periods
    ORDER BY academic_period_id
""")
for row in cursor.fetchall():
    print(row)

print("\nEXISTING STUDENT SUBJECT ASSIGNMENTS:")
cursor.execute("""
    SELECT student_record_id, academic_period_id, status, COUNT(*)
    FROM student_subjects
    GROUP BY student_record_id, academic_period_id, status
    ORDER BY student_record_id, academic_period_id
""")
for row in cursor.fetchall():
    print(row)

print("\nCURRICULUM YEAR LEVELS AND PROGRAMS:")

cursor.execute("""
    SELECT DISTINCT
        cs.year_level,
        cs.semester,
        cs.program_id
    FROM curriculum_subjects cs
    ORDER BY cs.program_id, cs.year_level, cs.semester
""")

for row in cursor.fetchall():
    print(row)




print("\nSECOND YEAR FIRST SEMESTER CURRICULUM:")

cursor.execute("""
    SELECT
        cs.curriculum_subject_id,
        s.subject_code,
        s.subject_title,
        cs.year_level,
        cs.semester
    FROM curriculum_subjects cs
    JOIN subjects s
        ON cs.subject_id = s.subject_id
    WHERE cs.program_id = 1
      AND cs.year_level = 'Second Year'
      AND cs.semester = 'First Semester'
    ORDER BY cs.display_order
""")

for row in cursor.fetchall():
    print(row)
    
connection.close()