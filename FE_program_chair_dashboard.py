import sys

if len(sys.argv) < 2:
    print("Error: Program Chair User ID is missing.")
    sys.exit()

user_id = int(sys.argv[1])


from BE_ProgramChair import get_program_chair_curriculum
from DB_login import connect_db



def get_program_chair_details(user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT u.full_name, p.program_code
            FROM program_chairs pc
            JOIN users u ON pc.user_id = u.user_id
            JOIN programs p ON pc.program_id = p.program_id
            WHERE pc.user_id = ?
        """, (user_id,))

        return cursor.fetchone()

    finally:
        connection.close()
        
        
def get_total_students(program_code):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT COUNT(*)
            FROM students s
            WHERE UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
        """, (program_code,))

        result = cursor.fetchone()
        return result[0]

    finally:
        connection.close()



def get_enrollment_status_count(program_code, status):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT COUNT(*)
            FROM enrollments e
            JOIN students s
                ON e.student_record_id = s.student_record_id
            WHERE UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
              AND LOWER(TRIM(e.status)) = LOWER(TRIM(?))
        """, (program_code, status))

        result = cursor.fetchone()
        return result[0]

    finally:
        connection.close()


success, curriculum = get_program_chair_curriculum(user_id)

if not success:
    print("Error:", curriculum)
    sys.exit()


chair_details = get_program_chair_details(user_id)

if chair_details is None:
    print("Error: Program Chair details not found.")
    sys.exit()

chair_name, program_code = chair_details
    
    
total_students = get_total_students(program_code)
for_assessment_count = get_enrollment_status_count(
    program_code,
    "For Assessment"
)
enrolled_count = get_enrollment_status_count(
    program_code,
    "Enrolled"
)

print("Total Students:", total_students)
print("For Assessment:", for_assessment_count)
print("Enrolled:", enrolled_count)
    
print("Program Chair User ID:", user_id)
print("Curriculum successfully loaded!")
print("Total Curriculum Subjects:", len(curriculum))


import customtkinter as ctk
from tkinter import messagebox

# Dashboard Window
ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

app = ctk.CTk()

app.title("MPC Enrollment System - Program Chair")
app.geometry("1000x600")
app.configure(fg_color="#F6F3F8")



# Sidebar
sidebar = ctk.CTkFrame(
    app,
    width=230,
    corner_radius=0,
    fg_color="#352447"
)

sidebar.pack(side="left", fill="y")
sidebar.pack_propagate(False)



# Main Content Area
main_content = ctk.CTkFrame(
    app,
    corner_radius=0,
    fg_color="#F6F3F8"
)

main_content.pack(
    side="right",
    fill="both",
    expand=True
)



# Dashboard Heading
dashboard_title = ctk.CTkLabel(
    main_content,
    text="Program Chair Dashboard",
    font=("Arial", 28, "bold"),
    text_color="#352447"
)

dashboard_title.pack(
    anchor="w",
    padx=30,
    pady=(30, 5)
)

dashboard_subtitle = ctk.CTkLabel(
    main_content,
    text=f"Welcome, {chair_name}!",
    font=("Arial", 15),
    text_color="#6B587D"
)

dashboard_subtitle.pack(
    anchor="w",
    padx=30,
    pady=(0, 25)
)


# Summary Cards Container
summary_frame = ctk.CTkFrame(
    main_content,
    fg_color="transparent"
)

summary_frame.pack(
    fill="x",
    padx=30,
    pady=10
)


# Total Students Card
total_students_card = ctk.CTkFrame(
    summary_frame,
    width=200,
    height=120,
    fg_color="#FFFFFF",
    corner_radius=12,
    border_width=2,
    border_color="#E5BD20"
)

total_students_card.pack(
    side="left",
    padx=(0, 15)
)

total_students_card.pack_propagate(False)

total_students_label = ctk.CTkLabel(
    total_students_card,
    text="Total Students",
    font=("Arial", 15, "bold"),
    text_color="#352447"
)

total_students_label.pack(pady=(20, 5))

total_students_value = ctk.CTkLabel(
    total_students_card,
    text=str(total_students),
    font=("Arial", 28, "bold"),
    text_color="#352447"
)

total_students_value.pack()


# For Assessment Card
assessment_card = ctk.CTkFrame(
    summary_frame,
    width=200,
    height=120,
    fg_color="#FFFFFF",
    corner_radius=12,
    border_width=2,
    border_color="#E5BD20"
)

assessment_card.pack(
    side="left",
    padx=15
)

assessment_card.pack_propagate(False)

assessment_label = ctk.CTkLabel(
    assessment_card,
    text="For Assessment",
    font=("Arial", 15, "bold"),
    text_color="#352447"
)

assessment_label.pack(pady=(20, 5))

assessment_value = ctk.CTkLabel(
    assessment_card,
    text=str(for_assessment_count),
    font=("Arial", 28, "bold"),
    text_color="#352447"
)

assessment_value.pack()



# Enrolled Card
enrolled_card = ctk.CTkFrame(
    summary_frame,
    width=200,
    height=120,
    fg_color="#FFFFFF",
    corner_radius=12,
    border_width=2,
    border_color="#E5BD20"
)

enrolled_card.pack(
    side="left",
    padx=15
)

enrolled_card.pack_propagate(False)

enrolled_label = ctk.CTkLabel(
    enrolled_card,
    text="Enrolled",
    font=("Arial", 15, "bold"),
    text_color="#352447"
)

enrolled_label.pack(pady=(20, 5))

enrolled_value = ctk.CTkLabel(
    enrolled_card,
    text=str(enrolled_count),
    font=("Arial", 28, "bold"),
    text_color="#352447"
)

enrolled_value.pack()







# Sidebar Title
sidebarTitle = ctk.CTkLabel(
    sidebar,
    text="MPC ENROLLMENT\nSYSTEM",
    font=("Arial", 22, "bold"),
    text_color="#E5BD20",
    justify="center"
)

sidebarTitle.pack(pady=(35, 40))

# Program Chair Information
chairInfo = ctk.CTkLabel(
    sidebar,
    text=f"{chair_name}\n{program_code}",
    font=("Arial", 14, "bold"),
    text_color="#FFFFFF",
    justify="center"
)

chairInfo.pack(pady=(0, 30))


# Navigation Buttons
navigation_buttons = [
    "Dashboard",
    "Student List",
    "Subject Selection",
    "Enrollment Records",
    "EAF Processing"
]

for button_text in navigation_buttons:
    nav_button = ctk.CTkButton(
        sidebar,
        text=button_text,
        font=("Arial", 14, "bold"),
        height=40,
        corner_radius=8,
        fg_color="transparent",
        hover_color="#59436F",
        text_color="#FFFFFF",
        anchor="w"
    )

    nav_button.pack(
        fill="x",
        padx=15,
        pady=5
    )

app.mainloop()
