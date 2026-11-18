import sys
import os
import customtkinter
import tkinter
from tkinter import messagebox


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from DB_login import connect_db
from BE_Curriculum import get_student_curriculum_grades
from UI_Styles import create_styled_button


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
DashboardButton = create_styled_button(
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

ProfileButton = create_styled_button(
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

EnrollmentButton = create_styled_button(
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

StatusButton = create_styled_button(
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
CurriculumButton = create_styled_button(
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

# Printable Curriculum Checklist Button
PrintCurriculumButton = create_styled_button(
    master=CurriculumFrame,
    text="Print Curriculum Checklist",
    height=36,
    fg_color="#352447",
    hover_color="#49365F",
    text_color="#FFFFFF",
    command=lambda: open_printable_curriculum_window()
)

PrintCurriculumButton.pack(
    anchor="e",
    pady=(0, 8)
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


# Open Printable Curriculum Checklist
def open_printable_curriculum_window():
    subjects = get_student_curriculum_grades(user_id, program)

    if not subjects:
        messagebox.showinfo(
            "Curriculum Checklist",
            "No curriculum subjects found."
        )
        return

    print_window = customtkinter.CTkToplevel(studentDashboard)
    print_window.title("Printable Curriculum Checklist")
    print_window.geometry("1250x780")
    print_window.configure(fg_color="#FFFFFF")
    print_window.transient(studentDashboard)
    print_window.lift()
    print_window.focus_force()

    title = customtkinter.CTkLabel(
        master=print_window,
        text="MPC - CURRICULUM CHECKLIST",
        font=("Arial", 22, "bold"),
        text_color="#000000"
    )
    title.pack(pady=(18, 5))

    student_details = customtkinter.CTkLabel(
        master=print_window,
        text=f"Student Name: {full_name}    Student ID: {student_id}    Program: {program}",
        font=("Arial", 12),
        text_color="#000000"
    )
    student_details.pack(pady=(0, 12))

    printable_frame = customtkinter.CTkScrollableFrame(
        master=print_window,
        fg_color="#FFFFFF",
        corner_radius=0
    )
    printable_frame.pack(fill="both", expand=True, padx=18, pady=5)

    grouped_subjects = {}
    for subject in subjects:
        grouped_subjects.setdefault(subject[4], {}).setdefault(subject[5], []).append(subject)

    headers = [
        "Grade",
        "Subject Title",
        "Code",
        "Units",
        "Prerequisite",
        "Corequisite",
        "Instructor"
    ]
    column_widths = [65, 230, 95, 60, 155, 155, 150]

    for year, semesters in grouped_subjects.items():
        year_label = customtkinter.CTkLabel(
            master=printable_frame,
            text=year,
            font=("Arial", 17, "bold"),
            text_color="#000000"
        )
        year_label.pack(anchor="w", padx=5, pady=(12, 5))

        year_total_units = 0

        for semester, semester_subjects in semesters.items():
            semester_label = customtkinter.CTkLabel(
                master=printable_frame,
                text=semester,
                font=("Arial", 13, "bold"),
                text_color="#000000"
            )
            semester_label.pack(anchor="w", padx=8, pady=(7, 3))

            table_frame = customtkinter.CTkFrame(
                master=printable_frame,
                fg_color="#FFFFFF",
                corner_radius=0
            )
            table_frame.pack(fill="x", padx=5, pady=(0, 5))

            for column, width in enumerate(column_widths):
                table_frame.grid_columnconfigure(column, minsize=width, weight=1)

            for column, header in enumerate(headers):
                customtkinter.CTkLabel(
                    master=table_frame,
                    text=header,
                    font=("Arial", 11, "bold"),
                    text_color="#000000",
                    fg_color="#EDE8F2",
                    wraplength=column_widths[column] - 10,
                    anchor="center",
                    justify="center",
                    border_width=1,
                    border_color="#000000",
                    corner_radius=0
                ).grid(row=0, column=column, sticky="nsew")

            semester_units = sum(subject[3] for subject in semester_subjects)
            year_total_units += semester_units

            for row_index, subject in enumerate(semester_subjects, start=1):
                grade = subject[9] if subject[9] not in (None, "") else "—"
                values = [
                    grade,
                    subject[2],
                    subject[1],
                    subject[3],
                    subject[6] if subject[6] else "",
                    subject[7] if subject[7] else "",
                    ""
                ]

                for column, value in enumerate(values):
                    customtkinter.CTkLabel(
                        master=table_frame,
                        text=str(value),
                        font=("Arial", 10),
                        text_color="#000000",
                        fg_color="#FFFFFF",
                        wraplength=column_widths[column] - 10,
                        anchor="center" if column in (0, 3) else "w",
                        justify="center" if column in (0, 3) else "left",
                        border_width=1,
                        border_color="#000000",
                        corner_radius=0
                    ).grid(row=row_index, column=column, sticky="nsew")

            customtkinter.CTkLabel(
                master=table_frame,
                text=f"TOTAL UNITS: {semester_units}",
                font=("Arial", 10, "bold"),
                text_color="#000000",
                fg_color="#FFFFFF",
                anchor="e",
                border_width=1,
                border_color="#000000",
                corner_radius=0
            ).grid(
                row=len(semester_subjects) + 1,
                column=0,
                columnspan=len(headers),
                sticky="nsew"
            )

        customtkinter.CTkLabel(
            master=printable_frame,
            text=f"TOTAL UNITS FOR {year.upper()}: {year_total_units}",
            font=("Arial", 12, "bold"),
            text_color="#000000"
        ).pack(anchor="e", padx=12, pady=(3, 10))

    close_button = create_styled_button(
        master=print_window,
        text="Close",
        width=110,
        fg_color="#352447",
        hover_color="#49365F",
        command=print_window.destroy
    )
    close_button.pack(pady=(5, 15))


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
