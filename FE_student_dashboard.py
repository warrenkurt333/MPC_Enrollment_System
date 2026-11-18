import sys
import os
import customtkinter
import tkinter


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from DB_login import connect_db
from BE_Curriculum import get_student_curriculum_grades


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

if student_info is None:
    print("Student information not found!")
    sys.exit()

full_name = student_info[0]
email = student_info[1]
student_id = student_info[2]
program = student_info[3]
year_level = student_info[4]

customtkinter.set_appearance_mode("light")
customtkinter.set_default_color_theme("blue")

studentDashboard = customtkinter.CTk()

studentDashboard.title("MPC Enrollment System - Student Portal")
studentDashboard.geometry("1000x600")
studentDashboard.configure(fg_color="#F6F3F8")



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

StudentIDValue = customtkinter.CTkLabel(
    master=StudentIDCard,
    text=student_id,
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

    for widget in CurriculumSubjectsFrame.winfo_children():
        widget.destroy()

    subjects = get_student_curriculum_grades(user_id, program)

    if not subjects:
        customtkinter.CTkLabel(
            master=CurriculumSubjectsFrame,
            text="No curriculum subjects found.",
            font=("Arial", 16),
            text_color="#777777"
        ).pack(pady=20)
        return

    grouped_subjects = {}
    for subject in subjects:
        grouped_subjects.setdefault(subject[4], {}).setdefault(subject[5], []).append(subject)

    for year, semesters in grouped_subjects.items():
        year_frame = customtkinter.CTkFrame(
            master=CurriculumSubjectsFrame,
            fg_color="#FFFFFF",
            corner_radius=10,
            border_width=1,
            border_color="#E5BD20"
        )
        year_frame.pack(fill="x", padx=5, pady=8)

        customtkinter.CTkLabel(
            master=year_frame,
            text=year,
            font=("Arial", 22, "bold"),
            text_color="#352447"
        ).pack(anchor="w", padx=18, pady=(15, 7))

        year_total_units = 0

        for semester, semester_subjects in semesters.items():
            customtkinter.CTkLabel(
                master=year_frame,
                text=semester,
                font=("Arial", 17, "bold"),
                text_color="#8A6D00"
            ).pack(anchor="w", padx=20, pady=(12, 6))

            semester_units = sum(subject[3] for subject in semester_subjects)
            year_total_units += semester_units

            header_frame = customtkinter.CTkFrame(
                master=year_frame,
                fg_color="#EDE8F2",
                corner_radius=6
            )
            header_frame.pack(fill="x", padx=18, pady=(3, 4))
            header_frame.grid_columnconfigure(0, weight=1)
            header_frame.grid_columnconfigure(1, minsize=105)

            customtkinter.CTkLabel(
                master=header_frame,
                text="SUBJECT DETAILS",
                font=("Arial", 12, "bold"),
                text_color="#352447",
                anchor="w"
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=7)

            customtkinter.CTkLabel(
                master=header_frame,
                text="GRADE",
                font=("Arial", 12, "bold"),
                text_color="#352447",
                anchor="center"
            ).grid(row=0, column=1, sticky="ew", padx=5, pady=7)

            for subject in semester_subjects:
                prerequisite = subject[6] if subject[6] else "None"
                corequisite = subject[7] if subject[7] else "None"
                released_grade = subject[9] if subject[9] not in (None, "") else "—"
                subject_text = (
                    f"{subject[1]}  |  {subject[2]}  |  {subject[3]} units\n"
                    f"Prerequisite: {prerequisite}    Corequisite: {corequisite}"
                )

                subject_row = customtkinter.CTkFrame(
                    master=year_frame,
                    fg_color="#F8F6FA",
                    corner_radius=6
                )
                subject_row.pack(fill="x", padx=18, pady=3)
                subject_row.grid_columnconfigure(0, weight=1)
                subject_row.grid_columnconfigure(1, minsize=105)

                customtkinter.CTkLabel(
                    master=subject_row,
                    text=subject_text,
                    font=("Arial", 14),
                    text_color="#352447",
                    justify="left",
                    anchor="w",
                    wraplength=520
                ).grid(row=0, column=0, sticky="ew", padx=10, pady=8)

                customtkinter.CTkLabel(
                    master=subject_row,
                    text=str(released_grade),
                    font=("Arial", 16, "bold"),
                    text_color="#8A6D00" if released_grade != "—" else "#777777",
                    anchor="center"
                ).grid(row=0, column=1, sticky="nsew", padx=5, pady=8)

            customtkinter.CTkLabel(
                master=year_frame,
                text=f"Semester Total: {semester_units} units",
                font=("Arial", 13, "bold"),
                text_color="#555555"
            ).pack(anchor="e", padx=20, pady=(3, 8))

        customtkinter.CTkLabel(
            master=year_frame,
            text=f"TOTAL UNITS FOR {year.upper()}: {year_total_units}",
            font=("Arial", 14, "bold"),
            text_color="#352447"
        ).pack(anchor="e", padx=20, pady=(7, 15))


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
