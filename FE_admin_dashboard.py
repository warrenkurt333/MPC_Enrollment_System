import sys
import os
import re
import subprocess

sys.path.append(
    os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from UI_Styles import (
    create_styled_button, create_sidebar_button,
    apply_app_theme, COLORS, FONTS, maximize_window
)
from BE_Login import validate_password_strength
from FE_ChangePassword import open_change_password_window
from FE_registrar_dashboard import (
    build_previous_grade_queue_page,
    build_eaf_processing_page,
    build_enrollment_control_page,
    build_subject_status_page,
)
from Curriculum_Checklist_PDF import (
    export_curriculum_checklist_pdf, open_curriculum_checklist_preview
)
from EAF_Print import open_eaf_print_preview, export_eaf_pdf
from BE_EnrollmentRequests import (
    get_registrar_enrollment_requests,
    get_enrollment_request_details,
    get_enrollment_request_documents,
    review_enrollment_request,
)

from BE_AddStudent import add_student
from BE_AdminCurriculum import get_admin_programs
from BE_Student import (
    get_all_students,
    search_students,
    update_student,
    delete_student
)
from BE_Dashboard import (
    get_dashboard_counts,
    get_recent_students
)

from BE_PasswordResetRequests import (
    get_password_reset_requests,
    process_password_reset_request,
)
from BE_UserManagement import (
    get_program_chair_accounts,
    reset_program_chair_password,
    get_management_user_role,
    get_staff_programs,
    get_staff_accounts,
    get_staff_accounts_by_role,
    create_staff_account,
    update_staff_account,
    delete_staff_account,
    reset_user_password
)
from BE_RegistrarAssignments import ADMIN_ASSIGNABLE_REGISTRAR_SLOTS
from BE_AccountLifecycle import (
    get_student_lifecycle,
    set_account_status,
    set_student_academic_status,
    ACCOUNT_STATUSES,
    ACADEMIC_STATUSES,
)
from FE_admin_curriculum import build_admin_curriculum_page
from FE_admin_reports import build_admin_reports_page

from tkinter import messagebox
from DB_login import connect_db

import customtkinter
import tkinter

apply_app_theme()

mainDashboard = customtkinter.CTk()


def bring_admin_window_to_front(window, parent):
    """Keep Admin child windows above their owning dashboard/window."""
    window.transient(parent)

    def raise_window():
        try:
            if window.winfo_exists():
                window.lift()
                window.focus_force()
        except tkinter.TclError:
            pass

    # Schedule after Tk has mapped the new window; this is more reliable
    # than calling lift() immediately after constructing CTkToplevel.
    window.after(100, raise_window)


if len(sys.argv) < 2:
    raise SystemExit("Management login session is required.")

try:
    MANAGEMENT_USER_ID = int(sys.argv[1])
except ValueError:
    raise SystemExit("Invalid management login session.")

role_ok, CURRENT_ROLE = get_management_user_role(MANAGEMENT_USER_ID)
if not role_ok:
    raise SystemExit(CURRENT_ROLE)

IS_ADMIN = CURRENT_ROLE == "Admin"

def get_current_user_name(user_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT full_name FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = cursor.fetchone()
        return row[0] if row else CURRENT_ROLE
    finally:
        connection.close()


CURRENT_USER_NAME = get_current_user_name(MANAGEMENT_USER_ID)



mainDashboard.title(f"MPC Enrollment System - {CURRENT_ROLE}")
mainDashboard.geometry("1366x820")
mainDashboard.minsize(1000, 640)
mainDashboard.configure(fg_color=COLORS["background"])

# Sidebar Frame
Sidebar = customtkinter.CTkFrame(
    master=mainDashboard,
    width=250,
    corner_radius=0,
    fg_color=COLORS["sidebar"]
)

Sidebar.pack(
    side="left",
    fill="y"
)
Sidebar.pack_propagate(False)

# Sidebar Title
SidebarTitle = customtkinter.CTkLabel(
    master=Sidebar,
    text="MPC ENROLLMENT\nSYSTEM",
    font=FONTS["heading"],
    text_color=COLORS["gold"],
    justify="center"
)

SidebarTitle.pack(
    pady=30,
    padx=15
)

# Main Content Frame
MainContent = customtkinter.CTkScrollableFrame(
    mainDashboard,
    fg_color=COLORS["background"],
    scrollbar_button_color=COLORS["purple_mid"],
    scrollbar_button_hover_color=COLORS["gold"]
)

MainContent.pack(
    side="right",
    fill="both",
    expand=True,
    padx=14,
    pady=(12, 14)
)


def show_dashboard_page():

    for widget in MainContent.winfo_children():
        widget.destroy()

    PageTitle = customtkinter.CTkLabel(
        MainContent,
        text="Dashboard Overview",
        font=("Segoe UI", 28, "bold"),
        text_color=COLORS["purple"]
    )

    PageTitle.pack(
        anchor="w",
        padx=30,
        pady=(25, 5)
    )

    Subtitle = customtkinter.CTkLabel(
        MainContent,
        text=f"Welcome, {CURRENT_USER_NAME}!",
        font=("Segoe UI", 14),
        text_color="gray"
    )

    Subtitle.pack(
        anchor="w",
        padx=30,
        pady=(0, 20)
    )
    

    
    total_students, total_programs, year_counts = get_dashboard_counts(MANAGEMENT_USER_ID)
    
    
    CardsContainer = customtkinter.CTkFrame(
        MainContent,
        fg_color="transparent"
    )

    CardsContainer.pack(
        anchor="w",
        padx=30,
        pady=10
    )
        
    
    
    # Total Students Card
    StudentsCard = customtkinter.CTkFrame(
        CardsContainer,
        fg_color="#EAE3F2",
        corner_radius=15,
        width=300,
        height=130
    )

    StudentsCard.pack(
        side="left",
        padx=(0, 15),
        pady=10
    )

    StudentsCard.pack_propagate(False)

    StudentsLabel = customtkinter.CTkLabel(
        StudentsCard,
        text="TOTAL STUDENTS",
        font=("Segoe UI", 14, "bold"),
        text_color=COLORS["purple"]
    )

    StudentsLabel.pack(
        anchor="w",
        padx=20,
        pady=(20, 5)
    )

    StudentsCount = customtkinter.CTkLabel(
        StudentsCard,
        text=str(total_students),
        font=("Segoe UI", 32, "bold"),
        text_color=COLORS["purple"]
    )

    StudentsCount.pack(
        anchor="w",
        padx=20
    )
    
    
    ProgramsCard = customtkinter.CTkFrame(
        CardsContainer,
        fg_color="#F7EDC8",
        corner_radius=15,
        width=300,
        height=130
        )

    ProgramsCard.pack(
        side="left",
        padx=15,
        pady=10
    )

    ProgramsCard.pack_propagate(False)

    ProgramsLabel = customtkinter.CTkLabel(
        ProgramsCard,
        text="TOTAL PROGRAMS",
        font=("Segoe UI", 14, "bold"),
        text_color="#755F18"
    )

    ProgramsLabel.pack(
        anchor="w",
        padx=20,
        pady=(20, 5)
    )

    ProgramsCount = customtkinter.CTkLabel(
        ProgramsCard,
        text=str(total_programs),
        font=("Segoe UI", 32, "bold"),
        text_color="#755F18"
    )

    ProgramsCount.pack(
        anchor="w",
        padx=20
    )
    
    # Students by Year Level
    YearLevelFrame = customtkinter.CTkFrame(
        MainContent,
        fg_color="white",
        corner_radius=15
    )

    YearLevelFrame.pack(
        fill="x",
        padx=30,
        pady=20
    )

    YearLevelTitle = customtkinter.CTkLabel(
        YearLevelFrame,
        text="STUDENTS BY YEAR LEVEL",
        font=("Segoe UI", 18, "bold"),
        text_color=COLORS["purple"]
    )

    YearLevelTitle.pack(
        anchor="w",
        padx=20,
        pady=(15, 10)
    )
        
    year_levels = [
        "1st year",
        "2nd year",
        "3rd year",
        "4th year",
        "irregular",
        "transferee"
    ]
        
    for year in year_levels:

        count = year_counts.get(year, 0)

        YearLabel = customtkinter.CTkLabel(
            YearLevelFrame,
            text=f"{year}: {count} Students",
            font=("Segoe UI", 14),
            text_color=COLORS["purple"]
        )

        YearLabel.pack(
            anchor="w",
            padx=25,
            pady=5
        )
        
     # Recent Registered Students
    recent_students = get_recent_students(MANAGEMENT_USER_ID)

    RecentFrame = customtkinter.CTkFrame(
        MainContent,
        fg_color="white",
        corner_radius=15
    )

    RecentFrame.pack(
        fill="x",
        padx=30,
        pady=10
    )

    RecentTitle = customtkinter.CTkLabel(
        RecentFrame,
        text="RECENT REGISTERED STUDENTS",
        font=("Segoe UI", 18, "bold"),
        text_color=COLORS["purple"]
    )

    RecentTitle.pack(
        anchor="w",
        padx=20,
        pady=(15, 10)
    )
    
    # Table Headers
    HeaderFrame = customtkinter.CTkFrame(
        RecentFrame,
        fg_color=COLORS["background"]
    )

    HeaderFrame.pack(
        fill="x",
        padx=15,
        pady=5
    )

    headers = ["Student ID", "Full Name", "Program", "Year Level"]

    for header in headers:
        HeaderLabel = customtkinter.CTkLabel(
            HeaderFrame,
            text=header,
            font=("Segoe UI", 13, "bold"),
            text_color=COLORS["purple"],
            width=150
        )

        HeaderLabel.pack(
            side="left",
            padx=5,
            pady=10,
            expand=True
        )
        
    # Display Recent Students
    if not recent_students:

        EmptyLabel = customtkinter.CTkLabel(
            RecentFrame,
            text="No registered students yet.",
            font=("Segoe UI", 13),
            text_color="gray"
        )

        EmptyLabel.pack(
            pady=20
        )

    else:
        for student in recent_students:

            StudentRow = customtkinter.CTkFrame(
                RecentFrame,
                fg_color="white"
            )

            StudentRow.pack(
                fill="x",
                padx=15,
                pady=2
            )

            student_data = [
                student[0],
                student[1],
                student[2],
                student[3]
            ]

            for data in student_data:
                StudentLabel = customtkinter.CTkLabel(
                    StudentRow,
                    text=str(data),
                    text_color=COLORS["purple"],
                    width=150
                )

                StudentLabel.pack(
                    side="left",
                    padx=5,
                    pady=10,
                    expand=True
                )
        


def show_student_lifecycle_page():
    """Admin page for login access and academic lifecycle status."""
    if not IS_ADMIN:
        messagebox.showerror("Access Denied", "Only Admin can manage student lifecycle.")
        return
    for widget in MainContent.winfo_children():
        widget.destroy()

    customtkinter.CTkLabel(
        MainContent, text="STUDENT ACCOUNT & ACADEMIC LIFECYCLE",
        font=("Segoe UI", 25, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", padx=30, pady=(25, 5))
    customtkinter.CTkLabel(
        MainContent,
        text="Manage login access separately from academic standing. Graduated and transferred records remain in the database.",
        font=("Segoe UI", 13), text_color=COLORS["muted"], wraplength=950
    ).pack(anchor="w", padx=30, pady=(0, 14))

    search_row = customtkinter.CTkFrame(MainContent, fg_color="transparent")
    search_row.pack(fill="x", padx=30, pady=(0, 10))
    search_entry = customtkinter.CTkEntry(
        search_row, width=360, height=36,
        placeholder_text="Search student ID, name, or email"
    )
    search_entry.pack(side="left", padx=(0, 8))
    results = customtkinter.CTkFrame(
        MainContent, fg_color="#FFFFFF"
    )
    results.pack(fill="both", expand=True, padx=25, pady=(0, 20))

    def refresh():
        for child in results.winfo_children():
            child.destroy()
        ok, rows = get_student_lifecycle(
            MANAGEMENT_USER_ID, search_entry.get()
        )
        if not ok:
            customtkinter.CTkLabel(
                results, text=str(rows), text_color="#B00020"
            ).pack(anchor="w", padx=12, pady=12)
            return
        if not rows:
            customtkinter.CTkLabel(
                results, text="No student records found.",
                text_color=COLORS["muted"]
            ).pack(anchor="w", padx=12, pady=16)
            return
        for row in rows:
            (target_user_id, target_student_id, name, email,
             account_status, academic_status, program_code, year) = row
            card = customtkinter.CTkFrame(
                results, fg_color=COLORS["surface_alt"], corner_radius=10
            )
            card.pack(fill="x", padx=8, pady=6)
            customtkinter.CTkLabel(
                card,
                text=f"{name} • {target_student_id} • {program_code} / {year}\n{email}",
                font=("Segoe UI", 13, "bold"), text_color=COLORS["purple"],
                justify="left", anchor="w"
            ).pack(anchor="w", padx=14, pady=(12, 8))
            controls = customtkinter.CTkFrame(card, fg_color="transparent")
            controls.pack(fill="x", padx=10, pady=(0, 12))
            account_menu = customtkinter.CTkOptionMenu(
                controls, values=list(ACCOUNT_STATUSES),
                width=150, height=34
            )
            account_menu.set(account_status)
            account_menu.pack(side="left", padx=4)
            academic_menu = customtkinter.CTkOptionMenu(
                controls, values=list(ACADEMIC_STATUSES),
                width=190, height=34
            )
            academic_menu.set(academic_status)
            academic_menu.pack(side="left", padx=4)

            def save_account(uid=target_user_id, menu=account_menu):
                saved, message = set_account_status(
                    MANAGEMENT_USER_ID, uid, menu.get()
                )
                if not saved:
                    messagebox.showerror("Account Status", str(message), parent=mainDashboard)
                    return
                messagebox.showinfo("Account Status", str(message), parent=mainDashboard)
                refresh()

            def save_academic(uid=target_user_id, menu=academic_menu):
                saved, message = set_student_academic_status(
                    MANAGEMENT_USER_ID, uid, menu.get()
                )
                if not saved:
                    messagebox.showerror("Academic Status", str(message), parent=mainDashboard)
                    return
                messagebox.showinfo("Academic Status", str(message), parent=mainDashboard)
                refresh()

            create_styled_button(
                controls, text="SAVE ACCOUNT", width=130, height=34,
                fg_color=COLORS["purple"], hover_color="#59436F",
                command=save_account
            ).pack(side="left", padx=4)
            create_styled_button(
                controls, text="SAVE ACADEMIC", width=140, height=34,
                fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
                text_color="#252525", command=save_academic
            ).pack(side="left", padx=4)

    create_styled_button(
        search_row, text="SEARCH", width=100, height=36,
        fg_color=COLORS["purple"], hover_color="#59436F",
        command=refresh
    ).pack(side="left", padx=4)
    create_styled_button(
        search_row, text="REFRESH", width=100, height=36,
        fg_color=COLORS["muted"], hover_color="#626262",
        command=refresh
    ).pack(side="left", padx=4)
    refresh()


def show_students_page():

    for widget in MainContent.winfo_children():
        widget.destroy()

    PageTitle = customtkinter.CTkLabel(
        master=MainContent,
        text="Student Management",
        font=("Segoe UI", 26, "bold"),
        text_color=COLORS["purple"]
    )

    PageTitle.pack(
        anchor="w",
        padx=30,
        pady=(30, 10)
    )

    Subtitle = customtkinter.CTkLabel(
        master=MainContent,
        text="Create and manage student accounts",
        font=("Segoe UI", 14),
        text_color="gray"
    )

    Subtitle.pack(
        anchor="w",
        padx=30,
        pady=(0, 20)
    )
    

    def open_create_student_window():

        CreateWindow = customtkinter.CTkToplevel(mainDashboard)
        bring_admin_window_to_front(CreateWindow, mainDashboard)
        CreateWindow.title("Create Student Account")
        CreateWindow.geometry("520x720")
        CreateWindow.minsize(500, 650)
        CreateWindow.configure(fg_color=COLORS["background"])
        CreateWindow.transient(mainDashboard)
        CreateWindow.grab_set()

        CreateScrollFrame = customtkinter.CTkScrollableFrame(
            CreateWindow, fg_color=COLORS["background"]
        )
        CreateScrollFrame.pack(fill="both", expand=True, padx=12, pady=12)

        customtkinter.CTkLabel(
            CreateScrollFrame, text="Create Student Account",
            font=("Segoe UI", 23, "bold"), text_color=COLORS["purple"]
        ).pack(pady=(18, 4))
        customtkinter.CTkLabel(
            CreateScrollFrame,
            text="Enter the student's information and temporary login credentials.",
            font=("Segoe UI", 12), text_color=COLORS["muted"],
            wraplength=430
        ).pack(pady=(0, 16))

        def add_field_label(text):
            customtkinter.CTkLabel(
                CreateScrollFrame, text=text,
                font=("Segoe UI", 12, "bold"), text_color=COLORS["purple"]
            ).pack(anchor="w", padx=45, pady=(8, 3))

        add_field_label("STUDENT ID")
        student_id_validator = CreateWindow.register(
            lambda value: value == "" or value.isdigit()
        )
        StudentIDEntry = customtkinter.CTkEntry(
            CreateScrollFrame, placeholder_text="Enter numeric student ID",
            width=410, height=40, validate="key",
            validatecommand=(student_id_validator, "%P")
        )
        StudentIDEntry.pack(pady=(0, 3))

        add_field_label("FULL NAME")
        FullNameEntry = customtkinter.CTkEntry(
            CreateScrollFrame, placeholder_text="Enter full name",
            width=410, height=40
        )
        FullNameEntry.pack(pady=(0, 3))

        add_field_label("SCHOOL EMAIL")
        EmailEntry = customtkinter.CTkEntry(
            CreateScrollFrame, placeholder_text="name@example.com",
            width=410, height=40
        )
        EmailEntry.pack(pady=(0, 3))

        add_field_label("PROGRAM")
        programs_ok, available_programs = get_admin_programs(MANAGEMENT_USER_ID)
        if not programs_ok or not available_programs:
            messagebox.showerror(
                "Unable to Load Programs",
                str(available_programs) if not programs_ok else "Create a program before adding student accounts.",
                parent=CreateWindow,
            )
            CreateWindow.destroy()
            return
        program_options = {
            f"{row[1]} — {row[2]}": row[1]
            for row in available_programs
        }
        ProgramMenu = customtkinter.CTkOptionMenu(
            CreateScrollFrame,
            values=list(program_options),
            width=410, height=40
        )
        ProgramMenu.pack(pady=(0, 3))
        ProgramMenu.set(next(iter(program_options)))

        add_field_label("YEAR LEVEL")
        YearLevelMenu = customtkinter.CTkOptionMenu(
            CreateScrollFrame,
            values=["1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"],
            width=410, height=40
        )
        YearLevelMenu.pack(pady=(0, 3))
        YearLevelMenu.set("1st Year")

        add_field_label("TEMPORARY PASSWORD")
        PasswordEntry = customtkinter.CTkEntry(
            CreateScrollFrame,
            placeholder_text="At least 8 characters",
            show="*", width=410, height=40
        )
        PasswordEntry.pack(pady=(0, 3))

        def toggle_student_create_password():
            show_value = "" if PasswordEntry.cget("show") == "*" else "*"
            PasswordEntry.configure(show=show_value)
            PasswordVisibilityButton.configure(
                text="HIDE PASSWORD" if show_value == "" else "SHOW PASSWORD"
            )

        PasswordVisibilityButton = create_styled_button(
            CreateScrollFrame, text="SHOW PASSWORD", height=28,
            fg_color="transparent", hover_color="#EEEAF2",
            text_color=COLORS["purple"], command=toggle_student_create_password
        )
        PasswordVisibilityButton.pack(anchor="e", padx=50, pady=(2, 4))

        error_label = customtkinter.CTkLabel(
            CreateScrollFrame, text="", font=("Segoe UI", 11),
            text_color="#C0392B", wraplength=420
        )
        error_label.pack(pady=(8, 0))

        def handle_add_student():
            student_id = StudentIDEntry.get().strip()
            full_name = FullNameEntry.get().strip()
            email = EmailEntry.get().strip()
            password = PasswordEntry.get()

            if not all([student_id, full_name, email, password]):
                error_label.configure(text="Please complete all required fields.")
                return
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                error_label.configure(text="Please enter a valid school email address.")
                EmailEntry.focus_set()
                return
            password_ok, password_message = validate_password_strength(password)
            if not password_ok:
                error_label.configure(text=password_message)
                PasswordEntry.focus_set()
                return

            success, message = add_student(
                MANAGEMENT_USER_ID, student_id, full_name, email,
                program_options.get(ProgramMenu.get(), ""), YearLevelMenu.get(), password
            )
            if success:
                messagebox.showinfo("Success", message, parent=CreateWindow)
                CreateWindow.destroy()
                display_student_list()
            else:
                error_label.configure(text=message)

        AddStudentButton = create_styled_button(
            CreateScrollFrame, text="CREATE STUDENT ACCOUNT",
            width=410, height=44, fg_color=COLORS["purple"],
            hover_color=COLORS["purple"], text_color="white",
            font=("Segoe UI", 14, "bold"), command=handle_add_student
        )
        AddStudentButton.pack(pady=(14, 20))
        CreateWindow.after(120, StudentIDEntry.focus_set)

    CreateStudentButton = create_styled_button(
        MainContent,
        text="+ Create Student Account",
        width=220,
        height=40,
        fg_color=COLORS["purple"],
        hover_color=COLORS["purple"],
        text_color="white",
        command=open_create_student_window
    )

    CreateStudentButton.pack(
        anchor="e",
        padx=30,
        pady=10
    )

   
    
    
            
   
    
    # STUDENT LIST SECTION

    StudentListFrame = customtkinter.CTkFrame(
        MainContent,
        fg_color="white",
        corner_radius=10
    )

    StudentListFrame.pack(
        fill="both",
        expand=True,
        padx=30,
        pady=15
    )

    StudentListTitle = customtkinter.CTkLabel(
        StudentListFrame,
        text="Registered Students",
        font=("Segoe UI", 20, "bold"),
        text_color=COLORS["purple"]
    )

    StudentListTitle.pack(
        anchor="w",
        padx=20,
        pady=15
    )
    
    SearchEntry = customtkinter.CTkEntry(
        StudentListFrame,
        placeholder_text="Search by Student ID or Name...",
        width=300,
        height=35
    )

    SearchEntry.pack(
        anchor="w",
        padx=20,
        pady=5
    )

    customtkinter.CTkLabel(
        StudentListFrame,
        text="Showing the 20 most recently registered students. Use search to find other students.",
        font=("Segoe UI", 11),
        text_color="gray"
    ).pack(anchor="w", padx=20, pady=(0, 5))
    
    SearchEntry.bind(
        "<KeyRelease>",
        lambda event: display_student_list()
    )
    
    StudentTableFrame = customtkinter.CTkFrame(
        StudentListFrame,
        fg_color="transparent"
    )

    StudentTableFrame.pack(
        fill="both",
        expand=True,
        padx=15,
        pady=10
    )
    



    def show_student_details(student):

        DetailsWindow = customtkinter.CTkToplevel(mainDashboard)
        bring_admin_window_to_front(DetailsWindow, mainDashboard)

        DetailsWindow.title("Student Details")
        DetailsWindow.geometry("450x400")
        DetailsWindow.configure(fg_color=COLORS["background"])
        DetailsWindow.transient(mainDashboard)

        DetailsScrollFrame = customtkinter.CTkScrollableFrame(
            DetailsWindow,
            fg_color=COLORS["background"]
        )

        DetailsScrollFrame.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        Title = customtkinter.CTkLabel(
            DetailsScrollFrame,
            text="Student Information",
            font=("Segoe UI", 22, "bold"),
            text_color=COLORS["purple"]
        )

        Title.pack(pady=20)

        details = [
            ("Student ID", student[1]),
            ("Full Name", student[2]),
            ("Email", student[3]),
            ("Program", student[4]),
            ("Year Level", student[5])
        ]

        # Student Information
        for label_text, value in details:

            row = customtkinter.CTkFrame(
                DetailsScrollFrame,
                fg_color="white",
                corner_radius=8
            )

            row.pack(fill="x", padx=25, pady=5)

            label = customtkinter.CTkLabel(
                row,
                text=f"{label_text}: {value}",
                font=("Segoe UI", 13),
                text_color=COLORS["purple"]
            )

            label.pack(
                anchor="w",
                padx=15,
                pady=10
            )

        # Edit Button
        EditButton = create_styled_button(
            DetailsScrollFrame,
            text="Edit Student",
            fg_color=COLORS["purple"],
            hover_color=COLORS["purple"],
            text_color="white",
            command=lambda: open_edit_student(student)
        )

        EditButton.pack(pady=20)

        # Delete Function
        def confirm_delete():

            confirm = messagebox.askyesno(
                "Confirm Delete",
                "Are you sure you want to delete this student?"
            )

            if confirm:

                success, message = delete_student(MANAGEMENT_USER_ID, student[0])

                if success:
                    messagebox.showinfo("Success", message)

                    DetailsWindow.destroy()
                    display_student_list()

                else:
                    messagebox.showerror("Error", message)

        # Delete Button
        DeleteButton = create_styled_button(
            DetailsScrollFrame,
            text="Delete Student",
            fg_color="#C0392B",
            hover_color="#922B21",
            text_color="white",
            command=confirm_delete
        )

        DeleteButton.pack(pady=10)

            

    def open_edit_student(student):

        EditWindow = customtkinter.CTkToplevel(mainDashboard)
        bring_admin_window_to_front(EditWindow, mainDashboard)

        EditWindow.title("Edit Student")
        EditWindow.geometry("450x500")
        EditWindow.configure(fg_color=COLORS["background"])
        
        EditScrollFrame = customtkinter.CTkScrollableFrame(
            EditWindow,
            fg_color=COLORS["background"]
        )

        EditScrollFrame.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Edit Student Information",
            font=("Segoe UI", 22, "bold"),
            text_color=COLORS["purple"]
        ).pack(pady=20)

        # Full Name
        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Full Name",
            text_color=COLORS["purple"]
        ).pack()

        EditName = customtkinter.CTkEntry(
            EditScrollFrame,
            width=300
        )
        EditName.pack(pady=5)
        EditName.insert(0, student[2])

        # Email
        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Email",
            text_color=COLORS["purple"]
        ).pack()

        EditEmail = customtkinter.CTkEntry(
            EditScrollFrame,
            width=300
        )
        EditEmail.pack(pady=5)
        EditEmail.insert(0, student[3])

        # Program
        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Program",
            text_color=COLORS["purple"]
        ).pack()

        EditProgram = customtkinter.CTkOptionMenu(
            EditScrollFrame,
            values=["BSCpE", "BSECE"],
            width=300
        )
        EditProgram.pack(pady=5)
        stored_program = str(student[4]).strip().upper().replace(" ", "")
        EditProgram.set("BSECE" if stored_program in ("ECE", "BSECE") else "BSCpE")

        # Year Level / Classification
        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Year Level / Classification",
            text_color=COLORS["purple"]
        ).pack()

        EditYearLevel = customtkinter.CTkOptionMenu(
            EditScrollFrame,
            values=[
                "1st Year",
                "2nd Year",
                "3rd Year",
                "4th Year",
                "Irregular"
            ],
            width=300
        )
        EditYearLevel.pack(pady=5)
        stored_year = str(student[5]).strip().lower()
        year_aliases = {
            "1st year": "1st Year",
            "first year": "1st Year",
            "2nd year": "2nd Year",
            "second year": "2nd Year",
            "3rd year": "3rd Year",
            "third year": "3rd Year",
            "4th year": "4th Year",
            "fourth year": "4th Year",
            "irregular": "Irregular",
            "transferee": "Irregular"
        }
        EditYearLevel.set(year_aliases.get(stored_year, "1st Year"))   

        def save_changes():

            user_id = student[0]

            success, message = update_student(
                MANAGEMENT_USER_ID,
                user_id,
                EditName.get(),
                EditEmail.get(),
                EditProgram.get(),
                EditYearLevel.get()
            )

            if success:
                messagebox.showinfo("Success", message)

                EditWindow.destroy()
                display_student_list()

            else:
                messagebox.showerror("Error", message)
                
        SaveButton = create_styled_button(
            EditScrollFrame,
            text="Save Changes",
            fg_color=COLORS["gold"],
            hover_color="#C9A51A",
            text_color=COLORS["purple"],
            font=("Segoe UI", 13, "bold"),
            command=save_changes
        )

        SaveButton.pack(pady=(18, 8))

        ResetPasswordButton = create_styled_button(
            EditScrollFrame,
            text="RESET PASSWORD",
            fg_color="#B7791F",
            hover_color="#946116",
            text_color="white",
            command=lambda: open_admin_password_reset(
                student[0], student[2], "Student", EditWindow
            )
        )
        ResetPasswordButton.pack(pady=(4, 18))
    
    
    def display_student_list():

        # Clear previous records
        for widget in StudentTableFrame.winfo_children():
            widget.destroy()

        keyword = SearchEntry.get().strip()

        if keyword:
            students = search_students(MANAGEMENT_USER_ID, keyword)
        else:
            students = get_all_students(MANAGEMENT_USER_ID)

        headers = [
            "Student ID",
            "Full Name",
            "Email",
            "Program",
            "Year Level"
        ]

        # Column Headers
        for column, header in enumerate(headers):

            label = customtkinter.CTkLabel(
                StudentTableFrame,
                text=header,
                font=("Segoe UI", 12, "bold"),
                text_color="white",
                fg_color=COLORS["purple"],
                corner_radius=5
            )

            label.grid(
                row=0,
                column=column,
                padx=5,
                pady=5,
                sticky="ew"
            )

        # Student Records
        for row, student in enumerate(students, start=1):

            values = [
                student[1],
                student[2],
                student[3],
                student[4],
                student[5]
            ]

            for column, value in enumerate(values):

                label = customtkinter.CTkLabel(
                    StudentTableFrame,
                    text=str(value),
                    text_color=COLORS["purple"],
                    font=("Segoe UI", 11)
                )
                
                label.bind(
                    "<Button-1>",
                    lambda event, selected_student=student:
                        show_student_details(selected_student)
                )

                label.grid(
                    row=row,
                    column=column,
                    padx=5,
                    pady=8,
                    sticky="ew"
                )

        # Equal column width
        for column in range(5):
            StudentTableFrame.grid_columnconfigure(
                column,
                weight=1
            )

    display_student_list()





def open_program_chair_password_reset():
    success, chairs = get_program_chair_accounts(MANAGEMENT_USER_ID)

    if not success:
        messagebox.showerror("Access Denied", chairs)
        return

    if not chairs:
        messagebox.showinfo(
            "No Program Chairs",
            "There are no Program Chair accounts to reset."
        )
        return

    ResetWindow = customtkinter.CTkToplevel(mainDashboard)
    bring_admin_window_to_front(ResetWindow, mainDashboard)
    ResetWindow.title("Reset Program Chair Password")
    ResetWindow.geometry("480x430")
    ResetWindow.configure(fg_color=COLORS["background"])
    ResetWindow.transient(mainDashboard)
    ResetWindow.grab_set()

    ResetFrame = customtkinter.CTkFrame(
        ResetWindow,
        fg_color="white",
        corner_radius=15
    )
    ResetFrame.pack(fill="both", expand=True, padx=20, pady=20)

    customtkinter.CTkLabel(
        ResetFrame,
        text="Reset Program Chair Password",
        font=("Segoe UI", 21, "bold"),
        text_color=COLORS["purple"]
    ).pack(pady=(25, 10))

    customtkinter.CTkLabel(
        ResetFrame,
        text="Select the account",
        text_color=COLORS["purple"]
    ).pack(pady=(10, 5))

    chair_options = {
        f"{chair[1]} | {chair[2]} | {chair[3]}": chair[0]
        for chair in chairs
    }

    ChairMenu = customtkinter.CTkOptionMenu(
        ResetFrame,
        values=list(chair_options.keys()),
        width=350,
        fg_color=COLORS["purple"],
        button_color=COLORS["purple"]
    )
    ChairMenu.pack(pady=8)

    customtkinter.CTkLabel(
        ResetFrame,
        text="New Password (at least 8 characters)",
        text_color=COLORS["purple"]
    ).pack(pady=(15, 5))

    NewPasswordEntry = customtkinter.CTkEntry(
        ResetFrame,
        width=350,
        show="*",
        placeholder_text="Enter new password"
    )
    NewPasswordEntry.pack(pady=5)

    ConfirmPasswordEntry = customtkinter.CTkEntry(
        ResetFrame,
        width=350,
        show="*",
        placeholder_text="Confirm new password"
    )
    ConfirmPasswordEntry.pack(pady=5)

    def toggle_chair_reset_visibility():
        show_value = "" if NewPasswordEntry.cget("show") == "*" else "*"
        NewPasswordEntry.configure(show=show_value)
        ConfirmPasswordEntry.configure(show=show_value)
        reset_visibility_button.configure(
            text="HIDE PASSWORD" if show_value == "" else "SHOW PASSWORD"
        )

    reset_visibility_button = create_styled_button(
        ResetFrame, text="SHOW PASSWORD", height=28,
        fg_color="transparent", hover_color="#EEEAF2",
        text_color=COLORS["purple"], command=toggle_chair_reset_visibility
    )
    reset_visibility_button.pack(anchor="e", padx=65, pady=(2, 4))

    def save_password_reset():
        new_password = NewPasswordEntry.get()
        confirm_password = ConfirmPasswordEntry.get()

        password_ok, password_message = validate_password_strength(new_password)
        if not password_ok:
            messagebox.showerror(
                "Invalid Password", password_message, parent=ResetWindow
            )
            return

        if new_password != confirm_password:
            messagebox.showerror(
                "Password Mismatch",
                "The passwords do not match.",
                parent=ResetWindow
            )
            return

        chair_user_id = chair_options[ChairMenu.get()]
        success, message = reset_program_chair_password(
            MANAGEMENT_USER_ID,
            chair_user_id,
            new_password
        )

        if success:
            messagebox.showinfo("Success", message, parent=ResetWindow)
            ResetWindow.destroy()
        else:
            messagebox.showerror("Reset Failed", message, parent=ResetWindow)

    create_styled_button(
        ResetFrame,
        text="RESET PASSWORD",
        width=220,
        height=40,
        fg_color=COLORS["gold"],
        hover_color=COLORS["gold_hover"],
        text_color="#252525",
        command=save_password_reset
    ).pack(pady=20)



def open_admin_password_reset(target_user_id, target_name, target_role, parent):
    """Show a one-time Admin reset form; never retrieve or display stored passwords."""
    reset_window = customtkinter.CTkToplevel(parent)
    bring_admin_window_to_front(reset_window, parent)
    reset_window.title(f"Reset {target_role} Password")
    reset_window.geometry("480x390")
    reset_window.configure(fg_color=COLORS["background"])
    reset_window.transient(parent)
    reset_window.grab_set()

    frame = customtkinter.CTkFrame(
        reset_window, fg_color="white", corner_radius=14
    )
    frame.pack(fill="both", expand=True, padx=20, pady=20)

    customtkinter.CTkLabel(
        frame, text=f"RESET {target_role.upper()} PASSWORD",
        font=("Segoe UI", 20, "bold"), text_color=COLORS["purple"]
    ).pack(pady=(20, 6))
    customtkinter.CTkLabel(
        frame, text=f"{target_name} | User ID: {target_user_id}",
        font=("Segoe UI", 12), text_color="#666666"
    ).pack(pady=(0, 12))

    password_entry = customtkinter.CTkEntry(
        frame, width=360, height=40, show="*",
        placeholder_text="New temporary password"
    )
    password_entry.pack(pady=6)
    confirm_entry = customtkinter.CTkEntry(
        frame, width=360, height=40, show="*",
        placeholder_text="Confirm new password"
    )
    confirm_entry.pack(pady=6)

    def toggle_visibility():
        show_value = "" if password_entry.cget("show") == "*" else "*"
        password_entry.configure(show=show_value)
        confirm_entry.configure(show=show_value)
        visibility_button.configure(
            text="HIDE PASSWORD" if show_value == "" else "SHOW PASSWORD"
        )

    visibility_button = create_styled_button(
        frame, text="SHOW PASSWORD", height=30,
        fg_color="transparent", hover_color="#EEEAF2",
        text_color=COLORS["purple"], command=toggle_visibility
    )
    visibility_button.pack(anchor="e", padx=55, pady=(2, 8))

    status = customtkinter.CTkLabel(
        frame, text="", font=("Segoe UI", 11),
        text_color="#C0392B", wraplength=360
    )
    status.pack(pady=4)

    def save_reset():
        password = password_entry.get()
        confirmation = confirm_entry.get()
        password_ok, password_message = validate_password_strength(password)
        if not password_ok:
            status.configure(text=password_message)
            password_entry.focus_set()
            return
        if password != confirmation:
            status.configure(text="Passwords do not match.")
            confirm_entry.focus_set()
            return
        if not messagebox.askyesno(
            "Confirm Password Reset",
            f"Reset the password for {target_name}? The user must complete account setup on next login.",
            parent=reset_window
        ):
            return
        ok, result = reset_user_password(
            MANAGEMENT_USER_ID, target_user_id, password
        )
        if ok:
            messagebox.showinfo("Password Reset", result, parent=reset_window)
            reset_window.destroy()
        else:
            status.configure(text=str(result))

    create_styled_button(
        frame, text="RESET PASSWORD", width=220, height=40,
        fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
        text_color="#252525", command=save_reset
    ).pack(pady=(8, 18))
    password_entry.focus_set()


def show_staff_accounts_page(staff_role):
    """Admin-only CRUD page dedicated to one staff role."""
    if not IS_ADMIN:
        messagebox.showerror("Access Denied", "Only Admin can manage staff accounts.")
        return
    if staff_role not in ("Registrar", "Program Chair"):
        return

    for widget in MainContent.winfo_children():
        widget.destroy()

    role_title = f"{staff_role} Account Management"
    customtkinter.CTkLabel(
        MainContent, text=role_title,
        font=("Segoe UI", 27, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", padx=30, pady=(28, 8))

    customtkinter.CTkLabel(
        MainContent,
        text=f"Create, view, update, and delete {staff_role.lower()} accounts.",
        font=("Segoe UI", 14), text_color="gray"
    ).pack(anchor="w", padx=30, pady=(0, 18))

    create_button = create_styled_button(
        MainContent, text=f"+ Create {staff_role} Account",
        width=250, height=42, fg_color=COLORS["purple"],
        hover_color=COLORS["purple"], text_color="white",
        font=("Segoe UI", 13, "bold"),
        command=lambda: open_account_form()
    )
    create_button.pack(anchor="e", padx=30, pady=(0, 12))

    list_frame = customtkinter.CTkFrame(
        MainContent, fg_color="white", corner_radius=14
    )
    list_frame.pack(fill="both", expand=True, padx=30, pady=12)

    customtkinter.CTkLabel(
        list_frame, text=f"REGISTERED {staff_role.upper()} ACCOUNTS",
        font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", padx=20, pady=(18, 10))

    account_rows = customtkinter.CTkFrame(list_frame, fg_color="transparent")
    account_rows.pack(fill="both", expand=True, padx=15, pady=(0, 15))

    def open_staff_details(account):
        user_id, full_name, email, program_code, registrar_slot = account
        details_window = customtkinter.CTkToplevel(mainDashboard)
        bring_admin_window_to_front(details_window, mainDashboard)
        details_window.title(f"{staff_role} Details")
        details_window.geometry("470x390")
        details_window.configure(fg_color=COLORS["background"])
        details_window.transient(mainDashboard)

        details_frame = customtkinter.CTkFrame(
            details_window, fg_color="white", corner_radius=12
        )
        details_frame.pack(fill="both", expand=True, padx=18, pady=18)

        customtkinter.CTkLabel(
            details_frame, text=f"{staff_role.upper()} ACCOUNT DETAILS",
            font=("Segoe UI", 20, "bold"), text_color=COLORS["purple"]
        ).pack(anchor="w", padx=20, pady=(20, 14))

        detail_values = [
            ("User ID", user_id),
            ("Full Name", full_name),
            ("Email Address", email),
            ("Assigned Program", program_code or "Unassigned"),
        ]
        if staff_role == "Registrar":
            detail_values.append(("Assigned Slot", registrar_slot or "Unassigned"))

        for label_text, value in detail_values:
            row = customtkinter.CTkFrame(
                details_frame, fg_color=COLORS["background"], corner_radius=7
            )
            row.pack(fill="x", padx=18, pady=4)
            customtkinter.CTkLabel(
                row, text=f"{label_text}: {value}",
                font=("Segoe UI", 12), text_color=COLORS["purple"],
                anchor="w", justify="left", wraplength=360
            ).pack(anchor="w", padx=12, pady=9)

        create_styled_button(
            details_frame, text="EDIT ACCOUNT", height=38,
            fg_color=COLORS["purple"], hover_color=COLORS["purple"],
            command=lambda: (
                details_window.destroy(),
                open_account_form(account)
            )
        ).pack(pady=(14, 18))

    def refresh_account_list():
        for child in account_rows.winfo_children():
            child.destroy()

        ok, accounts = get_staff_accounts_by_role(
            MANAGEMENT_USER_ID, staff_role
        )
        if not ok:
            customtkinter.CTkLabel(
                account_rows, text=accounts, text_color="#C0392B"
            ).pack(anchor="w", padx=10, pady=10)
            return

        headers = ["User ID", "Full Name", "Email", "Assigned Program"]
        if staff_role == "Registrar":
            headers.append("Assigned Slot")
        headers.append("Actions")

        for col, heading in enumerate(headers):
            customtkinter.CTkLabel(
                account_rows, text=heading,
                font=("Segoe UI", 12, "bold"), text_color="white",
                fg_color=COLORS["purple"], corner_radius=5
            ).grid(row=0, column=col, sticky="ew", padx=3, pady=4)

        if not accounts:
            customtkinter.CTkLabel(
                account_rows, text=f"No {staff_role} accounts found.",
                text_color="gray", font=("Segoe UI", 13)
            ).grid(row=1, column=0, columnspan=len(headers), pady=20)
            return

        for row_index, account in enumerate(accounts, start=1):
            user_id, full_name, email, program_code, registrar_slot = account
            values = [user_id, full_name, email, program_code or "—"]
            if staff_role == "Registrar":
                values.append(registrar_slot or "Unassigned")

            for col, value in enumerate(values):
                customtkinter.CTkLabel(
                    account_rows, text=str(value),
                    font=("Segoe UI", 12), text_color=COLORS["purple"],
                    anchor="w"
                ).grid(row=row_index, column=col, sticky="ew", padx=5, pady=7)

            action_col = len(values)
            actions = customtkinter.CTkFrame(
                account_rows, fg_color="transparent"
            )
            actions.grid(row=row_index, column=action_col, padx=5, pady=4)

            create_styled_button(
                actions, text="VIEW", width=65, height=30,
                fg_color="#59436F", hover_color=COLORS["purple"],
                text_color="white",
                command=lambda item=account: open_staff_details(item)
            ).pack(side="left", padx=3)

            create_styled_button(
                actions, text="EDIT", width=70, height=30,
                fg_color=COLORS["purple"], hover_color=COLORS["purple"],
                text_color="white",
                command=lambda item=account: open_account_form(item)
            ).pack(side="left", padx=3)

            create_styled_button(
                actions,
                text="DEACTIVATE",
                width=95,
                height=30,
                fg_color="#C0392B", hover_color="#922B21",
                text_color="white",
                command=lambda uid=user_id, name=full_name:
                    confirm_delete_account(uid, name)
            ).pack(side="left", padx=3)

        for col in range(len(headers)):
            account_rows.grid_columnconfigure(col, weight=1)

    def open_account_form(account=None):
        is_edit = account is not None
        form_title = "Update" if is_edit else "Create"
        form_window = customtkinter.CTkToplevel(mainDashboard)
        bring_admin_window_to_front(form_window, mainDashboard)
        form_window.title(f"{form_title} {staff_role} Account")
        form_window.geometry("520x650")
        form_window.minsize(500, 560)
        form_window.configure(fg_color=COLORS["background"])
        form_window.transient(mainDashboard)
        form_window.grab_set()

        form = customtkinter.CTkScrollableFrame(
            form_window, fg_color=COLORS["background"]
        )
        form.pack(fill="both", expand=True, padx=12, pady=12)

        customtkinter.CTkLabel(
            form, text=f"{form_title} {staff_role} Account",
            font=("Segoe UI", 23, "bold"), text_color=COLORS["purple"]
        ).pack(pady=(18, 4))
        customtkinter.CTkLabel(
            form,
            text=("Update staff information." if is_edit else
                  "Enter staff information and temporary login credentials."),
            font=("Segoe UI", 12), text_color=COLORS["muted"],
            wraplength=430
        ).pack(pady=(0, 16))

        def add_staff_label(text):
            customtkinter.CTkLabel(
                form, text=text, font=("Segoe UI", 12, "bold"),
                text_color=COLORS["purple"]
            ).pack(anchor="w", padx=45, pady=(8, 3))

        add_staff_label("FULL NAME")
        name_entry = customtkinter.CTkEntry(
            form, placeholder_text="Enter full name", width=410, height=40
        )
        name_entry.pack(pady=(0, 3))

        add_staff_label("SCHOOL EMAIL")
        email_entry = customtkinter.CTkEntry(
            form, placeholder_text="name@example.com", width=410, height=40
        )
        email_entry.pack(pady=(0, 3))

        if is_edit:
            name_entry.insert(0, account[1])
            email_entry.insert(0, account[2])

        password_entry = None
        if not is_edit:
            add_staff_label("TEMPORARY PASSWORD")
            password_entry = customtkinter.CTkEntry(
                form, placeholder_text="At least 8 characters",
                show="*", width=410, height=40
            )
            password_entry.pack(pady=(0, 3))

            def toggle_staff_create_password():
                show_value = "" if password_entry.cget("show") == "*" else "*"
                password_entry.configure(show=show_value)
                password_visibility_button.configure(
                    text="HIDE PASSWORD" if show_value == "" else "SHOW PASSWORD"
                )

            password_visibility_button = create_styled_button(
                form, text="SHOW PASSWORD", height=28,
                fg_color="transparent", hover_color="#EEEAF2",
                text_color=COLORS["purple"], command=toggle_staff_create_password
            )
            password_visibility_button.pack(anchor="e", padx=50, pady=(2, 4))

        program_menu = None
        program_options = {}
        if staff_role in ("Registrar", "Program Chair"):
            programs_ok, programs = get_staff_programs(MANAGEMENT_USER_ID)
            if not programs_ok:
                messagebox.showerror(
                    "Unable to Load Programs", programs, parent=form_window
                )
                form_window.destroy()
                return
            program_options = {
                f"{code} — {name}": code for code, name in programs
            }
            add_staff_label("ASSIGNED PROGRAM")
            program_values = list(program_options.keys())
            if staff_role == "Registrar":
                program_values = ["Select a program"] + program_values
            program_menu = customtkinter.CTkOptionMenu(
                form,
                values=program_values or ["No programs available"],
                width=410, height=40
            )
            program_menu.pack(pady=(0, 3))
            if program_options:
                if staff_role == "Registrar":
                    selected_label = next(
                        (label for label, code in program_options.items()
                         if is_edit and code == account[3]),
                        "Select a program"
                    )
                else:
                    selected_label = next(
                        (label for label, code in program_options.items()
                         if is_edit and code == account[3]),
                        next(iter(program_options))
                    )
                program_menu.set(selected_label)
            else:
                program_menu.set("No programs available")

        registrar_slot_menu = None
        slot_options = {}
        if staff_role == "Registrar":
            slot_options = {slot: slot for slot in ADMIN_ASSIGNABLE_REGISTRAR_SLOTS}
            add_staff_label("ASSIGNED SLOT")
            registrar_slot_menu = customtkinter.CTkOptionMenu(
                form, values=["Select a slot"] + list(slot_options.keys()),
                width=410, height=40
            )
            registrar_slot_menu.pack(pady=(0, 3))
            selected_slot = (
                account[4] if is_edit and account[4] in slot_options
                else "Select a slot"
            )
            registrar_slot_menu.set(selected_slot)

        error_label = customtkinter.CTkLabel(
            form, text="", font=("Segoe UI", 11),
            text_color="#C0392B", wraplength=420
        )
        error_label.pack(pady=(8, 0))

        def save_account():
            full_name = name_entry.get().strip()
            email = email_entry.get().strip()
            password = password_entry.get() if password_entry is not None else None
            selected_program = (
                program_options.get(program_menu.get())
                if program_menu is not None else None
            )
            selected_slot = (
                slot_options.get(registrar_slot_menu.get())
                if registrar_slot_menu is not None else None
            )

            if not full_name or not email or (not is_edit and not password):
                error_label.configure(text="Please complete all required fields.")
                return
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                error_label.configure(text="Please enter a valid school email address.")
                email_entry.focus_set()
                return
            if not is_edit:
                password_ok, password_message = validate_password_strength(password)
                if not password_ok:
                    error_label.configure(text=password_message)
                    password_entry.focus_set()
                    return
            if staff_role in ("Registrar", "Program Chair") and not selected_program:
                error_label.configure(text="Please select an available program.")
                return
            if staff_role == "Registrar" and not selected_slot:
                error_label.configure(text="Please select exactly one Registrar slot.")
                return

            if is_edit:
                confirmed = messagebox.askyesno(
                    "Confirm Update",
                    f"Save changes to this {staff_role} account?",
                    parent=form_window
                )
                if not confirmed:
                    return
                ok, result = update_staff_account(
                    MANAGEMENT_USER_ID, account[0], staff_role,
                    full_name, email, selected_program, selected_slot
                )
            else:
                ok, result = create_staff_account(
                    MANAGEMENT_USER_ID, full_name, email,
                    password, staff_role, selected_program, selected_slot
                )

            if ok:
                messagebox.showinfo("Success", result, parent=form_window)
                form_window.destroy()
                refresh_account_list()
            else:
                error_label.configure(text=result)

        create_styled_button(
            form, text="SAVE CHANGES" if is_edit else f"CREATE {staff_role.upper()} ACCOUNT",
            width=410, height=44, fg_color=COLORS["purple"],
            hover_color=COLORS["purple"], text_color="white",
            font=("Segoe UI", 13, "bold"), command=save_account
        ).pack(pady=(14, 8))

        if is_edit:
            create_styled_button(
                form, text="RESET PASSWORD", width=410, height=40,
                fg_color="#B7791F", hover_color="#946116",
                text_color="white",
                command=lambda: open_admin_password_reset(
                    account[0], account[1], staff_role, form_window
                )
            ).pack(pady=(4, 18))

        form_window.after(120, name_entry.focus_set)

    def confirm_delete_account(user_id, full_name):
        dialog_message = (
            f"Deactivate this {staff_role} account? This frees its assigned "
            "program/slot while preserving historical enrollment and grade records. "
            "The account will no longer be able to sign in.\n\n"
            f"Name: {full_name}\nUser ID: {user_id}"
        )
        if not messagebox.askyesno("Confirm Deactivation", dialog_message):
            return
        ok, result = delete_staff_account(
            MANAGEMENT_USER_ID, user_id, staff_role
        )
        if ok:
            messagebox.showinfo("Deactivated", result)
            refresh_account_list()
        else:
            messagebox.showerror("Unable to Deactivate", result)
    refresh_account_list()



def show_password_reset_inbox_page():
    """Admin-only inbox for user password reset requests."""
    for widget in MainContent.winfo_children():
        widget.destroy()

    customtkinter.CTkLabel(
        MainContent, text="PASSWORD RESET INBOX",
        font=("Segoe UI", 27, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", padx=28, pady=(24, 5))
    customtkinter.CTkLabel(
        MainContent,
        text="Review reset requests. Set a temporary password, then send it to the registered school email through Gmail.",
        font=("Segoe UI", 13), text_color=COLORS["muted"],
        wraplength=1000, justify="left"
    ).pack(anchor="w", padx=28, pady=(0, 16))

    list_frame = customtkinter.CTkScrollableFrame(
        MainContent, fg_color="#FFFFFF", corner_radius=10
    )
    list_frame.pack(fill="both", expand=True, padx=24, pady=(0, 18))

    def refresh_requests():
        for child in list_frame.winfo_children():
            child.destroy()
        ok, requests = get_password_reset_requests(MANAGEMENT_USER_ID)
        if not ok:
            customtkinter.CTkLabel(
                list_frame, text=str(requests), text_color="#B00020"
            ).pack(anchor="w", padx=14, pady=14)
            return
        if not requests:
            customtkinter.CTkLabel(
                list_frame, text="No pending password reset requests.",
                font=("Segoe UI", 14), text_color=COLORS["muted"]
            ).pack(anchor="w", padx=14, pady=18)
            return

        for request in requests:
            request_id, target_id, full_name, email, role, requested_at, status = request
            card = customtkinter.CTkFrame(
                list_frame, fg_color=COLORS["surface_alt"], corner_radius=10
            )
            card.pack(fill="x", padx=10, pady=7)
            details = customtkinter.CTkLabel(
                card,
                text=(
                    f"{full_name} ({role})\n"
                    f"{email}\n"
                    f"Requested: {requested_at}  •  Request #{request_id}"
                ),
                font=("Segoe UI", 13), text_color=COLORS["purple"],
                justify="left", anchor="w"
            )
            details.pack(side="left", fill="x", expand=True, padx=14, pady=12)

            def open_reset_form(req_id=request_id, name=full_name, address=email):
                dialog = customtkinter.CTkToplevel(mainDashboard)
                dialog.title("Reset User Password")
                dialog.geometry("460x350")
                dialog.resizable(False, False)
                dialog.transient(mainDashboard)
                dialog.grab_set()
                customtkinter.CTkLabel(
                    dialog, text="SET TEMPORARY PASSWORD",
                    font=("Segoe UI", 19, "bold"),
                    text_color=COLORS["purple"]
                ).pack(anchor="w", padx=24, pady=(22, 8))
                customtkinter.CTkLabel(
                    dialog, text=f"User: {name}\nSend the temporary password to: {address}",
                    font=("Segoe UI", 12), text_color=COLORS["muted"],
                    justify="left", anchor="w", wraplength=400
                ).pack(anchor="w", padx=24, pady=(0, 12))
                password_entry = customtkinter.CTkEntry(
                    dialog, placeholder_text="Temporary password",
                    show="*", width=400, height=40
                )
                password_entry.pack(padx=24, pady=6)
                confirm_entry = customtkinter.CTkEntry(
                    dialog, placeholder_text="Confirm temporary password",
                    show="*", width=400, height=40
                )
                confirm_entry.pack(padx=24, pady=6)
                error_label = customtkinter.CTkLabel(
                    dialog, text="", text_color="#B00020",
                    font=("Segoe UI", 11), wraplength=400
                )
                error_label.pack(padx=20, pady=4)

                def apply_reset():
                    temporary_password = password_entry.get()
                    if temporary_password != confirm_entry.get():
                        error_label.configure(text="Passwords do not match.")
                        return
                    saved, result = process_password_reset_request(
                        MANAGEMENT_USER_ID, req_id, temporary_password
                    )
                    if not saved:
                        error_label.configure(text=str(result))
                        return
                    messagebox.showinfo(
                        "Password Reset Complete",
                        str(result) + f"\n\nRegistered email: {address}"
                        + f"\nTemporary password to send through Gmail: {temporary_password}",
                        parent=dialog
                    )
                    dialog.destroy()
                    refresh_requests()

                create_styled_button(
                    dialog, text="RESET PASSWORD", width=400, height=42,
                    fg_color=COLORS["purple"], hover_color="#59436F",
                    text_color="white", command=apply_reset
                ).pack(padx=24, pady=(10, 20))

            create_styled_button(
                card, text="RESET PASSWORD", width=145, height=38,
                fg_color=COLORS["purple"], hover_color="#59436F",
                text_color="white", command=open_reset_form
            ).pack(side="right", padx=14, pady=12)

    refresh_button = create_styled_button(
        MainContent, text="REFRESH INBOX", width=150, height=36,
        fg_color=COLORS["purple"], hover_color="#59436F",
        text_color="white", command=refresh_requests
    )
    refresh_button.pack(anchor="e", padx=28, pady=(0, 10))
    refresh_requests()


def show_enrollment_requests_page():
    """Allow the assigned Registrar to review student-submitted enrollment requests."""
    for widget in MainContent.winfo_children():
        widget.destroy()

    customtkinter.CTkLabel(
        MainContent, text="ENROLLMENT REQUESTS",
        font=("Segoe UI", 27, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", padx=28, pady=(24, 5))
    customtkinter.CTkLabel(
        MainContent,
        text="Review previous subjects and verify the instructor information submitted by students.",
        font=("Segoe UI", 14), text_color=COLORS["muted"]
    ).pack(anchor="w", padx=28, pady=(0, 16))

    controls = customtkinter.CTkFrame(MainContent, fg_color="transparent")
    controls.pack(fill="x", padx=28, pady=(0, 12))
    status_filter = customtkinter.CTkOptionMenu(
        controls,
        values=[
            "All", "Pending Verification", "For Correction",
            "Pending Grades", "Rejected"
        ],
        width=240, height=38,
        fg_color=COLORS["purple"], button_color="#59436F"
    )
    status_filter.pack(side="left")
    status_filter.set("Pending Verification")

    refresh_button = create_styled_button(
        controls, text="REFRESH REQUESTS", width=170, height=38,
        fg_color=COLORS["purple"], hover_color="#59436F",
        command=lambda: refresh_requests()
    )
    refresh_button.pack(side="right")

    page_state = {"value": 1}
    page_size = 10
    pagination = customtkinter.CTkFrame(MainContent, fg_color="transparent")
    pagination.pack(fill="x", padx=28, pady=(0, 8))
    page_info = customtkinter.CTkLabel(
        pagination, text="Page 1 of 1 | 0 requests",
        font=("Segoe UI", 12), text_color="#666666"
    )
    page_info.pack(side="left")

    previous_page_button = create_styled_button(
        pagination, text="PREVIOUS", width=105, height=32,
        fg_color="#59436F", hover_color=COLORS["purple"],
        command=lambda: change_request_page(-1)
    )
    previous_page_button.pack(side="right", padx=(6, 0))
    next_page_button = create_styled_button(
        pagination, text="NEXT", width=105, height=32,
        fg_color="#59436F", hover_color=COLORS["purple"],
        command=lambda: change_request_page(1)
    )
    next_page_button.pack(side="right")

    request_list = customtkinter.CTkFrame(
        MainContent, fg_color="#FFFFFF", corner_radius=12
    )
    request_list.pack(fill="both", expand=True, padx=28, pady=(0, 24))

    def open_request_review(request_id):
        ok, data = get_enrollment_request_details(
            MANAGEMENT_USER_ID, request_id
        )
        if not ok:
            messagebox.showerror("Unable to Load Request", str(data))
            return

        request = data["request"]
        review_window = customtkinter.CTkToplevel(mainDashboard)
        bring_admin_window_to_front(review_window, mainDashboard)
        review_window.title(f"Review Enrollment Request #{request_id}")
        review_window.geometry("850x650")
        review_window.minsize(700, 520)
        review_window.transient(mainDashboard)
        review_window.lift()
        review_window.focus_force()

        customtkinter.CTkLabel(
            review_window,
            text=f"{request[2]} ({request[1]})",
            font=("Segoe UI", 21, "bold"), text_color=COLORS["purple"]
        ).pack(anchor="w", padx=22, pady=(18, 4))
        customtkinter.CTkLabel(
            review_window,
            text=f"{request[3]} | {request[6]} - {request[7]} | Status: {request[4]}",
            font=("Segoe UI", 13), text_color="#666666"
        ).pack(anchor="w", padx=22, pady=(0, 12))


        document_actions = customtkinter.CTkFrame(
            review_window, fg_color="transparent"
        )
        document_actions.pack(fill="x", padx=20, pady=(0, 6))

        def load_request_documents():
            ok, documents = get_enrollment_request_documents(
                MANAGEMENT_USER_ID, request_id
            )
            if not ok:
                messagebox.showerror(
                    "Unable to Load Student Documents", str(documents),
                    parent=review_window
                )
                return None
            return documents

        def view_request_curriculum():
            documents = load_request_documents()
            if documents is None:
                return
            student = documents["student"]
            open_curriculum_checklist_preview(
                documents["curriculum"],
                student["full_name"],
                student["student_id"],
                student["program"],
                documents["enrolled_date"]
            )

        def view_request_eaf():
            documents = load_request_documents()
            if documents is None:
                return
            if not documents["eaf"]:
                messagebox.showinfo(
                    "EAF Not Available",
                    "There is no released EAF for this enrollment request yet.",
                    parent=review_window
                )
                return
            eaf_window = customtkinter.CTkToplevel(review_window)
            bring_admin_window_to_front(eaf_window, review_window)
            eaf_window.title("Student EAF / Registration Form")
            eaf_window.geometry("460x210")
            eaf_window.transient(review_window)
            customtkinter.CTkLabel(
                eaf_window, text="Student EAF / Registration Form",
                font=("Segoe UI", 17, "bold"), text_color=COLORS["purple"]
            ).pack(anchor="w", padx=18, pady=(18, 8))
            customtkinter.CTkLabel(
                eaf_window,
                text=f"EAF: {documents['eaf']['eaf_number']}\n"
                     f"Status: {documents['eaf']['enrollment'][11]}",
                font=("Segoe UI", 12), text_color="#555555", justify="left"
            ).pack(anchor="w", padx=18, pady=4)
            actions = customtkinter.CTkFrame(eaf_window, fg_color="transparent")
            actions.pack(fill="x", padx=14, pady=14)
            create_styled_button(
                actions, text="OPEN / PRINT EAF", height=38,
                fg_color="#59436F", hover_color=COLORS["purple"],
                command=lambda: open_eaf_print_preview(documents["eaf"])
            ).pack(side="left", padx=4)
            create_styled_button(
                actions, text="SAVE EAF AS PDF", height=38,
                fg_color=COLORS["purple"], hover_color="#59436F",
                command=lambda: export_eaf_pdf(documents["eaf"], eaf_window)
            ).pack(side="left", padx=4)

        create_styled_button(
            document_actions, text="VIEW CURRICULUM CHECKLIST",
            height=36, fg_color=COLORS["purple"], hover_color="#59436F",
            command=view_request_curriculum
        ).pack(side="left", padx=(0, 8))
        create_styled_button(
            document_actions, text="VIEW EAF / EXPORT PDF",
            height=36, fg_color="#B68A12", hover_color="#96710F",
            text_color="#FFFFFF", command=view_request_eaf
        ).pack(side="left")

        subject_frame = customtkinter.CTkScrollableFrame(
            review_window, fg_color=COLORS["background"], height=340
        )
        subject_frame.pack(fill="both", expand=True, padx=20, pady=8)
        if not data["subjects"]:
            customtkinter.CTkLabel(
                subject_frame, text="No previous subjects submitted.",
                font=("Segoe UI", 13), text_color=COLORS["muted"]
            ).pack(pady=16)
        for subject in data["subjects"]:
            claimed = subject[4] or "Not provided"
            recorded = subject[5] or "No instructor record"
            school_year = subject[6] or "Not provided"
            semester = subject[7] or "Not provided"
            card = customtkinter.CTkFrame(
                subject_frame, fg_color="#FFFFFF", corner_radius=8
            )
            card.pack(fill="x", padx=6, pady=5)
            customtkinter.CTkLabel(
                card,
                text=f"{subject[2]} - {subject[3]}",
                font=("Segoe UI", 14, "bold"), text_color=COLORS["purple"],
                anchor="w"
            ).pack(anchor="w", padx=12, pady=(9, 4))
            verification_text = (
                f"Student-reported term: {school_year} / {semester}\n"
                f"Student-reported instructor: {claimed}"
            )
            if subject[1] is not None:
                match = claimed.strip().casefold() == recorded.strip().casefold()
                verification_text += (
                    f"\nRecorded previous instructor: {recorded}"
                    f"\nName comparison: {'MATCH' if match else 'PLEASE VERIFY'}"
                )
            else:
                verification_text += (
                    "\nManual academic-history verification is required."
                )
            customtkinter.CTkLabel(
                card, text=verification_text, font=("Segoe UI", 12),
                text_color="#555555", justify="left", anchor="w"
            ).pack(anchor="w", padx=12, pady=(0, 9))

        notes_entry = customtkinter.CTkEntry(
            review_window,
            placeholder_text="Registrar notes (required for correction or rejection)",
            height=38
        )
        notes_entry.pack(fill="x", padx=22, pady=(8, 10))

        def apply_review(decision):
            notes = notes_entry.get().strip()
            if decision in ("For Correction", "Rejected") and not notes:
                messagebox.showwarning(
                    "Notes Required",
                    "Please enter a reason or instructions for the student.",
                    parent=review_window
                )
                return
            confirm = messagebox.askyesno(
                "Confirm Review",
                f"Mark this request as {decision}?",
                parent=review_window
            )
            if not confirm:
                return
            success, message = review_enrollment_request(
                MANAGEMENT_USER_ID, request_id, decision, notes
            )
            if not success:
                messagebox.showerror("Review Failed", str(message), parent=review_window)
                return
            messagebox.showinfo("Review Saved", str(message), parent=review_window)
            review_window.destroy()
            refresh_requests()

        actions = customtkinter.CTkFrame(review_window, fg_color="transparent")
        actions.pack(fill="x", padx=20, pady=(0, 16))
        if request[4] in ("Pending Verification", "For Correction"):
            for decision, color in (
                ("Pending Grades", "#287A45"),
                ("For Correction", "#B7791F"),
                ("Rejected", "#9B3030")
            ):
                create_styled_button(
                    actions, text=decision.upper(), height=38,
                    fg_color=color, hover_color=color,
                    command=lambda value=decision: apply_review(value)
                ).pack(side="left", padx=5)
        else:
            customtkinter.CTkLabel(
                actions,
                text="This request has already been reviewed and is read-only.",
                font=("Segoe UI", 13), text_color=COLORS["muted"]
            ).pack(anchor="w", padx=5, pady=8)

    def change_request_page(direction):
        page_state["value"] = max(1, page_state["value"] + direction)
        refresh_requests()

    def refresh_requests(*_args):
        for widget in request_list.winfo_children():
            widget.destroy()
        ok, result = get_registrar_enrollment_requests(
            MANAGEMENT_USER_ID, status_filter.get(),
            page=page_state["value"], page_size=page_size
        )
        if not ok:
            page_info.configure(text="Unable to load requests")
            previous_page_button.configure(state="disabled")
            next_page_button.configure(state="disabled")
            customtkinter.CTkLabel(
                request_list, text=str(result),
                font=("Segoe UI", 13), text_color="#B00020"
            ).pack(pady=18)
            return

        rows = result["rows"]
        total = result["total"]
        total_pages = max(1, (total + page_size - 1) // page_size)
        if page_state["value"] > total_pages:
            page_state["value"] = total_pages
            return refresh_requests()

        page_info.configure(
            text=f"Page {page_state['value']} of {total_pages} | {total} requests"
        )
        previous_page_button.configure(
            state="normal" if page_state["value"] > 1 else "disabled"
        )
        next_page_button.configure(
            state="normal" if page_state["value"] < total_pages else "disabled"
        )

        if not rows:
            customtkinter.CTkLabel(
                request_list, text="No enrollment requests found.",
                font=("Segoe UI", 14), text_color=COLORS["muted"]
            ).pack(pady=24)
            return
        for row in rows:
            card = customtkinter.CTkFrame(
                request_list, fg_color=COLORS["background"], corner_radius=10
            )
            card.pack(fill="x", padx=10, pady=7)
            details = (
                f"{row[3]} | {row[2]}\n"
                f"{row[4]} - {row[5]} | {row[6]}\n"
                f"{row[7]} - {row[8]} | {row[9]} | Submitted: {row[10]}"
            )
            customtkinter.CTkLabel(
                card, text=details, font=("Segoe UI", 13),
                text_color=COLORS["purple"], justify="left", anchor="w"
            ).pack(side="left", fill="x", expand=True, padx=14, pady=12)
            create_styled_button(
                card, text="REVIEW", width=110, height=38,
                fg_color=COLORS["purple"], hover_color="#59436F",
                command=lambda rid=row[0]: open_request_review(rid)
            ).pack(side="right", padx=12, pady=10)

    status_filter.configure(
        command=lambda *_args: (page_state.update(value=1), refresh_requests())
    )

    def refresh_requests_if_visible():
        """Refresh the queue only while this page still exists."""
        try:
            if not request_list.winfo_exists():
                return
            refresh_requests()
            schedule_request_refresh()
        except tkinter.TclError:
            # The user navigated away or closed the application.
            return

    def schedule_request_refresh():
        """Keep an open Registrar queue current without requiring navigation."""
        try:
            if request_list.winfo_exists():
                mainDashboard.after(30000, refresh_requests_if_visible)
        except tkinter.TclError:
            return

    refresh_requests()
    schedule_request_refresh()


def show_previous_grade_queue_page():
    """Display the previous academic grades queue inside the shared dashboard."""
    build_previous_grade_queue_page(MainContent, MANAGEMENT_USER_ID)


def show_eaf_processing_page():
    """Display EAF assessment and release in the shared dashboard."""
    build_eaf_processing_page(MainContent, MANAGEMENT_USER_ID)

def show_enrollment_control_page():
    """Display enrollment period controls for Admin users."""
    build_enrollment_control_page(MainContent, MANAGEMENT_USER_ID)


def show_curriculum_management_page():
    """Display Admin-only curriculum management."""
    if not IS_ADMIN:
        messagebox.showerror("Access Denied", "Only Admin can manage the curriculum.")
        return
    build_admin_curriculum_page(MainContent, MANAGEMENT_USER_ID)


def show_reports_page():
    """Display Admin-only enrollment and student reports."""
    if not IS_ADMIN:
        messagebox.showerror("Access Denied", "Only Admin can view reports.")
        return
    build_admin_reports_page(MainContent, MANAGEMENT_USER_ID)



# Navigation Buttons
sidebar_navigation = []

DashboardButton = create_sidebar_button(
    master=Sidebar,
    active=True,
    nav_registry=sidebar_navigation,
    text="Dashboard",
    font=("Segoe UI", 14),
    height=40,
    corner_radius=8,
    fg_color=COLORS["gold"],
    hover_color=COLORS["gold_hover"],
    text_color="#252525",
    command=show_dashboard_page
)

DashboardButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


StudentsButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Students",
    font=("Segoe UI", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=show_students_page
)


StudentsButton.pack(
    padx=15,
    pady=8,
    fill="x"
)

if IS_ADMIN:
    PasswordResetInboxButton = create_sidebar_button(
        master=Sidebar, nav_registry=sidebar_navigation,
        text="Inbox - Password Resets", font=("Segoe UI", 13),
        height=40, corner_radius=8, fg_color="transparent",
        hover_color=COLORS["sidebar_hover"], text_color="white",
        command=show_password_reset_inbox_page
    )
    PasswordResetInboxButton.pack(padx=15, pady=8, fill="x")

if IS_ADMIN:
    StudentLifecycleButton = create_sidebar_button(
        master=Sidebar,
    nav_registry=sidebar_navigation,
        text="Student Lifecycle",
        font=("Segoe UI", 13),
        height=40,
        corner_radius=8,
        fg_color="transparent",
        hover_color=COLORS["sidebar_hover"],
        text_color="white",
        command=show_student_lifecycle_page
    )
    StudentLifecycleButton.pack(padx=15, pady=8, fill="x")


EnrollmentButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Enrollment Requests",
    font=("Segoe UI", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=show_enrollment_requests_page
)

EnrollmentButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


ProgramsButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Programs",
    font=("Segoe UI", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white"
)

ProgramsButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


ReportsButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Reports",
    font=("Segoe UI", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=show_reports_page
)

ReportsButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


PasswordResetButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Reset Chair Password",
    font=("Segoe UI", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=open_program_chair_password_reset
)

PasswordResetButton.pack(
    padx=15,
    pady=8,
    fill="x"
)

RegistrarAccountsButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Registrar Accounts",
    font=("Segoe UI", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=lambda: show_staff_accounts_page("Registrar")
)
RegistrarAccountsButton.pack(padx=15, pady=8, fill="x")

ProgramChairAccountsButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Program Chair Accounts",
    font=("Segoe UI", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=lambda: show_staff_accounts_page("Program Chair")
)
ProgramChairAccountsButton.pack(padx=15, pady=8, fill="x")

PreviousGradesQueueButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="Previous Grades Queue",
    font=("Segoe UI", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=show_previous_grade_queue_page
)
PreviousGradesQueueButton.pack(padx=15, pady=8, fill="x")

EAFProcessingButton = create_sidebar_button(
    master=Sidebar,
    nav_registry=sidebar_navigation,
    text="EAF Processing",
    font=("Segoe UI", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=show_eaf_processing_page
)
EAFProcessingButton.pack(padx=15, pady=8, fill="x")

if IS_ADMIN:
    EnrollmentControlButton = create_sidebar_button(
        master=Sidebar,
    nav_registry=sidebar_navigation, text="Enrollment Control", font=("Segoe UI", 13),
        height=40, corner_radius=8, fg_color="transparent",
        hover_color=COLORS["sidebar_hover"], text_color="white",
        command=show_enrollment_control_page
    )
    EnrollmentControlButton.pack(padx=15, pady=8, fill="x")



SidebarFooter = customtkinter.CTkFrame(
    master=Sidebar, fg_color="transparent"
)
SidebarFooter.pack(side="bottom", fill="x", padx=10, pady=12)

ChangePasswordButton = create_styled_button(
    master=SidebarFooter,
    text="Change Password",
    font=("Segoe UI", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="white",
    command=lambda: open_change_password_window(
        mainDashboard, MANAGEMENT_USER_ID
    )
)
ChangePasswordButton.pack(fill="x", padx=5, pady=(0, 6))

LogoutButton = create_styled_button(
    master=SidebarFooter,
    text="Logout",
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color=COLORS["white"]
)

def logout_user():
    global MANAGEMENT_USER_ID, CURRENT_ROLE, CURRENT_USER_NAME

    confirm = messagebox.askyesno(
        "Confirm Logout",
        "Are you sure you want to log out?",
        parent=mainDashboard
    )
    if not confirm:
        return

    # Clear the active in-memory dashboard session before returning to Login.
    MANAGEMENT_USER_ID = None
    CURRENT_ROLE = None
    CURRENT_USER_NAME = None

    login_path = os.path.join(os.path.dirname(__file__), "FE_Login.py")
    mainDashboard.destroy()
    subprocess.Popen([sys.executable, login_path])


LogoutButton.configure(command=logout_user)
LogoutButton.pack(fill="x", padx=5, pady=(0, 2))

# Rebuild the visible navigation in a deliberate role-specific order.
# This only changes presentation order; the existing permissions and callbacks
# remain in place.
if IS_ADMIN:
    visible_navigation = [
        DashboardButton,
        PasswordResetInboxButton,
        StudentsButton,
        StudentLifecycleButton,
        RegistrarAccountsButton,
        ProgramChairAccountsButton,
        ReportsButton,
        EnrollmentControlButton,
    ]
    hidden_navigation = [
        EnrollmentButton,
        ProgramsButton,
        PasswordResetButton,
        PreviousGradesQueueButton,
        EAFProcessingButton,
    ]
else:
    visible_navigation = [
        DashboardButton,
        EnrollmentButton,
        PreviousGradesQueueButton,
        EAFProcessingButton,
    ]
    hidden_navigation = [
        StudentsButton,
        StudentLifecycleButton if "StudentLifecycleButton" in globals() else None,
        ProgramsButton,
        ReportsButton,
        PasswordResetButton,
        RegistrarAccountsButton,
        ProgramChairAccountsButton,
        EnrollmentControlButton if "EnrollmentControlButton" in globals() else None,
    ]

for nav_button in hidden_navigation:
    if nav_button is not None:
        nav_button.pack_forget()

for nav_button in visible_navigation:
    nav_button.pack_forget()

for nav_button in visible_navigation:
    nav_button.pack(padx=15, pady=6, fill="x")


show_dashboard_page()

maximize_window(mainDashboard)
mainDashboard.mainloop()
