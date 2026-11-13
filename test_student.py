
from BE_Student import get_all_students

students = get_all_students()

if not students:
    print("No student records found.")

else:
    print("\n========== STUDENT RECORDS ==========")

    for student in students:

        user_id = student[0]
        student_id = student[1]
        full_name = student[2]
        email = student[3]
        program = student[4]
        year_level = student[5]

        print("------------------------------------")
        print("User ID:", user_id)
        print("Student ID:", student_id)
        print("Full Name:", full_name)
        print("Email:", email)
        print("Program:", program)
        print("Year Level:", year_level)

    print("====================================")
