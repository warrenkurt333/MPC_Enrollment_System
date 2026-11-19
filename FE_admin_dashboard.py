import sys
import os

sys.path.append(
    os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from UI_Styles import create_styled_button
from FE_registrar_dashboard import build_grade_management_page

from BE_AddStudent import add_student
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

from BE_UserManagement import (
    get_program_chair_accounts,
    reset_program_chair_password,
    get_management_user_role,
    get_staff_programs,
    get_staff_accounts,
    create_staff_account
)

from tkinter import messagebox

import customtkinter
import tkinter

customtkinter.set_appearance_mode("light")
customtkinter.set_default_color_theme("blue")

mainDashboard = customtkinter.CTk()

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



mainDashboard.title(f"MPC Enrollment System - {CURRENT_ROLE}")
mainDashboard.geometry("1600x900")
mainDashboard.minsize(1450, 780)
mainDashboard.configure(fg_color="#402D5A")

# Sidebar Frame
Sidebar = customtkinter.CTkFrame(
    master=mainDashboard,
    width=230,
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
    text="MPC ENROLLMENT",
    font=("Arial", 20, "bold"),
    text_color="#E5BD20"
)

SidebarTitle.pack(
    pady=30,
    padx=15
)

# Main Content Frame
MainContent = customtkinter.CTkScrollableFrame(
    mainDashboard,
    fg_color="#F6F3F8",
    scrollbar_button_color="#402D5A",
    scrollbar_button_hover_color="#E5BD20"
)

MainContent.pack(
    side="right",
    fill="both",
    expand=True
)


def show_dashboard_page():

    for widget in MainContent.winfo_children():
        widget.destroy()

    PageTitle = customtkinter.CTkLabel(
        MainContent,
        text="Dashboard Overview",
        font=("Arial", 28, "bold"),
        text_color="#402D5A"
    )

    PageTitle.pack(
        anchor="w",
        padx=30,
        pady=(25, 5)
    )

    Subtitle = customtkinter.CTkLabel(
        MainContent,
        text="Welcome to MPC Enrollment System",
        font=("Arial", 14),
        text_color="gray"
    )

    Subtitle.pack(
        anchor="w",
        padx=30,
        pady=(0, 20)
    )
    

    
    total_students, total_programs, year_counts = get_dashboard_counts()
    
    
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
        font=("Arial", 14, "bold"),
        text_color="#402D5A"
    )

    StudentsLabel.pack(
        anchor="w",
        padx=20,
        pady=(20, 5)
    )

    StudentsCount = customtkinter.CTkLabel(
        StudentsCard,
        text=str(total_students),
        font=("Arial", 32, "bold"),
        text_color="#402D5A"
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
        font=("Arial", 14, "bold"),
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
        font=("Arial", 32, "bold"),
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
        font=("Arial", 18, "bold"),
        text_color="#402D5A"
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
        "irregular"
    ]
        
    for year in year_levels:

        count = year_counts.get(year, 0)

        YearLabel = customtkinter.CTkLabel(
            YearLevelFrame,
            text=f"{year}: {count} Students",
            font=("Arial", 14),
            text_color="#402D5A"
        )

        YearLabel.pack(
            anchor="w",
            padx=25,
            pady=5
        )
        
     # Recent Registered Students
    recent_students = get_recent_students()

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
        font=("Arial", 18, "bold"),
        text_color="#402D5A"
    )

    RecentTitle.pack(
        anchor="w",
        padx=20,
        pady=(15, 10)
    )
    
    # Table Headers
    HeaderFrame = customtkinter.CTkFrame(
        RecentFrame,
        fg_color="#F6F3F8"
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
            font=("Arial", 13, "bold"),
            text_color="#402D5A",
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
            font=("Arial", 13),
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
                    text_color="#352447",
                    width=150
                )

                StudentLabel.pack(
                    side="left",
                    padx=5,
                    pady=10,
                    expand=True
                )
        


def show_students_page():

    for widget in MainContent.winfo_children():
        widget.destroy()

    PageTitle = customtkinter.CTkLabel(
        master=MainContent,
        text="Student Management",
        font=("Arial", 26, "bold"),
        text_color="#352447"
    )

    PageTitle.pack(
        anchor="w",
        padx=30,
        pady=(30, 10)
    )

    Subtitle = customtkinter.CTkLabel(
        master=MainContent,
        text="Create and manage student accounts",
        font=("Arial", 14),
        text_color="gray"
    )

    Subtitle.pack(
        anchor="w",
        padx=30,
        pady=(0, 20)
    )
    

    def open_create_student_window():

        CreateWindow = customtkinter.CTkToplevel(mainDashboard)

        CreateWindow.title("Create Student Account")
        CreateWindow.geometry("500x600")
        CreateWindow.configure(fg_color="#F6F3F8")

        CreateWindow.transient(mainDashboard)

        CreateScrollFrame = customtkinter.CTkScrollableFrame(
            CreateWindow,
            fg_color="#F6F3F8"
        )

        CreateScrollFrame.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        customtkinter.CTkLabel(
            CreateScrollFrame,
            text="Create Student Account",
            font=("Arial", 22, "bold"),
            text_color="#402D5A"
        ).pack(pady=20)

        StudentIDEntry = customtkinter.CTkEntry(
            CreateScrollFrame,
            placeholder_text="Student ID",
            width=400,
            height=40
        )
        StudentIDEntry.pack(pady=8)

        FullNameEntry = customtkinter.CTkEntry(
            CreateScrollFrame,
            placeholder_text="Full Name",
            width=400,
            height=40
        )
        FullNameEntry.pack(pady=8)

        EmailEntry = customtkinter.CTkEntry(
            CreateScrollFrame,
            placeholder_text="School Email",
            width=400,
            height=40
        )
        EmailEntry.pack(pady=8)

        ProgramMenu = customtkinter.CTkOptionMenu(
            CreateScrollFrame,
            values=[
                "BSIT",
                "BSCS",
                "BSHM",
                "BSED",
                "BEED"
            ],
            width=400,
            height=40
        )

        ProgramMenu.pack(pady=8)
        ProgramMenu.set("BSIT")
        
        YearLevelMenu = customtkinter.CTkOptionMenu(
            CreateScrollFrame,
            values=[
                "1st Year",
                "2nd Year",
                "3rd Year",
                "4th Year",
                "Irregular"
            ],
            width=400,
            height=40
        )
        YearLevelMenu.pack(pady=8)

        PasswordEntry = customtkinter.CTkEntry(
            CreateScrollFrame,
            placeholder_text="Temporary Password",
            show="*",
            width=400,
            height=40
        )
        PasswordEntry.pack(pady=8)

        YearLevelMenu.set("1st Year")

        def handle_add_student():

            success, message = add_student(
                StudentIDEntry.get(),
                FullNameEntry.get(),
                EmailEntry.get(),
                ProgramMenu.get(),
                YearLevelMenu.get(),
                PasswordEntry.get()
            )

            if success:

                messagebox.showinfo("Success", message)

                CreateWindow.destroy()
                display_student_list()

            else:
                messagebox.showerror("Error", message)

        AddStudentButton = create_styled_button(
            CreateScrollFrame,
            text="Create Account",
            width=400,
            height=40,
            fg_color="#402D5A",
            hover_color="#352447",
            text_color="white",
            font=("Arial", 14, "bold"),
            command=handle_add_student
        )

        AddStudentButton.pack(pady=25)

    CreateStudentButton = create_styled_button(
        MainContent,
        text="+ Create Student Account",
        width=220,
        height=40,
        fg_color="#402D5A",
        hover_color="#352447",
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
        font=("Arial", 20, "bold"),
        text_color="#402D5A"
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

        DetailsWindow.title("Student Details")
        DetailsWindow.geometry("450x400")
        DetailsWindow.configure(fg_color="#F6F3F8")
        DetailsWindow.transient(mainDashboard)

        DetailsScrollFrame = customtkinter.CTkScrollableFrame(
            DetailsWindow,
            fg_color="#F6F3F8"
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
            font=("Arial", 22, "bold"),
            text_color="#402D5A"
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
                font=("Arial", 13),
                text_color="#352447"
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
            fg_color="#402D5A",
            hover_color="#352447",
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

                success, message = delete_student(student[0])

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

        EditWindow.title("Edit Student")
        EditWindow.geometry("450x500")
        EditWindow.configure(fg_color="#F6F3F8")
        
        EditScrollFrame = customtkinter.CTkScrollableFrame(
            EditWindow,
            fg_color="#F6F3F8"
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
            font=("Arial", 22, "bold"),
            text_color="#402D5A"
        ).pack(pady=20)

        # Full Name
        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Full Name",
            text_color="#352447"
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
            text_color="#352447"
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
            text_color="#352447"
        ).pack()

        EditProgram = customtkinter.CTkEntry(
            EditScrollFrame,
            width=300
        )
        EditProgram.pack(pady=5)
        EditProgram.insert(0, student[4])

        # Year Level
        customtkinter.CTkLabel(
            EditScrollFrame,
            text="Year Level",
            text_color="#352447"
        ).pack()

        EditYearLevel = customtkinter.CTkOptionMenu(
            EditScrollFrame,
            values=[
                "1st Year",
                "2nd Year",
                "3rd Year",
                "4th Year",
                "Irregular"
            ]
        )
        EditYearLevel.pack(pady=5)
        EditYearLevel.set(student[5])   

        def save_changes():

            user_id = student[0]

            success, message = update_student(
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
            fg_color="#E5BD20",
            hover_color="#C9A51A",
            text_color="#352447",
            font=("Arial", 13, "bold"),
            command=save_changes
        )

        SaveButton.pack(pady=25)
    
    
    def display_student_list():

        # Clear previous records
        for widget in StudentTableFrame.winfo_children():
            widget.destroy()

        keyword = SearchEntry.get().strip()

        if keyword:
            students = search_students(keyword)
        else:
            students = get_all_students()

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
                font=("Arial", 12, "bold"),
                text_color="white",
                fg_color="#402D5A",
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
                    text_color="#352447",
                    font=("Arial", 11)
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
    ResetWindow.title("Reset Program Chair Password")
    ResetWindow.geometry("480x430")
    ResetWindow.configure(fg_color="#F6F3F8")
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
        font=("Arial", 21, "bold"),
        text_color="#402D5A"
    ).pack(pady=(25, 10))

    customtkinter.CTkLabel(
        ResetFrame,
        text="Select the account",
        text_color="#352447"
    ).pack(pady=(10, 5))

    chair_options = {
        f"{chair[1]} | {chair[2]} | {chair[3]}": chair[0]
        for chair in chairs
    }

    ChairMenu = customtkinter.CTkOptionMenu(
        ResetFrame,
        values=list(chair_options.keys()),
        width=350,
        fg_color="#402D5A",
        button_color="#352447"
    )
    ChairMenu.pack(pady=8)

    customtkinter.CTkLabel(
        ResetFrame,
        text="New Password (at least 8 characters)",
        text_color="#352447"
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

    def save_password_reset():
        new_password = NewPasswordEntry.get()
        confirm_password = ConfirmPasswordEntry.get()

        if len(new_password) < 8:
            messagebox.showerror(
                "Invalid Password",
                "Password must be at least 8 characters!",
                parent=ResetWindow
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
        fg_color="#E5BD20",
        hover_color="#CDA719",
        text_color="#252525",
        command=save_password_reset
    ).pack(pady=20)


def show_staff_accounts_page():
    """Admin-only page with separate Registrar and Program Chair account creation."""
    if not IS_ADMIN:
        messagebox.showerror("Access Denied", "Only Admin can manage staff accounts.")
        return

    for widget in MainContent.winfo_children():
        widget.destroy()

    customtkinter.CTkLabel(
        MainContent,
        text="Staff Account Management",
        font=("Arial", 27, "bold"),
        text_color="#402D5A"
    ).pack(anchor="w", padx=30, pady=(28, 8))

    customtkinter.CTkLabel(
        MainContent,
        text="Create Registrar and Program Chair accounts separately.",
        font=("Arial", 14),
        text_color="gray"
    ).pack(anchor="w", padx=30, pady=(0, 18))

    # Separate creation actions, using the same form design as Create Student Account.
    create_buttons_frame = customtkinter.CTkFrame(
        MainContent, fg_color="transparent"
    )
    create_buttons_frame.pack(fill="x", padx=30, pady=(0, 12))

    list_frame = customtkinter.CTkFrame(
        MainContent, fg_color="white", corner_radius=14
    )
    list_frame.pack(fill="both", expand=True, padx=30, pady=12)

    customtkinter.CTkLabel(
        list_frame,
        text="EXISTING REGISTRAR AND PROGRAM CHAIR ACCOUNTS",
        font=("Arial", 18, "bold"),
        text_color="#402D5A"
    ).pack(anchor="w", padx=20, pady=(18, 10))

    account_rows = customtkinter.CTkFrame(
        list_frame, fg_color="transparent"
    )
    account_rows.pack(fill="both", expand=True, padx=15, pady=(0, 15))

    def refresh_staff_list():
        for child in account_rows.winfo_children():
            child.destroy()

        ok, accounts = get_staff_accounts(MANAGEMENT_USER_ID)
        if not ok:
            customtkinter.CTkLabel(
                account_rows, text=accounts, text_color="#C0392B"
            ).pack(anchor="w", padx=10, pady=10)
            return

        headers = ("User ID", "Full Name", "Email", "Role", "Program")
        for col, heading in enumerate(headers):
            customtkinter.CTkLabel(
                account_rows,
                text=heading,
                font=("Arial", 12, "bold"),
                text_color="white",
                fg_color="#402D5A",
                corner_radius=5
            ).grid(row=0, column=col, sticky="ew", padx=3, pady=4)

        for row_index, account in enumerate(accounts, start=1):
            values = (
                account[0], account[1], account[2],
                account[3], account[4] or "—"
            )
            for col, value in enumerate(values):
                customtkinter.CTkLabel(
                    account_rows,
                    text=str(value),
                    font=("Arial", 12),
                    text_color="#352447",
                    anchor="w"
                ).grid(
                    row=row_index, column=col,
                    sticky="ew", padx=5, pady=7
                )

        for col in range(5):
            account_rows.grid_columnconfigure(col, weight=1)

    def open_create_staff_window(staff_role):
        create_window = customtkinter.CTkToplevel(mainDashboard)
        create_window.title(f"Create {staff_role} Account")
        create_window.geometry("500x600")
        create_window.configure(fg_color="#F6F3F8")
        create_window.transient(mainDashboard)
        create_window.grab_set()

        create_scroll_frame = customtkinter.CTkScrollableFrame(
            create_window,
            fg_color="#F6F3F8"
        )
        create_scroll_frame.pack(
            fill="both", expand=True, padx=10, pady=10
        )

        customtkinter.CTkLabel(
            create_scroll_frame,
            text=f"Create {staff_role} Account",
            font=("Arial", 22, "bold"),
            text_color="#402D5A"
        ).pack(pady=20)

        name_entry = customtkinter.CTkEntry(
            create_scroll_frame,
            placeholder_text="Full Name",
            width=400,
            height=40
        )
        name_entry.pack(pady=8)

        email_entry = customtkinter.CTkEntry(
            create_scroll_frame,
            placeholder_text="School Email",
            width=400,
            height=40
        )
        email_entry.pack(pady=8)

        password_entry = customtkinter.CTkEntry(
            create_scroll_frame,
            placeholder_text="Temporary Password (minimum 8 characters)",
            show="*",
            width=400,
            height=40
        )
        password_entry.pack(pady=8)

        selected_program = None
        if staff_role == "Program Chair":
            programs_ok, programs = get_staff_programs(MANAGEMENT_USER_ID)
            if not programs_ok:
                messagebox.showerror(
                    "Unable to Load Programs", programs,
                    parent=create_window
                )
                create_window.destroy()
                return

            program_options = {
                f"{code} — {name}": code for code, name in programs
            }
            customtkinter.CTkLabel(
                create_scroll_frame,
                text="Assigned Program",
                font=("Arial", 13, "bold"),
                text_color="#352447"
            ).pack(pady=(8, 3))

            program_menu = customtkinter.CTkOptionMenu(
                create_scroll_frame,
                values=list(program_options.keys()) or ["No programs available"],
                width=400,
                height=40
            )
            program_menu.pack(pady=8)

            if program_options:
                program_menu.set(next(iter(program_options)))
            else:
                program_menu.set("No programs available")

        def handle_create_account():
            program_code = None
            if staff_role == "Program Chair":
                program_code = program_options.get(program_menu.get())
                if not program_code:
                    messagebox.showwarning(
                        "Program Required",
                        "Please select an available program.",
                        parent=create_window
                    )
                    return

            if not messagebox.askyesno(
                "Confirm Account Creation",
                f"Create this {staff_role} account?\n\n"
                f"Name: {name_entry.get().strip()}\n"
                f"Email: {email_entry.get().strip()}\n"
                f"Program: {program_code or 'Not applicable'}",
                parent=create_window
            ):
                return

            ok, result = create_staff_account(
                MANAGEMENT_USER_ID,
                name_entry.get(),
                email_entry.get(),
                password_entry.get(),
                staff_role,
                program_code
            )

            if ok:
                messagebox.showinfo(
                    "Account Created", result, parent=create_window
                )
                create_window.destroy()
                refresh_staff_list()
            else:
                messagebox.showerror(
                    "Unable to Create Account", result,
                    parent=create_window
                )

        create_button = create_styled_button(
            create_scroll_frame,
            text="Create Account",
            width=400,
            height=40,
            fg_color="#402D5A",
            hover_color="#352447",
            text_color="white",
            font=("Arial", 14, "bold"),
            command=handle_create_account
        )
        create_button.pack(pady=25)

    create_styled_button(
        create_buttons_frame,
        text="+ Create Registrar Account",
        width=250,
        height=42,
        fg_color="#402D5A",
        hover_color="#352447",
        text_color="white",
        font=("Arial", 13, "bold"),
        command=lambda: open_create_staff_window("Registrar")
    ).pack(side="left", padx=(0, 12), pady=5)

    create_styled_button(
        create_buttons_frame,
        text="+ Create Program Chair Account",
        width=280,
        height=42,
        fg_color="#402D5A",
        hover_color="#352447",
        text_color="white",
        font=("Arial", 13, "bold"),
        command=lambda: open_create_staff_window("Program Chair")
    ).pack(side="left", padx=5, pady=5)

    refresh_staff_list()

def show_grade_management_page():
    """Display Grade Management inside the shared management dashboard."""
    build_grade_management_page(MainContent, MANAGEMENT_USER_ID)


# Navigation Buttons

DashboardButton = create_styled_button(
    master=Sidebar,
    text="Dashboard",
    font=("Arial", 14),
    height=40,
    corner_radius=8,
    fg_color="#E5BD20",
    hover_color="#CDA719",
    text_color="#252525",
    command=show_dashboard_page
)

DashboardButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


StudentsButton = create_styled_button(
    master=Sidebar,
    text="Students",
    font=("Arial", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white",
    command=show_students_page
)


StudentsButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


EnrollmentButton = create_styled_button(
    master=Sidebar,
    text="Enrollment",
    font=("Arial", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white"
)

EnrollmentButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


ProgramsButton = create_styled_button(
    master=Sidebar,
    text="Programs",
    font=("Arial", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white"
)

ProgramsButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


ReportsButton = create_styled_button(
    master=Sidebar,
    text="Reports",
    font=("Arial", 14),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white"
)

ReportsButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


PasswordResetButton = create_styled_button(
    master=Sidebar,
    text="Reset Chair Password",
    font=("Arial", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white",
    command=open_program_chair_password_reset
)

PasswordResetButton.pack(
    padx=15,
    pady=8,
    fill="x"
)

StaffAccountsButton = create_styled_button(
    master=Sidebar,
    text="Staff Accounts",
    font=("Arial", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white",
    command=show_staff_accounts_page
)
StaffAccountsButton.pack(padx=15, pady=8, fill="x")

GradeManagementButton = create_styled_button(
    master=Sidebar,
    text="Grade Management",
    font=("Arial", 13),
    height=40,
    corner_radius=8,
    fg_color="transparent",
    hover_color="#503B65",
    text_color="white",
    command=show_grade_management_page
)

GradeManagementButton.pack(
    padx=15,
    pady=8,
    fill="x"
)


LogoutButton = create_styled_button(
    master=Sidebar,
    text="Logout",
    font=("Arial", 14),
    height=40,
    corner_radius=8,
    fg_color="#8B3030",
    hover_color="#702424",
    text_color="white"
)

LogoutButton.configure(command=mainDashboard.destroy)
LogoutButton.pack(
    side="bottom",
    padx=15,
    pady=20,
    fill="x"
)

# Both roles use this same dashboard window and content area.
# Registrar sees only the pages allowed for the Registrar role.
if not IS_ADMIN:
    for admin_only_button in (
        StudentsButton,
        EnrollmentButton,
        ProgramsButton,
        ReportsButton,
        PasswordResetButton,
        StaffAccountsButton
    ):
        admin_only_button.pack_forget()

GradeManagementButton.configure(
    command=show_grade_management_page
)

show_dashboard_page()

mainDashboard.mainloop()
