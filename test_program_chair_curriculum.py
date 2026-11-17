from BE_ProgramChair import (
    get_program_chair_curriculum,
    get_curriculum_with_prerequisites,
    prepare_subject_selection,
    save_student_enrollment
)


# Use an existing Program Chair user ID from your database
user_id = int(input("Program Chair User ID: "))

# Use an existing student record ID
student_record_id = int(input("Student Record ID: "))


print("\n=== TEST 1: GET PROGRAM CHAIR CURRICULUM ===")

success, curriculum = get_program_chair_curriculum(user_id)

if success:
    print("SUCCESS")
    print("Total Subjects:", len(curriculum))

    for subject in curriculum:
        print(
            subject[1],
            "-",
            subject[2],
            "-",
            subject[3],
            "units"
        )
else:
    print("FAILED:", curriculum)


print("\n=== TEST 2: CURRICULUM WITH PREREQUISITES ===")

success, subjects = get_curriculum_with_prerequisites(
    user_id,
    student_record_id
)

if success:
    print("SUCCESS")
    print("Total Subjects:", len(subjects))

    for subject in subjects:
        print("\nSubject:", subject["subject_code"])
        print("Title:", subject["subject_title"])
        print("Units:", subject["units"])
        print("Prerequisite:", subject["prerequisite"])
        print("Prerequisite Status:", subject["prerequisite_status"])
else:
    print("FAILED:", subjects)




from DB_login import connect_db

connection = connect_db()
cursor = connection.cursor()

print("\n=== REGISTERED PROGRAM CHAIRS ===")

cursor.execute("""
    SELECT
        u.user_id,
        u.full_name,
        u.email,
        p.program_code
    FROM program_chairs pc
    JOIN users u
        ON pc.user_id = u.user_id
    JOIN programs p
        ON pc.program_id = p.program_id
""")

for chair in cursor.fetchall():
    print(chair)

connection.close()



print("\n=== TEST 3: SUBJECT SELECTION ===")

# Select the first two subjects from the curriculum
selected_ids = [
    subjects[0]["curriculum_subject_id"],
    subjects[1]["curriculum_subject_id"]
]

success, result = prepare_subject_selection(
    user_id,
    student_record_id,
    selected_ids
)

if success:
    print("SUCCESS")
    print("\nSelected Subjects:")

    for subject in result["selected_subjects"]:
        print(
            subject["subject_code"],
            "-",
            subject["subject_title"],
            "-",
            subject["units"],
            "units"
        )

    print("\nTotal Units:", result["total_units"])

else:
    print("FAILED:", result)



print("\n=== TEST 4: ACADEMIC PERIODS ===")

connection = connect_db()
cursor = connection.cursor()

cursor.execute("""
    SELECT academic_period_id, school_year, semester
    FROM academic_periods
    ORDER BY academic_period_id
""")

periods = cursor.fetchall()

if periods:
    print("SUCCESS")
    print("\nAvailable Academic Periods:")

    for period in periods:
        print(period)
else:
    print("No academic periods found!")

connection.close()