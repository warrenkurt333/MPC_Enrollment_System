
from DB_login import connect_db
from BE_Grades import (
    get_student_subjects,
    assign_semester_subjects
)

# Kunin ang student record ID gamit ang school email
connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT student_record_id
    FROM students
    JOIN users ON students.user_id = users.user_id
    WHERE users.email = ?
""", ("kurt@mpc.edu.ph",))

student = cursor.fetchone()
connection.close()

if student is None:
    print("Student not found!")
else:
    student_record_id = student[0]

    subjects = get_student_subjects(student_record_id)

    print("Student Record ID:", student_record_id)
    print("Total Student Subjects:", len(subjects))

    for subject in subjects:
        print(subject)
        

connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT COUNT(*)
    FROM curriculum_subjects
    JOIN programs ON curriculum_subjects.program_id = programs.program_id
    JOIN students ON students.program = programs.program_code
    WHERE students.student_record_id = ?
""", (student_record_id,))

print("Available Curriculum Subjects:", cursor.fetchone()[0])

connection.close()

connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT academic_period_id, school_year, semester
    FROM academic_periods
    ORDER BY academic_period_id
""")

academic_periods = cursor.fetchall()

print("\nACADEMIC PERIODS:")
for period in academic_periods:
    print(period)

connection.close()




connection = connect_db()
cursor = connection.cursor()

cursor.execute("SELECT COUNT(*) FROM academic_periods")
print("Total Academic Periods:", cursor.fetchone()[0])

connection.close()


connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT student_id, program, year_level
    FROM students
    WHERE student_record_id = ?
""", (4,))

print("STUDENT DETAILS:", cursor.fetchone())

connection.close()


connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT
        s.subject_code,
        s.subject_title,
        s.units
    FROM curriculum_subjects cs
    JOIN subjects s
        ON cs.subject_id = s.subject_id
    JOIN programs p
        ON cs.program_id = p.program_id
    WHERE p.program_code = ?
      AND cs.year_level = ?
      AND cs.semester = ?
    ORDER BY cs.display_order
""", ("BSCpE", "Fourth Year", "First Semester"))

fourth_year_subjects = cursor.fetchall()

print("\nFOURTH YEAR - FIRST SEMESTER:")
for subject in fourth_year_subjects:
    print(subject)

print("Total Subjects:", len(fourth_year_subjects))

connection.close()


success, message = assign_semester_subjects(
    student_record_id=4,
    academic_period_id=1,
    year_level="Fourth Year",
    semester="First Semester"
)

print("\nASSIGNMENT RESULT:", message)


subjects = get_student_subjects(
    student_record_id=4,
    academic_period_id=1
)

print("\nFINAL SUBJECT COUNT:", len(subjects))