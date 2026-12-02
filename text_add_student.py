
from BE_AddStudent import add_student
from getpass import getpass

admin_user_id = input("Admin user ID: ")
student_id = input("Student ID: ")
full_name = input("Full Name: ")
email = input("School Email: ")
program = input("Program: ")
year_level = input("Year Level: ")
password = getpass("Temporary Password: ")

success, message = add_student(
    admin_user_id,
    student_id,
    full_name,
    email,
    program,
    year_level,
    password
)

print(message)
