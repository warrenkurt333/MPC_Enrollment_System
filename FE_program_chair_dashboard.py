import sys
import os
import customtkinter
import tkinter


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from DB_login import connect_db
from BE_Curriculum import get_full_curriculum


if len(sys.argv) < 2:
    print("Student ID is missing!")
    sys.exit()

user_id = int(sys.argv[1])


def get_student_info(user_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                users.full_name,
                users.email,
                students.student_id,
                students.program,
                students.year_level
            FROM users
            JOIN students
            ON users.user_id = students.user_id
            WHERE users.user_id = ?
        """, (user_id,))

        student = cursor.fetchone()

        return student

    finally:
        connection.close()
        
student_info = get_student_info(user_id)

<<<<<<< HEAD
if student_info is None:
    print("Student information not found!")
=======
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
>>>>>>> c148a8928d0749fdcbcbf7bb9b717797db8a55b2
    sys.exit()

full_name = student_info[0]
email = student_info[1]
student_id = student_info[2]
program = student_info[3]
year_level = student_info[4]

customtkinter.set_appearance_mode("light")
customtkinter.set_default_color_theme("blue")

studentDashboard = customtkinter.CTk()

<<<<<<< HEAD
studentDashboard.title("MPC Enrollment System - Student Portal")
studentDashboard.geometry("1000x600")
studentDashboard.configure(fg_color="#F6F3F8")
=======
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
>>>>>>> c148a8928d0749fdcbcbf7bb9b717797db8a55b2



# Sidebar
Sidebar = customtkinter.CTkFrame(
    master=studentDashboard,
    width=220,
    corner_radius=0,
    fg_color="#352447"
)

Sidebar.pack(
    side="left",
    fill="y"
)

# Sidebar Title
SidebarTitle = customtkinter.CTkLabel(
    master=Sidebar,
    text="MPC STUDENT",
    font=("Arial", 22, "bold"),
    text_color="#E5BD20"
)

SidebarTitle.pack(
    pady=(30, 40),
    padx=20
)

# Navigation Buttons
DashboardButton = customtkinter.CTkButton(
    master=Sidebar,
    text="Dashboard",
    height=40,
    fg_color="#E5BD20",
    hover_color="#CDA719",
    text_color="#252525",
    anchor="w"
)

DashboardButton.pack(
    fill="x",
    padx=15,
    pady=8
)

ProfileButton = customtkinter.CTkButton(
    master=Sidebar,
    text="My Profile",
    height=40,
    fg_color="transparent",
    hover_color="#49365F",
    text_color="#FFFFFF",
    anchor="w"
)

ProfileButton.pack(
    fill="x",
    padx=15,
    pady=8
)

EnrollmentButton = customtkinter.CTkButton(
    master=Sidebar,
    text="Enrollment",
    height=40,
    fg_color="transparent",
    hover_color="#49365F",
    text_color="#FFFFFF",
    anchor="w"
)

EnrollmentButton.pack(
    fill="x",
    padx=15,
    pady=8
)

StatusButton = customtkinter.CTkButton(
    master=Sidebar,
    text="Enrollment Status",
    height=40,
    fg_color="transparent",
    hover_color="#49365F",
    text_color="#FFFFFF",
    anchor="w"
)

StatusButton.pack(
    fill="x",
    padx=15,
    pady=8
)


# Curriculum Button
CurriculumButton = customtkinter.CTkButton(
    master=Sidebar,
    text="My Curriculum",
    height=40,
    fg_color="transparent",
    hover_color="#49365F",
    text_color="#FFFFFF",
    anchor="w"
)

CurriculumButton.pack(
    fill="x",
    padx=15,
    pady=8
)




# Main Content
MainContent = customtkinter.CTkFrame(
    master=studentDashboard,
    fg_color="#F6F3F8",
    corner_radius=0
)

MainContent.pack(
    side="right",
    fill="both",
    expand=True,
    padx=25,
    pady=25
)

# Welcome Text
WelcomeLabel = customtkinter.CTkLabel(
    master=MainContent,
    text=f"Welcome, {full_name}!",
    font=("Arial", 26, "bold"),
    text_color="#352447"
)

WelcomeLabel.pack(
    anchor="w",
    pady=(10, 5)
)

# Subtitle
SubtitleLabel = customtkinter.CTkLabel(
    master=MainContent,
    text="Manage your student information and enrollment here.",
    font=("Arial", 14),
    text_color="#777777"
)

SubtitleLabel.pack(
    anchor="w",
    pady=(0, 25)
)


# Information Cards Frame
CardsFrame = customtkinter.CTkFrame(
    master=MainContent,
    fg_color="transparent"
)

CardsFrame.pack(
    fill="x",
    pady=10
)

# Student ID Card
StudentIDCard = customtkinter.CTkFrame(
    master=CardsFrame,
    fg_color="#FFFFFF",
    corner_radius=12,
    border_width=1,
    border_color="#E5BD20"
)

StudentIDCard.pack(
    side="left",
    fill="both",
    expand=True,
    padx=(0, 10)
)

StudentIDLabel = customtkinter.CTkLabel(
    master=StudentIDCard,
    text="STUDENT ID",
    font=("Arial", 13, "bold"),
    text_color="#777777"
)

StudentIDLabel.pack(pady=(20, 5))

<<<<<<< HEAD
StudentIDValue = customtkinter.CTkLabel(
    master=StudentIDCard,
    text=student_id,
=======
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
>>>>>>> c148a8928d0749fdcbcbf7bb9b717797db8a55b2
    font=("Arial", 22, "bold"),
    text_color="#352447"
)

StudentIDValue.pack(pady=(0, 20))


# Program Card
ProgramCard = customtkinter.CTkFrame(
    master=CardsFrame,
    fg_color="#FFFFFF",
    corner_radius=12,
    border_width=1,
    border_color="#E5BD20"
)

ProgramCard.pack(
    side="left",
    fill="both",
    expand=True,
    padx=(10, 0)
)

ProgramLabel = customtkinter.CTkLabel(
    master=ProgramCard,
    text="PROGRAM",
    font=("Arial", 13, "bold"),
    text_color="#777777"
)

ProgramLabel.pack(pady=(20, 5))

ProgramValue = customtkinter.CTkLabel(
    master=ProgramCard,
    text=program,
    font=("Arial", 22, "bold"),
    text_color="#352447"
)

ProgramValue.pack(pady=(0, 20))



# Profile Page
ProfileFrame = customtkinter.CTkFrame(
    master=MainContent,
    fg_color="transparent"
)

ProfileTitle = customtkinter.CTkLabel(
    master=ProfileFrame,
    text="My Profile",
    font=("Arial", 26, "bold"),
    text_color="#352447"
)

ProfileTitle.pack(
    anchor="w",
    pady=(10, 20)
)

# Profile Information Card
ProfileCard = customtkinter.CTkFrame(
    master=ProfileFrame,
    fg_color="#FFFFFF",
    corner_radius=12,
    border_width=1,
    border_color="#E5BD20"
)

ProfileCard.pack(
    fill="x",
    pady=5
)







# Full Name
FullNameLabel = customtkinter.CTkLabel(
    master=ProfileCard,
    text="FULL NAME",
    font=("Arial", 12, "bold"),
    text_color="#777777"
)

FullNameLabel.pack(anchor="w", padx=25, pady=(20, 5))

FullNameValue = customtkinter.CTkLabel(
    master=ProfileCard,
    text=full_name,
    font=("Arial", 16, "bold"),
    text_color="#352447"
)

FullNameValue.pack(anchor="w", padx=25)

# Email
EmailLabel = customtkinter.CTkLabel(
    master=ProfileCard,
    text="SCHOOL EMAIL",
    font=("Arial", 12, "bold"),
    text_color="#777777"
)

EmailLabel.pack(anchor="w", padx=25, pady=(20, 5))

EmailValue = customtkinter.CTkLabel(
    master=ProfileCard,
    text=email,
    font=("Arial", 16),
    text_color="#352447"
)

EmailValue.pack(anchor="w", padx=25)

# Student ID
ProfileStudentIDLabel = customtkinter.CTkLabel(
    master=ProfileCard,
    text="STUDENT ID",
    font=("Arial", 12, "bold"),
    text_color="#777777"
)

ProfileStudentIDLabel.pack(anchor="w", padx=25, pady=(20, 5))

ProfileStudentIDValue = customtkinter.CTkLabel(
    master=ProfileCard,
    text=student_id,
    font=("Arial", 16),
    text_color="#352447"
)

ProfileStudentIDValue.pack(anchor="w", padx=25)

# Program
ProfileProgramLabel = customtkinter.CTkLabel(
    master=ProfileCard,
    text="PROGRAM",
    font=("Arial", 12, "bold"),
    text_color="#777777"
)

ProfileProgramLabel.pack(anchor="w", padx=25, pady=(20, 5))

ProfileProgramValue = customtkinter.CTkLabel(
    master=ProfileCard,
    text=program,
    font=("Arial", 16),
    text_color="#352447"
)

ProfileProgramValue.pack(anchor="w", padx=25, pady=(0, 20))



# Year Level
ProfileYearLevelLabel = customtkinter.CTkLabel(
    master=ProfileCard,
    text="YEAR LEVEL",
    font=("Arial", 12, "bold"),
    text_color="#777777"
)

ProfileYearLevelLabel.pack(
    anchor="w",
    padx=25,
    pady=(20, 5)
)

ProfileYearLevelValue = customtkinter.CTkLabel(
    master=ProfileCard,
    text=year_level,
    font=("Arial", 16),
    text_color="#352447"
)

ProfileYearLevelValue.pack(
    anchor="w",
    padx=25,
    pady=(0, 20)
)



# Curriculum Checklist Page
CurriculumFrame = customtkinter.CTkFrame(
    master=MainContent,
    fg_color="transparent"
)

CurriculumTitle = customtkinter.CTkLabel(
    master=CurriculumFrame,
    text="My Curriculum Checklist",
    font=("Arial", 26, "bold"),
    text_color="#352447"
)

CurriculumTitle.pack(
    anchor="w",
    pady=(10, 5)
)

CurriculumSubtitle = customtkinter.CTkLabel(
    master=CurriculumFrame,
    text=f"{program} - Complete Curriculum",
    font=("Arial", 14),
    text_color="#777777"
)

CurriculumSubtitle.pack(
    anchor="w",
    pady=(0, 20)
)

# Curriculum Subjects Container
CurriculumSubjectsFrame = customtkinter.CTkScrollableFrame(
    master=CurriculumFrame,
    fg_color="transparent",
    height=420
)

CurriculumSubjectsFrame.pack(
    fill="both",
    expand=True,
    pady=5
)


# Load Curriculum Subjects
def load_curriculum_subjects():

    # Clear previous subjects
    for widget in CurriculumSubjectsFrame.winfo_children():
        widget.destroy()

    subjects = get_full_curriculum(program)

    if not subjects:
        customtkinter.CTkLabel(
            master=CurriculumSubjectsFrame,
            text="No curriculum subjects found.",
            font=("Arial", 14),
            text_color="#777777"
        ).pack(pady=20)

        return
    
    # Group subjects by year level and semester
    grouped_subjects = {}

    for subject in subjects:

        year = subject[4]
        semester = subject[5]

        if year not in grouped_subjects:
            grouped_subjects[year] = {}

        if semester not in grouped_subjects[year]:
            grouped_subjects[year][semester] = []

        grouped_subjects[year][semester].append(subject)
    
    
    # Display grouped curriculum
    for year, semesters in grouped_subjects.items():

        YearFrame = customtkinter.CTkFrame(
            master=CurriculumSubjectsFrame,
            fg_color="#FFFFFF",
            corner_radius=10,
            border_width=1,
            border_color="#E5BD20"
        )

        YearFrame.pack(
            fill="x",
            padx=5,
            pady=10
        )

        YearTitle = customtkinter.CTkLabel(
            master=YearFrame,
            text=year,
            font=("Arial", 20, "bold"),
            text_color="#352447"
        )

        YearTitle.pack(
            anchor="w",
            padx=15,
            pady=15
        )
        
        
        
        
        # Display semesters
        for semester, semester_subjects in semesters.items():

            SemesterTitle = customtkinter.CTkLabel(
                master=YearFrame,
                text=semester,
                font=("Arial", 16, "bold"),
                text_color="#E5BD20"
            )

            SemesterTitle.pack(
                anchor="w",
                padx=20,
                pady=(10, 5)
            )         
    

            # Printed Checklist Table
            headers = [
                "Grade",
                "Subject Title",
                "Code",
                "Units",
                "Prerequisite",
                "Corequisite",
                "Instructor"
            ]

            column_widths = [55, 185, 75, 45, 105, 105, 125]

            SemesterTableFrame = customtkinter.CTkFrame(
                master=YearFrame,
                fg_color="#FFFFFF",
                corner_radius=0
            )
            SemesterTableFrame.pack(
                fill="x",
                padx=15,
                pady=(5, 10)
            )

            for column, width in enumerate(column_widths):
                SemesterTableFrame.grid_columnconfigure(
                    column,
                    minsize=width,
                    weight=width
                )

            # Header Row
            for column, header in enumerate(headers):
                HeaderCell = customtkinter.CTkLabel(
                    master=SemesterTableFrame,
                    text=header,
                    font=("Arial", 10, "bold"),
                    text_color="#000000",
                    fg_color="#FFFFFF",
                    corner_radius=0,
                    wraplength=column_widths[column] - 10,
                    anchor="center",
                    justify="center",
                    border_width=1,
                    border_color="#000000"
                )
                HeaderCell.grid(
                    row=0,
                    column=column,
                    padx=0,
                    pady=0,
                    sticky="nsew"
                )

            # Subject Rows
            for row_index, subject in enumerate(
                semester_subjects,
                start=1
            ):
                subject_values = [
                    "",
                    subject[2],
                    subject[1],
                    subject[3],
                    subject[6] if subject[6] else "",
                    subject[7] if subject[7] else "",
                    ""
                ]

                for column, value in enumerate(subject_values):
                    SubjectCell = customtkinter.CTkLabel(
                        master=SemesterTableFrame,
                        text=str(value),
                        font=("Arial", 10),
                        text_color="#000000",
                        fg_color="#FFFFFF",
                        corner_radius=0,
                        wraplength=column_widths[column] - 10,
                        anchor="center" if column in (0, 3) else "w",
                        justify="center" if column in (0, 3) else "left",
                        border_width=1,
                        border_color="#000000"  
                    )
                    SubjectCell.grid(
                        row=row_index,
                        column=column,
                        padx=0,
                        pady=0,
                        sticky="nsew"
                    )
                    
                    # Semester Total Units
                    total_units = sum(
                        subject[3] for subject in semester_subjects
                    )

                    TotalUnitsLabel = customtkinter.CTkLabel(
                        master=SemesterTableFrame,
                        text=f"TOTAL UNITS: {total_units}",
                        font=("Arial", 10, "bold"),
                        text_color="#000000",
                        fg_color="#FFFFFF",
                        corner_radius=0,
                        anchor="e",
                        border_width=1,
                        border_color="#000000"
                    )

                    TotalUnitsLabel.grid(
                        row=len(semester_subjects) + 1,
                        column=0,
                        columnspan=7,
                        padx=0,
                        pady=0,
                        sticky="nsew"
                    )
                    
                    
                    # Year Total Units
                    year_total_units = sum(
                        subject[3]
                        for semester_subjects in semesters.values()
                        for subject in semester_subjects
                    )

                    YearTotalLabel = customtkinter.CTkLabel(
                        master=YearFrame,
                        text=f"TOTAL UNITS FOR {year.upper()}: {year_total_units}",
                        font=("Arial", 12, "bold"),
                        text_color="#352447",
                        fg_color="#FFFFFF",
                        anchor="e"
                    )

                    YearTotalLabel.pack(
                        anchor="e",
                        padx=20,
                        pady=(5, 15)
                    )



        
                

# Show Dashboard Page
def show_dashboard_page():

    ProfileFrame.pack_forget()
    CurriculumFrame.pack_forget()

    WelcomeLabel.pack(anchor="w", pady=(10, 5))
    SubtitleLabel.pack(anchor="w", pady=(0, 25))
    CardsFrame.pack(fill="x", pady=10)

    DashboardButton.configure(
        fg_color="#E5BD20",
        text_color="#252525"
    )

    ProfileButton.configure(
        fg_color="transparent",
        text_color="#FFFFFF"
    )
    
    CurriculumButton.configure(
    fg_color="transparent",
    text_color="#FFFFFF"
    )
    
# Show Curriculum Page
def show_curriculum_page():

    WelcomeLabel.pack_forget()
    SubtitleLabel.pack_forget()
    CardsFrame.pack_forget()
    ProfileFrame.pack_forget()

    CurriculumFrame.pack(
        fill="both",
        expand=True
    )

    load_curriculum_subjects()

    DashboardButton.configure(
        fg_color="transparent",
        text_color="#FFFFFF"
    )

    ProfileButton.configure(
        fg_color="transparent",
        text_color="#FFFFFF"
    )

    CurriculumButton.configure(
        fg_color="#E5BD20",
        text_color="#252525"
    )


# Show Profile Page
def show_profile_page():

    WelcomeLabel.pack_forget()
    SubtitleLabel.pack_forget()
    CardsFrame.pack_forget()
    CurriculumFrame.pack_forget()

    ProfileFrame.pack(fill="both", expand=True)

    DashboardButton.configure(
        fg_color="transparent",
        text_color="#FFFFFF"
    )

    ProfileButton.configure(
        fg_color="#E5BD20",
        text_color="#252525"
    )
    
    CurriculumButton.configure(
    fg_color="transparent",
    text_color="#FFFFFF"
    )


# Button Commands
DashboardButton.configure(command=show_dashboard_page)
ProfileButton.configure(command=show_profile_page)
CurriculumButton.configure(command=show_curriculum_page)


studentDashboard.mainloop()