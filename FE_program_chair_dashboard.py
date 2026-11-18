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


def get_program_students(program_code):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                s.student_id,
                u.full_name,
                u.email,
                s.program,
                s.year_level
            FROM students s
            JOIN users u
                ON s.user_id = u.user_id
            WHERE u.role = 'Student'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
            ORDER BY u.full_name COLLATE NOCASE
        """, (program_code,))

        return cursor.fetchall()

    finally:
        connection.close()


def open_student_list_window():
    student_window = ctk.CTkToplevel(app)
    student_window.title("Program Chair - Student List")
    student_window.geometry("900x560")
    student_window.configure(fg_color="#F6F3F8")

    title = ctk.CTkLabel(
        student_window,
        text=f"{program_code} - Student List",
        font=("Arial", 24, "bold"),
        text_color="#352447"
    )
    title.pack(anchor="w", padx=25, pady=(20, 5))

    subtitle = ctk.CTkLabel(
        student_window,
        text="Students under your assigned program",
        font=("Arial", 13),
        text_color="#6B587D"
    )
    subtitle.pack(anchor="w", padx=25, pady=(0, 15))

    table = ctk.CTkScrollableFrame(
        student_window,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    table.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    columns = [
        ("Student ID", 120),
        ("Full Name", 190),
        ("Email", 250),
        ("Program", 110),
        ("Year Level", 120)
    ]

    for column_index, (heading, width) in enumerate(columns):
        table.grid_columnconfigure(column_index, minsize=width, weight=1)

        header = ctk.CTkLabel(
            table,
            text=heading,
            width=width,
            font=("Arial", 12, "bold"),
            text_color="#FFFFFF",
            fg_color="#352447",
            corner_radius=5
        )
        header.grid(
            row=0,
            column=column_index,
            padx=3,
            pady=5,
            sticky="ew"
        )

    try:
        students = get_program_students(program_code)
    except Exception as error:
        messagebox.showerror(
            "Student List Error",
            f"Unable to load students: {error}",
            parent=student_window
        )
        return

    if not students:
        empty_label = ctk.CTkLabel(
            table,
            text="No students found for this program.",
            font=("Arial", 14),
            text_color="#6B587D"
        )
        empty_label.grid(
            row=1,
            column=0,
            columnspan=len(columns),
            padx=10,
            pady=25
        )
        return

    for row_index, student in enumerate(students, start=1):
        for column_index, value in enumerate(student):
            cell = ctk.CTkLabel(
                table,
                text=str(value if value is not None else ""),
                width=columns[column_index][1],
                font=("Arial", 11),
                text_color="#352447",
                fg_color="#F6F3F8" if row_index % 2 else "#FFFFFF",
                anchor="w"
            )
            cell.grid(
                row=row_index,
                column=column_index,
                padx=3,
                pady=2,
                sticky="ew"
            )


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

navigation_actions = {
    "Student List": open_student_list_window
}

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
        anchor="w",
        command=navigation_actions.get(button_text)
    )

    nav_button.pack(
        fill="x",
        padx=15,
        pady=5
    )

app.mainloop()
