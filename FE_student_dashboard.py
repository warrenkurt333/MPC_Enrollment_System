import sys
import os
import subprocess
import customtkinter
import tkinter
from datetime import datetime
from tkinter import messagebox


sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from DB_login import connect_db
from BE_Curriculum import get_student_curriculum_grades, get_student_enrolled_date
from UI_Styles import (
    create_styled_button, create_sidebar_button,
    apply_app_theme, COLORS, FONTS, maximize_window
)
from FE_ChangePassword import open_change_password_window
from BE_StudentProfile import (
    get_student_profile_details,
    save_student_profile_details,
)
from BE_EAF import get_student_released_eaf, get_student_recent_released_eafs
from EAF_Print import open_eaf_print_preview, export_eaf_pdf
from Curriculum_Checklist_PDF import (
    export_curriculum_checklist_pdf, open_curriculum_checklist_preview
)
from BE_StudentSubjectApproval import (
    get_student_subject_approval,
    submit_student_subject_approval,
)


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

apply_app_theme()

studentDashboard = customtkinter.CTk()

studentDashboard.title("MPC Enrollment System - Student Portal")
studentDashboard.geometry("1366x820")
studentDashboard.minsize(1000, 640)
studentDashboard.configure(fg_color=COLORS["background"])



# Sidebar
Sidebar = customtkinter.CTkFrame(
    master=studentDashboard,
    width=250,
    corner_radius=0,
    fg_color=COLORS["sidebar"]
)

Sidebar.pack(
    side="left",
    fill="y"
)
Sidebar.pack_propagate(False)

# Sidebar brand
SidebarBrand = customtkinter.CTkFrame(
    master=Sidebar, fg_color="transparent"
)
SidebarBrand.pack(fill="x", padx=20, pady=(28, 24))

BrandMark = customtkinter.CTkFrame(
    SidebarBrand, width=48, height=48,
    corner_radius=14, fg_color=COLORS["gold"]
)
BrandMark.pack(side="left", padx=(0, 12))
BrandMark.pack_propagate(False)
customtkinter.CTkLabel(
    BrandMark, text="M",
    font=("Segoe UI", 26, "bold"),
    text_color=COLORS["sidebar"]
).pack(expand=True)

BrandText = customtkinter.CTkFrame( SidebarBrand, fg_color="transparent")
BrandText.pack(side="left", fill="y")
customtkinter.CTkLabel(
    BrandText, text="MPC",
    font=("Segoe UI", 22, "bold"),
    text_color=COLORS["white"], anchor="w"
).pack(anchor="w")
customtkinter.CTkLabel(
    BrandText, text="STUDENT PORTAL",
    font=("Segoe UI", 10, "bold"),
    text_color="#C9BBD6", anchor="w"
).pack(anchor="w", pady=(1, 0))

customtkinter.CTkFrame(
    Sidebar, height=1, fg_color="#51425F"
).pack(fill="x", padx=20, pady=(0, 20))

customtkinter.CTkLabel(
    Sidebar, text="STUDENT MENU",
    font=("Segoe UI", 10, "bold"),
    text_color="#BBAEC9", anchor="w"
).pack(fill="x", padx=24, pady=(0, 8))

# Navigation buttons
sidebar_navigation = []
DashboardButton = create_sidebar_button(
    master=Sidebar, nav_registry=sidebar_navigation,
    text="⌂   Dashboard", active=True,
    command=lambda: show_dashboard_page(), anchor="w"
)
DashboardButton.pack(fill="x", padx=13, pady=4)

ProfileButton = create_sidebar_button(
    master=Sidebar, nav_registry=sidebar_navigation,
    text="◉   My Profile",
    command=lambda: show_profile_page(), anchor="w"
)
ProfileButton.pack(fill="x", padx=13, pady=4)

EnrollmentButton = create_sidebar_button(
    master=Sidebar, nav_registry=sidebar_navigation,
    text="▣   Enrollment",
    command=lambda: show_enrollment_page(), anchor="w"
)
EnrollmentButton.pack(fill="x", padx=13, pady=4)

EAFButton = create_sidebar_button(
    master=Sidebar, nav_registry=sidebar_navigation,
    text="▤   My EAF",
    command=lambda: show_released_eaf_page(), anchor="w"
)
EAFButton.pack(fill="x", padx=13, pady=4)

CurriculumButton = create_sidebar_button(
    master=Sidebar, nav_registry=sidebar_navigation,
    text="▦   My Curriculum",
    command=lambda: show_curriculum_page(), anchor="w"
)
CurriculumButton.pack(fill="x", padx=13, pady=4)


def set_active_student_nav(active_button):
    """Keep one consistent active state, including pages opened by quick links."""
    for nav_button in sidebar_navigation:
        nav_button.configure(
            fg_color="transparent",
            hover_color=COLORS["sidebar_hover"],
            text_color=COLORS["white"]
        )
    active_button.configure(
        fg_color=COLORS["gold"],
        hover_color=COLORS["gold_hover"],
        text_color=COLORS["text"]
    )


def logout_user():
    global user_id, full_name, email, student_id, program, year_level

    confirm = messagebox.askyesno(
        "Confirm Logout",
        "Are you sure you want to log out?",
        parent=studentDashboard
    )
    if not confirm:
        return

    user_id = None
    full_name = None
    email = None
    student_id = None
    program = None
    year_level = None

    login_path = os.path.join(os.path.dirname(__file__), "FE_Login.py")
    studentDashboard.destroy()
    subprocess.Popen([sys.executable, login_path])


SidebarFooter = customtkinter.CTkFrame(
    master=Sidebar, fg_color="transparent"
)
SidebarFooter.pack(side="bottom", fill="x", padx=13, pady=16)

customtkinter.CTkFrame(
    SidebarFooter, height=1, fg_color="#51425F"
).pack(fill="x", pady=(0, 14))

StudentAccountCard = customtkinter.CTkFrame(
    SidebarFooter, fg_color="#40304F", corner_radius=12
)
StudentAccountCard.pack(fill="x", pady=(0, 10))

student_initials = "".join(
    part[0].upper() for part in str(full_name).split()[:2] if part
) or "S"
StudentAvatar = customtkinter.CTkFrame(
    StudentAccountCard, width=38, height=38,
    corner_radius=12, fg_color="#5B4772"
)
StudentAvatar.pack(side="left", padx=(10, 9), pady=10)
StudentAvatar.pack_propagate(False)
customtkinter.CTkLabel(
    StudentAvatar, text=student_initials,
    font=("Segoe UI", 12, "bold"),
    text_color=COLORS["white"]
).pack(expand=True)

StudentAccountText = customtkinter.CTkFrame(
    StudentAccountCard, fg_color="transparent"
)
StudentAccountText.pack(side="left", fill="x", expand=True, pady=9, padx=(0, 8))
customtkinter.CTkLabel(
    StudentAccountText, text=full_name,
    font=("Segoe UI", 11, "bold"),
    text_color=COLORS["white"], anchor="w"
).pack(fill="x", anchor="w")
customtkinter.CTkLabel(
    StudentAccountText, text=str(student_id),
    font=("Segoe UI", 10),
    text_color="#C9BBD6", anchor="w"
).pack(fill="x", anchor="w", pady=(2, 0))

ChangePasswordButton = create_styled_button(
    master=SidebarFooter,
    text="⚙   Change Password",
    height=38,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color="#FFFFFF",
    anchor="w",
    command=lambda: open_change_password_window(studentDashboard, user_id)
)
ChangePasswordButton.pack(fill="x", pady=2)

LogoutButton = create_styled_button(
    master=SidebarFooter,
    text="↪   Sign Out",
    height=38,
    fg_color="transparent",
    hover_color=COLORS["sidebar_hover"],
    text_color=COLORS["white"],
    anchor="w",
    command=logout_user
)
LogoutButton.pack(fill="x", pady=2)


# Main Content
MainContent = customtkinter.CTkScrollableFrame(
    master=studentDashboard,
    fg_color=COLORS["background"],
    corner_radius=0,
    scrollbar_button_color=COLORS["purple_mid"],
    scrollbar_button_hover_color=COLORS["gold"]
)

MainContent.pack(
    side="right",
    fill="both",
    expand=True,
    padx=22,
    pady=(16, 18)
)

# Dashboard introduction
DashboardEyebrow = customtkinter.CTkLabel(
    master=MainContent,
    text="MPC STUDENT PORTAL   /   ACADEMIC OVERVIEW",
    font=("Segoe UI", 10, "bold"),
    text_color=COLORS["purple_mid"]
)
DashboardEyebrow.pack(anchor="w", pady=(4, 6))

WelcomeLabel = customtkinter.CTkLabel(
    master=MainContent,
    text=f"Welcome back, {str(full_name).split()[0]}!",
    font=("Segoe UI", 28, "bold"),
    text_color=COLORS["purple"]
)
WelcomeLabel.pack(anchor="w", pady=(0, 4))

SubtitleLabel = customtkinter.CTkLabel(
    master=MainContent,
    text="Everything you need for your student journey, all in one place.",
    font=("Segoe UI", 13),
    text_color=COLORS["muted"]
)
SubtitleLabel.pack(anchor="w", pady=(0, 16))

# Student welcome banner
DashboardHero = customtkinter.CTkFrame(
    master=MainContent,
    fg_color=COLORS["purple"],
    corner_radius=18,
    height=142
)
DashboardHero.pack(fill="x", pady=(0, 17))
DashboardHero.pack_propagate(False)

HeroCopy = customtkinter.CTkFrame(
    DashboardHero, fg_color="transparent"
)
HeroCopy.pack(side="left", fill="both", expand=True, padx=23, pady=19)

customtkinter.CTkLabel(
    HeroCopy,
    text="YOUR ACADEMIC JOURNEY STARTS HERE",
    font=("Segoe UI", 10, "bold"),
    text_color="#D9CBE7"
).pack(anchor="w")
customtkinter.CTkLabel(
    HeroCopy,
    text="Stay on track. Move forward.",
    font=("Segoe UI", 21, "bold"),
    text_color=COLORS["white"]
).pack(anchor="w", pady=(7, 3))
customtkinter.CTkLabel(
    HeroCopy,
    text="Access enrollment, academic records, and important student services.",
    font=("Segoe UI", 12),
    text_color="#E5DDEC",
    wraplength=520,
    justify="left"
).pack(anchor="w")

HeroAction = customtkinter.CTkFrame(
    DashboardHero, fg_color="transparent"
)
HeroAction.pack(side="right", padx=22, pady=22)
create_styled_button(
    HeroAction,
    text="OPEN ENROLLMENT  ›",
    height=42,
    corner_radius=10,
    fg_color=COLORS["gold"],
    hover_color=COLORS["gold_hover"],
    text_color=COLORS["text"],
    command=lambda: show_enrollment_page()
).pack()
customtkinter.CTkLabel(
    HeroAction,
    text="Student services",
    font=("Segoe UI", 10),
    text_color="#D9CBE7"
).pack(pady=(7, 0))

# Student overview cards
CardsFrame = customtkinter.CTkFrame(
    master=MainContent, fg_color="transparent"
)
CardsFrame.pack(fill="x", pady=(0, 17))
CardsFrame.grid_columnconfigure((0, 1, 2), weight=1, uniform="student_summary")

def create_student_summary_card(parent, column, label, value, helper, accent):
    card = customtkinter.CTkFrame(
        parent,
        fg_color=COLORS["surface"],
        corner_radius=14,
        border_width=1,
        border_color=COLORS["border"]
    )
    card.grid(
        row=0,
        column=column,
        sticky="nsew",
        padx=(0 if column == 0 else 6, 6 if column < 2 else 0),
        pady=2
    )
    customtkinter.CTkFrame(
        card, width=4, height=42,
        fg_color=accent, corner_radius=2
    ).pack(anchor="w", padx=15, pady=(15, 7))
    customtkinter.CTkLabel(
        card, text=label.upper(),
        font=("Segoe UI", 10, "bold"),
        text_color=COLORS["muted"]
    ).pack(anchor="w", padx=16)
    customtkinter.CTkLabel(
        card,
        text=str(value or "Not available"),
        font=("Segoe UI", 17, "bold"),
        text_color=COLORS["purple"],
        anchor="w",
        wraplength=250
    ).pack(anchor="w", padx=16, pady=(5, 1))
    customtkinter.CTkLabel(
        card, text=helper,
        font=("Segoe UI", 10),
        text_color=COLORS["muted"]
    ).pack(anchor="w", padx=16, pady=(0, 14))

create_student_summary_card(
    CardsFrame, 0, "Student ID", student_id,
    "Your official student number", COLORS["gold"]
)
create_student_summary_card(
    CardsFrame, 1, "Academic Program", program,
    "Your registered degree program", COLORS["purple_mid"]
)
create_student_summary_card(
    CardsFrame, 2, "Year Level", year_level,
    "Your current classification", COLORS["success"]
)

# Frequently used student destinations
QuickActionsFrame = customtkinter.CTkFrame(
    master=MainContent, fg_color="transparent"
)
QuickActionsFrame.pack(fill="x", pady=(0, 17))
QuickActionsFrame.grid_columnconfigure((0, 1, 2), weight=1, uniform="student_action")

def create_student_quick_action(parent, column, title, description, button_text, callback):
    action_card = customtkinter.CTkFrame(
        parent,
        fg_color=COLORS["surface"],
        corner_radius=13,
        border_width=1,
        border_color=COLORS["border"]
    )
    action_card.grid(
        row=0,
        column=column,
        sticky="nsew",
        padx=(0 if column == 0 else 6, 6 if column < 2 else 0),
        pady=2
    )
    customtkinter.CTkLabel(
        action_card, text=title,
        font=("Segoe UI", 14, "bold"),
        text_color=COLORS["purple"]
    ).pack(anchor="w", padx=15, pady=(14, 3))
    customtkinter.CTkLabel(
        action_card, text=description,
        font=("Segoe UI", 11),
        text_color=COLORS["muted"],
        anchor="w",
        justify="left",
        wraplength=245
    ).pack(anchor="w", padx=15, pady=(0, 10))
    create_styled_button(
        action_card,
        text=button_text,
        height=34,
        width=145,
        corner_radius=8,
        fg_color=COLORS["purple_soft"],
        hover_color="#E1D8EA",
        text_color=COLORS["purple"],
        command=callback
    ).pack(anchor="w", padx=15, pady=(0, 14))

create_student_quick_action(
    QuickActionsFrame, 0, "Enrollment",
    "Submit and follow up on your enrollment request.",
    "VIEW ENROLLMENT  ›", show_enrollment_page
)
create_student_quick_action(
    QuickActionsFrame, 1, "My Curriculum",
    "Review your program subjects and academic progress.",
    "VIEW CURRICULUM  ›", show_curriculum_page
)
create_student_quick_action(
    QuickActionsFrame, 2, "My EAF",
    "Access released registration forms and PDF copies.",
    "VIEW EAF  ›", show_released_eaf_page
)

# Enrollment guide
InstructionsCard = customtkinter.CTkFrame(
    master=MainContent,
    fg_color=COLORS["surface"],
    corner_radius=15,
    border_width=1,
    border_color=COLORS["border"]
)
InstructionsCard.pack(fill="both", expand=True, pady=(0, 8))

customtkinter.CTkLabel(
    InstructionsCard, text="ENROLLMENT GUIDE",
    font=("Segoe UI", 18, "bold"),
    text_color=COLORS["purple"]
).pack(anchor="w", padx=20, pady=(18, 2))
customtkinter.CTkLabel(
    InstructionsCard,
    text="A simple walkthrough of the steps from profile setup to your released EAF.",
    font=("Segoe UI", 11),
    text_color=COLORS["muted"]
).pack(anchor="w", padx=20, pady=(0, 10))

instruction_grid = customtkinter.CTkFrame(
    InstructionsCard, fg_color="transparent"
)
instruction_grid.pack(fill="both", expand=True, padx=12, pady=(0, 13))
instruction_grid.grid_columnconfigure((0, 1), weight=1, uniform="instruction")
instruction_steps = [
    ("01", "Complete your profile",
     "Open My Profile. Fill in your Student Info and Guardian Info, then select SAVE."),
    ("02", "Wait for enrollment opening",
     "Submit an enrollment request when the Registrar opens the enrollment period."),
    ("03", "Submit previous subjects",
     "Open Enrollment and provide previous-subject details and instructor information. If no previous subjects are listed, add the subjects you previously took."),
    ("04", "Track your request",
     "Submit your request and monitor its status. If it is returned for correction, read the notes, update the details, and resubmit."),
    ("05", "Review assigned subjects",
     "When subjects are assigned, open Enrollment Status. Review each subject and choose which ones to accept."),
    ("06", "Submit for EAF processing",
     "After making your decisions, select SUBMIT FOR EAF PROCESSING. Accepted subjects proceed to the Registrar."),
    ("07", "View your EAF",
     "When the Registrar releases your EAF, open My EAF / Registration Forms to view or save it.")
]
for step_index, (number, heading, description) in enumerate(instruction_steps):
    row = step_index // 2
    column = step_index % 2
    if step_index == 6:
        row, column = 3, 0
    step_card = customtkinter.CTkFrame(
        instruction_grid,
        fg_color=COLORS["surface_alt"],
        corner_radius=10,
        border_width=1,
        border_color=COLORS["border"]
    )
    step_card.grid(
        row=row,
        column=column,
        columnspan=2 if step_index == 6 else 1,
        sticky="nsew",
        padx=6,
        pady=5
    )
    step_header = customtkinter.CTkFrame(
        step_card, fg_color="transparent"
    )
    step_header.pack(fill="x", padx=12, pady=(10, 3))
    customtkinter.CTkLabel(
        step_header,
        text=number,
        width=36,
        height=28,
        corner_radius=8,
        fg_color=COLORS["gold_soft"],
        text_color=COLORS["purple"],
        font=("Segoe UI", 11, "bold")
    ).pack(side="left", padx=(0, 9))
    customtkinter.CTkLabel(
        step_header,
        text=heading,
        font=("Segoe UI", 13, "bold"),
        text_color=COLORS["purple"]
    ).pack(side="left", anchor="w")
    customtkinter.CTkLabel(
        step_card,
        text=description,
        font=("Segoe UI", 11),
        text_color="#5E5368",
        justify="left",
        anchor="w",
        wraplength=470
    ).pack(fill="x", padx=14, pady=(2, 11))


# Profile Page
ProfileFrame = customtkinter.CTkFrame(
    master=MainContent, fg_color="transparent"
)
ProfileTitle = customtkinter.CTkLabel(
    master=ProfileFrame, text="My Profile",
    font=("Segoe UI", 26, "bold"), text_color=COLORS["purple"]
)
ProfileTitle.pack(anchor="w", pady=(10, 4))
customtkinter.CTkLabel(
    ProfileFrame,
    text="Keep your personal and guardian information up to date.",
    font=("Segoe UI", 13), text_color=COLORS["muted"]
).pack(anchor="w", pady=(0, 12))

profile_scroll = customtkinter.CTkFrame(
    ProfileFrame, fg_color="transparent", corner_radius=0
)
profile_scroll.pack(fill="both", expand=True)

profile_details_ok, profile_details = get_student_profile_details(user_id)
if not profile_details_ok:
    profile_details = {}
    messagebox.showerror(
        "Profile Load Error", str(profile_details),
        parent=studentDashboard
    )

profile_fields = {}
profile_editable_keys = (
    "student_name", "gender", "lrn", "email_address", "home_address",
    "contact_number", "civil_status", "birthdate", "birth_place",
    "guardian_name", "guardian_relationship",
    "guardian_contact_number", "guardian_occupation",
)


def add_profile_field(parent, label, key, row, column, initial="",
                      options=None, readonly=False):
    field_frame = customtkinter.CTkFrame(
        parent, fg_color="transparent"
    )
    field_frame.grid(
        row=row, column=column, sticky="ew",
        padx=14, pady=9
    )
    customtkinter.CTkLabel(
        field_frame, text=label, font=("Segoe UI", 11, "bold"),
        text_color="#5E5368"
    ).pack(anchor="w", pady=(0, 6))
    if options:
        widget = customtkinter.CTkOptionMenu(
            field_frame, values=options, height=36,
            fg_color=COLORS["purple"], button_color="#59436F",
            state="disabled" if readonly else "normal"
        )
        widget.set(initial if initial in options else options[0])
    else:
        widget = customtkinter.CTkEntry(
            field_frame, height=40, width=360,
            state="disabled" if readonly else "normal",
            fg_color=COLORS["surface_alt"] if readonly else "#FFFFFF",
            border_color="#D8D1E0"
        )
        if initial:
            widget.insert(0, initial)
    widget.pack(fill="x")
    profile_fields[key] = widget


def profile_value(key):
    value = profile_fields[key].get().strip()
    return "" if value == "Select" else value


student_info_card = customtkinter.CTkFrame(
    profile_scroll, fg_color="#FFFFFF", corner_radius=12,
    border_width=1, border_color=COLORS["gold"]
)
student_info_card.pack(fill="x", pady=(0, 16))
customtkinter.CTkLabel(
    student_info_card, text="STUDENT INFO",
    font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
).pack(anchor="w", padx=18, pady=(14, 4))

student_fields_grid = customtkinter.CTkFrame(
    student_info_card, fg_color="transparent"
)
student_fields_grid.pack(fill="x", padx=8, pady=(0, 12))
student_fields_grid.grid_columnconfigure((0, 1), weight=1)

add_profile_field(
    student_fields_grid, "NAME (LASTNAME FIRST NAME MIDDLE NAME)",
    "student_name", 0, 0,
    profile_details.get("student_name") or full_name.upper()
)
add_profile_field(
    student_fields_grid, "GENDER", "gender", 0, 1,
    profile_details.get("gender") or "Select",
    options=["Select", "Male", "Female"]
)
add_profile_field(
    student_fields_grid, "LRN (12-DIGIT LEARNER REFERENCE NUMBER)",
    "lrn", 1, 0, profile_details.get("lrn", "")
)
add_profile_field(
    student_fields_grid, "EMAIL ADDRESS (CONTACT)", "email_address", 1, 1,
    profile_details.get("email_address") or email
)
add_profile_field(
    student_fields_grid, "HOME ADDRESS", "home_address", 2, 0,
    profile_details.get("home_address", "")
)
add_profile_field(
    student_fields_grid, "CONTACT NUMBER", "contact_number", 2, 1,
    profile_details.get("contact_number", "")
)
add_profile_field(
    student_fields_grid, "CIVIL STATUS", "civil_status", 3, 0,
    profile_details.get("civil_status") or "Select",
    options=["Select", "Single", "Married"]
)
def parse_profile_birthdate(value):
    value = str(value or "").strip()
    for old_format in ("%d-%m-%Y", "%m/%d/%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(value, old_format).strftime("%m-%d-%Y")
        except ValueError:
            pass
    return ""


class BirthdateInput:
    """Three-part MM-DD-YYYY input that returns the backend's DD-MM-YYYY format."""
    def __init__(self, parent, initial=""):
        self.frame = customtkinter.CTkFrame(parent, fg_color="transparent")
        parsed = parse_profile_birthdate(initial)
        parts = parsed.split("-") if parsed else ["", "", ""]
        self.month = customtkinter.CTkEntry(
            self.frame, height=40, width=72, placeholder_text="MM",
            justify="center", border_color="#D8D1E0"
        )
        self.day = customtkinter.CTkEntry(
            self.frame, height=40, width=72, placeholder_text="DD",
            justify="center", border_color="#D8D1E0"
        )
        self.year = customtkinter.CTkEntry(
            self.frame, height=40, width=104, placeholder_text="YYYY",
            justify="center", border_color="#D8D1E0"
        )
        for widget, value in zip((self.month, self.day, self.year), parts):
            if value:
                widget.insert(0, value)
        self.month.pack(side="left", fill="x", expand=True)
        customtkinter.CTkLabel(
            self.frame, text="-", text_color=COLORS["muted"]
        ).pack(side="left", padx=5)
        self.day.pack(side="left", fill="x", expand=True)
        customtkinter.CTkLabel(
            self.frame, text="-", text_color=COLORS["muted"]
        ).pack(side="left", padx=5)
        self.year.pack(side="left", fill="x", expand=True)

    def get(self):
        month, day, year = self.month.get().strip(), self.day.get().strip(), self.year.get().strip()
        if not (month or day or year):
            return ""
        if not (month and day and year):
            return f"{day}-{month}-{year}"
        return f"{day.zfill(2)}-{month.zfill(2)}-{year}"

    def configure(self, **kwargs):
        state = kwargs.get("state")
        if state:
            for widget in (self.month, self.day, self.year):
                widget.configure(state=state)

    def delete(self, *_args):
        for widget in (self.month, self.day, self.year):
            widget.delete(0, "end")


birthdate_field_frame = customtkinter.CTkFrame(
    student_fields_grid, fg_color="transparent"
)
birthdate_field_frame.grid(row=3, column=1, sticky="ew", padx=14, pady=9)
customtkinter.CTkLabel(
    birthdate_field_frame, text="BIRTHDATE (MM - DD - YYYY)",
    font=("Segoe UI", 11, "bold"), text_color="#5E5368"
).pack(anchor="w", pady=(0, 6))
profile_fields["birthdate"] = BirthdateInput(
    birthdate_field_frame, profile_details.get("birthdate", "")
)
profile_fields["birthdate"].frame.pack(fill="x")
add_profile_field(
    student_fields_grid, "BIRTH PLACE", "birth_place", 4, 0,
    profile_details.get("birth_place", "")
)
add_profile_field(
    student_fields_grid, "YEAR AND MAJOR", "year_major", 4, 1,
    f"{year_level} - {program}",
    readonly=True
)
guardian_info_card = customtkinter.CTkFrame(
    profile_scroll, fg_color="#FFFFFF", corner_radius=12,
    border_width=1, border_color=COLORS["gold"]
)
guardian_info_card.pack(fill="x", pady=(0, 16))
customtkinter.CTkLabel(
    guardian_info_card, text="GUARDIAN INFO",
    font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
).pack(anchor="w", padx=18, pady=(14, 4))

guardian_fields_grid = customtkinter.CTkFrame(
    guardian_info_card, fg_color="transparent"
)
guardian_fields_grid.pack(fill="x", padx=8, pady=(0, 12))
guardian_fields_grid.grid_columnconfigure((0, 1), weight=1)

add_profile_field(
    guardian_fields_grid, "NAME OF GUARDIAN", "guardian_name", 0, 0,
    profile_details.get("guardian_name", "")
)
add_profile_field(
    guardian_fields_grid, "RELATIONSHIP", "guardian_relationship", 0, 1,
    profile_details.get("guardian_relationship", "")
)
add_profile_field(
    guardian_fields_grid, "CONTACT NUMBER OF GUARDIAN",
    "guardian_contact_number", 1, 0,
    profile_details.get("guardian_contact_number", "")
)
add_profile_field(
    guardian_fields_grid, "OCCUPATION", "guardian_occupation", 1, 1,
    profile_details.get("guardian_occupation", "")
)

profile_actions = customtkinter.CTkFrame(
    profile_scroll, fg_color="transparent"
)
profile_actions.pack(fill="x", pady=(0, 16))


def set_profile_editable(enabled):
    for key in profile_editable_keys:
        profile_fields[key].configure(
            state="normal" if enabled else "disabled"
        )
    save_profile_button.configure(state="normal" if enabled else "disabled")
    edit_profile_button.configure(state="disabled" if enabled else "normal")


def clear_profile_fields():
    set_profile_editable(True)
    for key in profile_editable_keys:
        widget = profile_fields[key]
        if isinstance(widget, customtkinter.CTkOptionMenu):
            widget.set("Select")
        else:
            widget.delete(0, "end")


def save_profile():
    details = {
        key: profile_value(key)
        for key in profile_fields
    }
    details["year_major"] = f"{year_level} - {program}"
    saved, result = save_student_profile_details(user_id, details)
    if not saved:
        messagebox.showerror(
            "Please Check Profile Information", str(result),
            parent=studentDashboard
        )
        return
    messagebox.showinfo(
        "Profile Saved", str(result), parent=studentDashboard
    )
    saved_details = {key: profile_value(key) for key in profile_fields}
    set_profile_editable(False)
    show_profile_summary(saved_details)

    # Switch from the editable form to the read-only profile view after saving.
    profile_scroll.pack_forget()
    profile_view.pack(fill="both", expand=True)


save_profile_button = create_styled_button(
    profile_actions, text="SAVE", width=130, height=38,
    fg_color=COLORS["purple"], hover_color=COLORS["sidebar_hover"],
    command=save_profile
)
save_profile_button.pack(side="left", padx=(0, 8))
clear_profile_button = create_styled_button(
    profile_actions, text="CLEAR", width=130, height=38,
    fg_color=COLORS["muted"], hover_color="#625B69",
    command=clear_profile_fields
)
clear_profile_button.pack(side="left", padx=8)
edit_profile_button = create_styled_button(
    profile_actions, text="EDIT", width=130, height=38,
    fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
    text_color="#111111",
    command=lambda: set_profile_editable(True)
)
edit_profile_button.pack(side="left", padx=8)

# After a successful save, switch to a clean read-only profile summary.
# The input form is shown again only when the student selects EDIT.
profile_view = customtkinter.CTkFrame(
    ProfileFrame, fg_color="transparent", corner_radius=0
)


def show_profile_summary(details):
    for child in profile_view.winfo_children():
        child.destroy()

    display_sections = [
        ("STUDENT INFO", [
            ("Name", "student_name"),
            ("Gender", "gender"),
            ("LRN", "lrn"),
            ("Email Address", "email_address"),
            ("Home Address", "home_address"),
            ("Contact Number", "contact_number"),
            ("Civil Status", "civil_status"),
            ("Birthdate", "birthdate"),
            ("Birth Place", "birth_place"),
            ("Year and Major", "year_major"),
        ]),
        ("GUARDIAN INFO", [
            ("Name of Guardian", "guardian_name"),
            ("Relationship", "guardian_relationship"),
            ("Contact Number of Guardian", "guardian_contact_number"),
            ("Occupation", "guardian_occupation"),
        ]),
    ]

    for section_title, fields in display_sections:
        section_card = customtkinter.CTkFrame(
            profile_view, fg_color="#FFFFFF", corner_radius=14,
            border_width=1, border_color=COLORS["gold"]
        )
        section_card.pack(fill="x", pady=(0, 16))
        customtkinter.CTkLabel(
            section_card, text=section_title,
            font=("Segoe UI", 17, "bold"), text_color=COLORS["purple"]
        ).pack(anchor="w", padx=20, pady=(16, 8))

        values_grid = customtkinter.CTkFrame(
            section_card, fg_color="transparent"
        )
        values_grid.pack(fill="x", padx=12, pady=(0, 14))
        values_grid.grid_columnconfigure((0, 1), weight=1, uniform="profile_view")

        for index, (label, key) in enumerate(fields):
            row, column = divmod(index, 2)
            value = str(details.get(key) or "").strip()
            if key == "birthdate" and value:
                try:
                    value = datetime.strptime(value, "%d-%m-%Y").strftime("%m-%d-%Y")
                except ValueError:
                    pass
            value = value or "—"
            value_card = customtkinter.CTkFrame(
                values_grid, fg_color=COLORS["surface_alt"], corner_radius=9
            )
            value_card.grid(
                row=row, column=column, sticky="ew",
                padx=7, pady=6
            )
            customtkinter.CTkLabel(
                value_card, text=label.upper(),
                font=("Segoe UI", 10, "bold"), text_color=COLORS["muted"]
            ).pack(anchor="w", padx=12, pady=(9, 2))
            customtkinter.CTkLabel(
                value_card, text=value,
                font=("Segoe UI", 13), text_color="#30263A",
                justify="left", anchor="w", wraplength=430
            ).pack(fill="x", padx=12, pady=(0, 10))

    edit_action = customtkinter.CTkFrame(
        profile_view, fg_color="transparent"
    )
    edit_action.pack(fill="x", pady=(0, 16))
    create_styled_button(
        edit_action, text="EDIT PROFILE", width=150, height=40,
        fg_color=COLORS["purple"], hover_color=COLORS["sidebar_hover"],
        command=edit_profile
    ).pack(side="right", padx=8)


def edit_profile():
    profile_view.pack_forget()
    profile_scroll.pack(fill="both", expand=True)
    set_profile_editable(True)
    save_profile_button.configure(state="normal")
    edit_profile_button.configure(state="disabled")


def enter_profile_form():
    profile_view.pack_forget()
    profile_scroll.pack(fill="both", expand=True)
    set_profile_editable(True)
    edit_profile_button.configure(state="disabled")


profile_has_saved_data = bool(profile_details) and any(
    str(profile_details.get(key) or "").strip()
    for key in PROFILE_FIELDS
) if "PROFILE_FIELDS" in globals() else bool(profile_details)
if profile_has_saved_data:
    show_profile_summary(profile_details)
    profile_scroll.pack_forget()
    profile_view.pack(fill="both", expand=True)
    set_profile_editable(False)
else:
    profile_view.pack_forget()
    profile_scroll.pack(fill="both", expand=True)
    set_profile_editable(True)
    edit_profile_button.configure(state="disabled")


# Curriculum Checklist Page
CurriculumFrame = customtkinter.CTkFrame(
    master=MainContent,
    fg_color="transparent"
)

CurriculumTitle = customtkinter.CTkLabel(
    master=CurriculumFrame,
    text="My Curriculum Checklist",
    font=("Segoe UI", 26, "bold"),
    text_color=COLORS["purple"]
)

CurriculumTitle.pack(
    anchor="w",
    pady=(10, 5)
)

CurriculumSubtitle = customtkinter.CTkLabel(
    master=CurriculumFrame,
    text=f"{program} - Complete Curriculum",
    font=("Segoe UI", 14),
    text_color=COLORS["muted"]
)

CurriculumSubtitle.pack(
    anchor="w",
    pady=(0, 20)
)

# Printable Curriculum Checklist Button
PrintCurriculumButton = create_styled_button(
    master=CurriculumFrame,
    text="Save Curriculum Checklist as PDF",
    height=36,
    fg_color=COLORS["purple"],
    hover_color=COLORS["sidebar_hover"],
    text_color="#FFFFFF",
    command=lambda: export_curriculum_checklist_pdf(
        get_student_curriculum_grades(user_id, program),
        full_name,
        student_id,
        program,
        studentDashboard,
        get_student_enrolled_date(user_id)
    )
)

PrintCurriculumButton.pack(
    anchor="e",
    pady=(0, 8)
)

ViewCurriculumButton = create_styled_button(
    master=CurriculumFrame,
    text="VIEW CURRICULUM CHECKLIST",
    height=36,
    fg_color=COLORS["purple_mid"],
    hover_color="#59436F",
    command=lambda: open_curriculum_checklist_preview(
        get_student_curriculum_grades(user_id, program),
        full_name,
        student_id,
        program,
        get_student_enrolled_date(user_id)
    )
)
ViewCurriculumButton.pack(anchor="e", pady=(0, 8))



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
            font=("Segoe UI", 16),
            text_color=COLORS["muted"]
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
            border_color=COLORS["gold"]
        )
        year_frame.pack(fill="x", padx=5, pady=8)

        customtkinter.CTkLabel(
            master=year_frame,
            text=year,
            font=("Segoe UI", 22, "bold"),
            text_color=COLORS["purple"]
        ).pack(anchor="w", padx=18, pady=(15, 7))

        year_total_units = 0

        for semester, semester_subjects in semesters.items():
            customtkinter.CTkLabel(
                master=year_frame,
                text=semester,
                font=("Segoe UI", 17, "bold"),
                text_color="#9A7612"
            ).pack(anchor="w", padx=20, pady=(12, 6))

            semester_units = sum(subject[3] for subject in semester_subjects)
            year_total_units += semester_units

            header_frame = customtkinter.CTkFrame(
                master=year_frame,
                fg_color="#EEE8F5",
                corner_radius=6
            )
            header_frame.pack(fill="x", padx=18, pady=(3, 4))
            header_frame.grid_columnconfigure(0, weight=1)
            header_frame.grid_columnconfigure(1, minsize=105)

            customtkinter.CTkLabel(
                master=header_frame,
                text="SUBJECT DETAILS",
                font=("Segoe UI", 12, "bold"),
                text_color=COLORS["purple"],
                anchor="w"
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=7)

            customtkinter.CTkLabel(
                master=header_frame,
                text="GRADE",
                font=("Segoe UI", 12, "bold"),
                text_color=COLORS["purple"],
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
                    fg_color=COLORS["surface_alt"],
                    corner_radius=6
                )
                subject_row.pack(fill="x", padx=18, pady=3)
                subject_row.grid_columnconfigure(0, weight=1)
                subject_row.grid_columnconfigure(1, minsize=105)

                customtkinter.CTkLabel(
                    master=subject_row,
                    text=subject_text,
                    font=("Segoe UI", 14),
                    text_color=COLORS["purple"],
                    justify="left",
                    anchor="w",
                    wraplength=520
                ).grid(row=0, column=0, sticky="ew", padx=10, pady=8)

                customtkinter.CTkLabel(
                    master=subject_row,
                    text=str(released_grade),
                    font=("Segoe UI", 16, "bold"),
                    text_color="#9A7612" if released_grade != "—" else COLORS["muted"],
                    anchor="center"
                ).grid(row=0, column=1, sticky="nsew", padx=5, pady=8)

            customtkinter.CTkLabel(
                master=year_frame,
                text=f"Semester Total: {semester_units} units",
                font=("Segoe UI", 13, "bold"),
                text_color="#555555"
            ).pack(anchor="e", padx=20, pady=(3, 8))

        customtkinter.CTkLabel(
            master=year_frame,
            text=f"TOTAL UNITS FOR {year.upper()}: {year_total_units}",
            font=("Segoe UI", 14, "bold"),
            text_color=COLORS["purple"]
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
        font=("Segoe UI", 22, "bold"),
        text_color="#000000"
    )
    title.pack(pady=(18, 5))

    student_details = customtkinter.CTkLabel(
        master=print_window,
        text=f"Student Name: {full_name}    Student ID: {student_id}    Program: {program}",
        font=("Segoe UI", 12),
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
            font=("Segoe UI", 17, "bold"),
            text_color="#000000"
        )
        year_label.pack(anchor="w", padx=5, pady=(12, 5))

        year_total_units = 0

        for semester, semester_subjects in semesters.items():
            semester_label = customtkinter.CTkLabel(
                master=printable_frame,
                text=semester,
                font=("Segoe UI", 13, "bold"),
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
                    font=("Segoe UI", 11, "bold"),
                    text_color="#000000",
                    fg_color="#EEE8F5",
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
                        font=("Segoe UI", 10),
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
                font=("Segoe UI", 10, "bold"),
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
            font=("Segoe UI", 12, "bold"),
            text_color="#000000"
        ).pack(anchor="e", padx=12, pady=(3, 10))

    close_button = create_styled_button(
        master=print_window,
        text="Close",
        width=110,
        fg_color=COLORS["purple"],
        hover_color=COLORS["sidebar_hover"],
        command=print_window.destroy
    )
    close_button.pack(pady=(5, 15))



# Enrollment Request Pages
from BE_EnrollmentRequests import (
    get_student_enrollment_context,
    get_student_enrollment_request_for_correction,
    submit_student_enrollment_request,
    get_student_enrollment_request_status,
    get_student_enrollment_history_grades,
    get_student_classification_eligibility,
)

EnrollmentFrame = customtkinter.CTkFrame(
    master=MainContent, fg_color="transparent"
)
EnrollmentStatusFrame = customtkinter.CTkFrame(
    master=MainContent, fg_color="transparent"
)
EAFFrame = customtkinter.CTkFrame(
    master=MainContent, fg_color="transparent"
)


def _hide_student_pages():
    for frame in (
        ProfileFrame, CurriculumFrame, EnrollmentFrame,
        EnrollmentStatusFrame, EAFFrame
    ):
        frame.pack_forget()
    for frame in (
        DashboardEyebrow, WelcomeLabel, SubtitleLabel, DashboardHero,
        CardsFrame, QuickActionsFrame, InstructionsCard
    ):
        frame.pack_forget()



def show_enrollment_page():
    _hide_student_pages()
    set_active_student_nav(EnrollmentButton)
    for widget in EnrollmentFrame.winfo_children():
        widget.destroy()
    EnrollmentFrame.pack(
        fill="both", expand=True, padx=8, pady=(8, 12)
    )

    customtkinter.CTkLabel(
        EnrollmentFrame, text="Apply for Enrollment",
        font=("Segoe UI", 26, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(10, 5))
    customtkinter.CTkLabel(
        EnrollmentFrame,
        text="Provide your previous-subject information for Registrar verification.",
        font=("Segoe UI", 14), text_color=COLORS["muted"]
    ).pack(anchor="w", pady=(0, 16))

    ok, context = get_student_enrollment_context(user_id)
    if not ok:
        customtkinter.CTkLabel(
            EnrollmentFrame, text=str(context),
            font=("Segoe UI", 14), text_color="#B00020"
        ).pack(anchor="w", pady=12)
        return

    current_period = context["current_period"]
    previous_period = context["previous_period"]
    existing = context["existing_request"]
    correction_data = None
    if existing and existing[2] == "For Correction":
        correction_ok, correction_data = get_student_enrollment_request_for_correction(
            user_id
        )
        if not correction_ok:
            customtkinter.CTkLabel(
                EnrollmentFrame, text=str(correction_data),
                font=("Segoe UI", 13), text_color="#B00020",
                wraplength=760, justify="left"
            ).pack(anchor="w", pady=10)
            return

    # Once a request exists, the single Enrollment page becomes its status tracker.
    if existing and existing[2] not in ("For Correction",):
        show_enrollment_status_page()
        return
    if not context.get("enrollment_open", False) and (
        not existing or existing[2] not in ("For Correction",)
    ):
        customtkinter.CTkLabel(
            EnrollmentFrame, text="ENROLLMENT IS CURRENTLY CLOSED",
            font=("Segoe UI", 20, "bold"), text_color="#B00020"
        ).pack(anchor="w", pady=(12, 8))
        customtkinter.CTkLabel(
            EnrollmentFrame,
            text="Please wait for the Registrar to open enrollment before submitting your request.",
            font=("Segoe UI", 14), text_color=COLORS["muted"],
            wraplength=700, justify="left"
        ).pack(anchor="w", pady=(0, 12))
        return
    customtkinter.CTkLabel(
        EnrollmentFrame,
        text=f"Current Academic Period: {current_period[1]} - {current_period[2]}",
        font=("Segoe UI", 15, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(0, 12))

    customtkinter.CTkLabel(
        EnrollmentFrame, text="YEAR-LEVEL CLASSIFICATION",
        font=("Segoe UI", 13, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(4, 5))
    saved_classification = (
        existing[5] if existing and len(existing) > 5 and existing[5]
        else context.get("recommended_classification") or year_level
    )
    aliases = {
        "first year": "1st Year", "1st year": "1st Year",
        "second year": "2nd Year", "2nd year": "2nd Year",
        "third year": "3rd Year", "3rd year": "3rd Year",
        "fourth year": "4th Year", "4th year": "4th Year",
        "irregular": "Irregular",
    }
    saved_classification = aliases.get(
        str(saved_classification or "").strip().casefold(),
        str(saved_classification or "").strip()
    )
    if saved_classification not in (
        "1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"
    ):
        saved_classification = "1st Year"
    if (
        not (existing and existing[2] == "For Correction")
        and context.get("open_year_levels")
        and saved_classification not in context["open_year_levels"]
    ):
        saved_classification = context["open_year_levels"][0]

    classification_status = customtkinter.CTkLabel(
        EnrollmentFrame, text="", font=("Segoe UI", 12),
        text_color=COLORS["muted"], justify="left", anchor="w",
        wraplength=760
    )

    def update_classification_feedback(selected):
        selected = str(selected or "").strip()
        enrollment_year = year_level if selected == "Irregular" else selected
        if (
            not (existing and existing[2] == "For Correction")
            and enrollment_year not in context.get("open_year_levels", ())
        ):
            classification_status.configure(
                text=f"Enrollment is not currently open for {selected}. Choose a year level opened by the Admin.",
                text_color="#B00020"
            )
            return
        eligible, details = get_student_classification_eligibility(user_id, selected)
        if not eligible:
            missing = details.get("missing", [])
            if details.get("error"):
                message = details["error"]
            else:
                preview = "\n".join(
                    f"• {item['subject_code']} - {item['subject_title']} "
                    f"({item['year_level']}, {item['semester']})"
                    for item in missing[:8]
                )
                extra = f"\n…and {len(missing) - 8} more subject(s)." if len(missing) > 8 else ""
                message = (
                    f"Not eligible yet: {len(missing)} required subject(s) "
                    "do not have released passing grades.\n" + preview + extra
                )
            classification_status.configure(text=message, text_color="#B00020")
            return
        if selected == "Irregular":
            message = (
                "Irregular classification selected. Earlier-year completion "
                "is not required; the Registrar will review your academic history."
            )
        elif details.get("total", 0):
            message = (
                "Eligible. All required subjects from earlier year levels "
                f"have released passing grades ({details['total']} subject(s) checked)."
            )
        else:
            message = "Eligible. No earlier-year subjects are required for this classification."
        classification_status.configure(text=message, text_color="#287A45")

    classification_menu = customtkinter.CTkOptionMenu(
        EnrollmentFrame,
        values=["1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"],
        width=260, height=40, fg_color=COLORS["purple"],
        button_color="#59436F", command=update_classification_feedback
    )
    classification_menu.set(saved_classification)
    classification_menu.pack(anchor="w", pady=(0, 12))
    classification_status.pack(anchor="w", pady=(5, 8))
    update_classification_feedback(saved_classification)

    # Make Registrar feedback visible beside the correction/resubmission form.
    if existing and existing[2] in ("For Correction",):
        feedback_card = customtkinter.CTkFrame(
            EnrollmentFrame, fg_color="#FFF8E1",
            corner_radius=10, border_width=1, border_color=COLORS["gold"]
        )
        feedback_card.pack(fill="x", pady=(0, 14))
        customtkinter.CTkLabel(
            feedback_card,
            text=f"RESUBMISSION REQUIRED — Previous status: {existing[2]}",
            font=("Segoe UI", 15, "bold"), text_color=COLORS["purple"],
            anchor="w"
        ).pack(anchor="w", padx=14, pady=(10, 4))
        customtkinter.CTkLabel(
            feedback_card,
            text=f"Registrar feedback: {existing[4] or 'No reason was provided.'}",
            font=("Segoe UI", 13), text_color="#6B4E00",
            justify="left", anchor="w", wraplength=760
        ).pack(anchor="w", padx=14, pady=(0, 10))

    if existing and existing[2] not in ("For Correction",):
        customtkinter.CTkLabel(
            EnrollmentFrame,
            text=f"You already submitted a request. Current status: {existing[2]}",
            font=("Segoe UI", 14, "bold"), text_color="#287A45"
        ).pack(anchor="w", pady=12)
        customtkinter.CTkLabel(
            EnrollmentFrame,
            text="Please check Enrollment Status for Registrar feedback.",
            font=("Segoe UI", 13), text_color=COLORS["muted"]
        ).pack(anchor="w")
        return

    if previous_period:
        previous_label = (
            f"Previous Period: {previous_period[1]} - {previous_period[2]}"
        )
    else:
        previous_label = "No previous academic period is recorded."
    if context.get("requires_manual_subject_history"):
        previous_label += (
            "\nNo previous subject records were found. List every subject you "
            "previously took so the Registrar can verify your academic history."
        )
    customtkinter.CTkLabel(
        EnrollmentFrame, text=previous_label,
        font=("Segoe UI", 13), text_color=COLORS["muted"],
        wraplength=760, justify="left"
    ).pack(anchor="w", pady=(0, 10))

    rows_frame = customtkinter.CTkScrollableFrame(
        EnrollmentFrame, fg_color="#FFFFFF", height=460, corner_radius=10
    )
    rows_frame.pack(fill="both", expand=True, pady=(0, 8))
    manual_rows = []
    additional_rows = []
    manual_mode = bool(context.get("requires_manual_subject_history"))

    customtkinter.CTkLabel(
        rows_frame,
        text=(
            "Enter the instructor for every recorded previous subject."
            if not manual_mode else
            "No previous subject records were found. Add each previous subject with its code, instructor, school year range, and semester."
        ),
        font=("Segoe UI", 12), text_color=COLORS["purple_mid"],
        wraplength=760, justify="left"
    ).pack(anchor="w", padx=10, pady=(10, 8))

    def delete_additional_subject_row(row_data):
        row_data["line_widget"].destroy()
        row_data["details_widget"].destroy()
        if row_data in additional_rows:
            additional_rows.remove(row_data)
        if row_data in manual_rows:
            manual_rows.remove(row_data)

    def add_manual_subject_row(initial=None):
        line = customtkinter.CTkFrame(rows_frame, fg_color=COLORS["surface_alt"], corner_radius=8)
        line.pack(fill="x", padx=10, pady=(8, 2))
        code_entry = customtkinter.CTkEntry(
            line, placeholder_text="Subject code", width=180, height=38
        )
        code_entry.pack(side="left", padx=8, pady=7)
        details = customtkinter.CTkFrame(rows_frame, fg_color="transparent")
        details.pack(fill="x", padx=18, pady=(0, 7))
        instructor_entry = customtkinter.CTkEntry(
            details, placeholder_text="Instructor full name", width=260, height=38
        )
        instructor_entry.pack(side="left", padx=(0, 7))
        start_year_entry = customtkinter.CTkEntry(
            details, placeholder_text="Start year", width=110, height=38
        )
        start_year_entry.pack(side="left", padx=(0, 4))
        customtkinter.CTkLabel(
            details, text="-", font=("Segoe UI", 16, "bold"),
            text_color=COLORS["purple"]
        ).pack(side="left", padx=3)
        end_year_entry = customtkinter.CTkEntry(
            details, placeholder_text="End year", width=110, height=38
        )
        end_year_entry.pack(side="left", padx=(4, 7))
        semester_menu = customtkinter.CTkOptionMenu(
            details,
            values=["First Semester", "Second Semester", "Summer"],
            width=180, height=38, fg_color=COLORS["purple"],
            button_color="#59436F"
        )
        semester_menu.set("First Semester")
        semester_menu.pack(side="left")
        if initial:
            code_entry.insert(0, initial[1] or "")
            instructor_entry.insert(0, initial[3] or "")
            school_year = str(initial[4] or "")
            if "-" in school_year:
                start_value, end_value = school_year.split("-", 1)
                start_year_entry.insert(0, start_value.strip())
                end_year_entry.insert(0, end_value.strip())
            if initial[5] in ("First Semester", "Second Semester", "Summer"):
                semester_menu.set(initial[5])

        row_data = {
            "line_widget": line,
            "details_widget": details,
            "subject_code_widget": code_entry,
            "instructor_widget": instructor_entry,
            "school_year_start_widget": start_year_entry,
            "school_year_end_widget": end_year_entry,
            "semester_widget": semester_menu,
        }
        manual_rows.append(row_data)
        additional_rows.append(row_data)
        create_styled_button(
            line, text="REMOVE", height=30,
            fg_color="#8B3030", hover_color="#702424",
            text_color="#FFFFFF",
            command=lambda target=row_data: delete_additional_subject_row(target)
        ).pack(side="right", padx=8)

    saved_subject_rows = (
        correction_data.get("subjects", []) if correction_data else []
    )
    saved_instructors = {
        row[0]: row[3] for row in saved_subject_rows if row[0] is not None
    }
    saved_additional_rows = [
        row for row in saved_subject_rows if row[0] is None
    ]

    if not manual_mode:
        for subject in context.get("previous_subjects", []):
            line = customtkinter.CTkFrame(
                rows_frame, fg_color=COLORS["surface_alt"], corner_radius=8
            )
            line.pack(fill="x", padx=10, pady=6)
            customtkinter.CTkLabel(
                line, text=f"{subject[1]} - {subject[2]}",
                font=("Segoe UI", 13, "bold"), text_color=COLORS["purple"],
                anchor="w", wraplength=390
            ).pack(side="left", fill="x", expand=True, padx=10, pady=8)
            instructor = customtkinter.CTkEntry(
                line, placeholder_text="Previous instructor name",
                width=245, height=36
            )
            saved_instructor = saved_instructors.get(subject[0], "")
            if saved_instructor:
                instructor.insert(0, saved_instructor)
            instructor.pack(side="right", padx=10, pady=6)
            manual_rows.append({
                "previous_student_subject_id": subject[0],
                "instructor_widget": instructor
            })
        for saved_row in saved_additional_rows:
            add_manual_subject_row(saved_row)
    else:
        if saved_subject_rows:
            for saved_row in saved_subject_rows:
                add_manual_subject_row(saved_row)
        else:
            add_manual_subject_row()

    # Keep the action buttons outside the scrollable subject list so they
    # remain visible even when the student has many previous subjects.
    action_frame = customtkinter.CTkFrame(
        EnrollmentFrame, fg_color="transparent"
    )
    action_frame.pack(fill="x", pady=(0, 10))

    if manual_mode or (existing and existing[2] == "For Correction"):
        add_subject_button = create_styled_button(
            action_frame, text="ADD SUBJECT", height=44,
            fg_color=COLORS["purple"], hover_color=COLORS["sidebar_hover"],
            command=add_manual_subject_row
        )
        add_subject_button.pack(side="left", pady=4)

    submission_in_progress = False

    def submit_request():
        nonlocal submission_in_progress
        if submission_in_progress:
            return

        selected_type = classification_menu.get().strip()
        entries = []
        for row in manual_rows:
            if "previous_student_subject_id" in row:
                entries.append({
                    "previous_student_subject_id": row["previous_student_subject_id"],
                    "instructor": row["instructor_widget"].get().strip()
                })
            else:
                entries.append({
                    "subject_code": row["subject_code_widget"].get().strip(),
                    "instructor": row["instructor_widget"].get().strip(),
                    "school_year_start": row["school_year_start_widget"].get().strip(),
                    "school_year_end": row["school_year_end_widget"].get().strip(),
                    "semester": row["semester_widget"].get().strip(),
                })
        confirmed = messagebox.askyesno(
            "Confirm Enrollment Request",
            "Submit your previous-subject details for Registrar verification?",
            parent=studentDashboard
        )
        if not confirmed:
            return

        # Prevent repeated clicks while the database submission is in progress.
        submission_in_progress = True
        submit_button.configure(state="disabled")
        success, result = submit_student_enrollment_request(
            user_id, selected_type, entries
        )
        if not success:
            submission_in_progress = False
            submit_button.configure(state="normal")
            messagebox.showerror("Unable to Submit", str(result), parent=studentDashboard)
            return
        messagebox.showinfo(
            "Request Submitted",
            f"Enrollment request #{result['request_id']} submitted.\\nStatus: Pending Verification",
            parent=studentDashboard
        )
        show_enrollment_page()

    submit_button = create_styled_button(
        action_frame,
        text=("RESUBMIT CORRECTED REQUEST" if existing and existing[2] in
              ("For Correction",) else "SUBMIT ENROLLMENT REQUEST"),
        height=46, fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
        text_color="#111111", command=submit_request
    )
    submit_button.pack(side="right", pady=4)



def show_enrollment_status_page():
    _hide_student_pages()
    set_active_student_nav(EnrollmentButton)
    for widget in EnrollmentStatusFrame.winfo_children():
        widget.destroy()
    EnrollmentStatusFrame.pack(fill="both", expand=True)
    status_content = customtkinter.CTkFrame(
        EnrollmentStatusFrame, fg_color="transparent", corner_radius=0
    )
    status_content.pack(fill="both", expand=True)
    customtkinter.CTkLabel(
        status_content, text="Enrollment Status",
        font=("Segoe UI", 26, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(10, 18))

    status = get_student_enrollment_request_status(user_id)
    if not status:
        status_text = "No enrollment request submitted for the current academic period."
        details = ""
    else:
        enrollment_status = status[8] or "Not yet created"
        status_text = (
            f"Enrollment Status: {enrollment_status}\n"
            f"Enrollment Request Status: {status[2]}"
        )
        details = (
            f"Academic Period: {status[6]} - {status[7]}\n"
            f"Submitted: {status[3] or '—'}\n"
            f"Last Reviewed: {status[4] or '—'}\n"
            f"Review Notes: {status[5] or 'None'}"
        )
    status_card = customtkinter.CTkFrame(
        status_content, fg_color="#FFFFFF",
        corner_radius=12, border_width=1, border_color=COLORS["gold"]
    )
    status_card.pack(fill="x", pady=8)
    customtkinter.CTkLabel(
        status_card, text=status_text,
        font=("Segoe UI", 19, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", padx=20, pady=(18, 10))
    customtkinter.CTkLabel(
        status_card, text=details,
        font=("Segoe UI", 14), text_color="#555555",
        justify="left", anchor="w"
    ).pack(anchor="w", padx=20, pady=(0, 18))
    if status and status[2] == "For Correction":
        create_styled_button(
            status_card, text="CORRECT ENROLLMENT REQUEST",
            height=38, fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
            text_color="#111111", command=show_enrollment_page
        ).pack(anchor="e", padx=18, pady=(0, 14))

    approval_ok, approval_data = get_student_subject_approval(user_id)
    if not approval_ok:
        customtkinter.CTkLabel(
            status_content, text=str(approval_data),
            font=("Segoe UI", 13), text_color="#B00020",
            wraplength=850
        ).pack(anchor="w", pady=(12, 5))
    elif approval_data:
        approval_card = customtkinter.CTkFrame(
            status_content, fg_color="#FFFFFF",
            corner_radius=12, border_width=1, border_color=COLORS["gold"]
        )
        approval_card.pack(fill="x", pady=(14, 8))
        customtkinter.CTkLabel(
            approval_card, text="SUBJECT APPROVAL",
            font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
        ).pack(anchor="w", padx=16, pady=(14, 4))
        customtkinter.CTkLabel(
            approval_card,
            text=(
                f"Academic Period: {approval_data['school_year']} - "
                f"{approval_data['semester']}\n"
                f"Assigned Section: {approval_data['section_name']}\n"
                "Review each subject. Checked means ACCEPT; unchecked means REJECT. "
                "Only accepted subjects will proceed to EAF processing."
            ),
            font=("Segoe UI", 12), text_color="#555555",
            justify="left", anchor="w", wraplength=800
        ).pack(anchor="w", padx=16, pady=(0, 10))

        if approval_data["status"] == "Pending":
            decision_widgets = []
            for item in approval_data["items"]:
                item_id, curriculum_id, code, title, units, decision = item
                subject_row = customtkinter.CTkFrame(
                    approval_card, fg_color=COLORS["surface_alt"], corner_radius=8
                )
                subject_row.pack(fill="x", padx=14, pady=4)
                accepted_checkbox = customtkinter.CTkCheckBox(
                    subject_row,
                    text=f"{code} - {title} ({units} units)  |  I ACCEPT this subject",
                    font=("Segoe UI", 12), text_color=COLORS["purple"],
                    fg_color=COLORS["purple"], hover_color="#59436F"
                )
                accepted_checkbox.pack(anchor="w", padx=10, pady=9)
                decision_widgets.append((item_id, accepted_checkbox))

            def submit_subject_decisions():
                decisions = {
                    item_id: (
                        "Accepted" if checkbox.get() else "Rejected"
                    )
                    for item_id, checkbox in decision_widgets
                }
                accepted_count = sum(
                    decision == "Accepted" for decision in decisions.values()
                )
                if accepted_count == 0:
                    messagebox.showwarning(
                        "Subject Approval",
                        "Please accept at least one subject. If you reject all subjects, EAF processing cannot continue.",
                        parent=studentDashboard
                    )
                    return
                confirm_dialog = customtkinter.CTkToplevel(studentDashboard)
                confirm_dialog.title("Confirm Subject Decisions")
                confirm_dialog.geometry("470x230")
                confirm_dialog.resizable(False, False)
                confirm_dialog.transient(studentDashboard)
                confirm_dialog.grab_set()
                customtkinter.CTkLabel(
                    confirm_dialog,
                    text="Proceed with your subject decisions?",
                    font=("Segoe UI", 18, "bold"),
                    text_color=COLORS["purple"]
                ).pack(anchor="w", padx=24, pady=(24, 8))
                customtkinter.CTkLabel(
                    confirm_dialog,
                    text=(
                        "Your Accept/Reject decisions will be submitted as final. "
                        "You cannot change them after proceeding."
                    ),
                    font=("Segoe UI", 12), text_color=COLORS["muted"],
                    wraplength=420, justify="left"
                ).pack(anchor="w", padx=24, pady=(0, 18))
                confirmation = {"proceed": False}
                decision_buttons = customtkinter.CTkFrame(
                    confirm_dialog, fg_color="transparent"
                )
                decision_buttons.pack(fill="x", padx=24, pady=(0, 20))

                def cancel_subject_submission():
                    confirmation["proceed"] = False
                    confirm_dialog.destroy()

                def proceed_subject_submission():
                    confirmation["proceed"] = True
                    confirm_dialog.destroy()

                create_styled_button(
                    decision_buttons, text="PROCEED", width=150, height=40,
                    fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
                    text_color="#111111", command=proceed_subject_submission
                ).pack(side="right", padx=(8, 0))
                create_styled_button(
                    decision_buttons, text="CANCEL", width=130, height=40,
                    fg_color=COLORS["muted"], hover_color="#5F5F5F",
                    text_color="white", command=cancel_subject_submission
                ).pack(side="right")
                confirm_dialog.protocol("WM_DELETE_WINDOW", cancel_subject_submission)
                studentDashboard.wait_window(confirm_dialog)
                if not confirmation["proceed"]:
                    return
                saved, result = submit_student_subject_approval(
                    user_id, decisions
                )
                if not saved:
                    messagebox.showerror(
                        "Subject Approval", str(result),
                        parent=studentDashboard
                    )
                    return
                messagebox.showinfo(
                    "Approval Submitted",
                    f"{result['message']}\n"
                    f"Accepted: {result['accepted_count']}\n"
                    f"Rejected: {result['rejected_count']}",
                    parent=studentDashboard
                )
                show_enrollment_status_page()

            create_styled_button(
                approval_card, text="SUBMIT FOR EAF PROCESSING",
                height=40, fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
                text_color="#111111", command=submit_subject_decisions
            ).pack(anchor="e", padx=14, pady=(10, 14))
        else:
            accepted_count = sum(
                item[5] == "Accepted" for item in approval_data["items"]
            )
            rejected_count = sum(
                item[5] == "Rejected" for item in approval_data["items"]
            )
            customtkinter.CTkLabel(
                approval_card,
                text=(
                    f"APPROVAL SUBMITTED — {approval_data['submitted_at'] or 'Submitted'}\n"
                    f"Accepted subjects: {accepted_count}  |  "
                    f"Rejected subjects: {rejected_count}\n"
                    "Accepted subjects are queued for EAF processing. "
                    "Your section is confirmed."
                ),
                font=("Segoe UI", 13, "bold"), text_color="#287A45",
                justify="left", anchor="w"
            ).pack(anchor="w", padx=16, pady=(4, 14))

    customtkinter.CTkLabel(
        status_content, text="Previous Subjects and Grades",
        font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(18, 8))
    history_rows = get_student_enrollment_history_grades(user_id)
    if not history_rows:
        customtkinter.CTkLabel(
            status_content,
            text="No previous-subject grade records are available yet.",
            font=("Segoe UI", 13), text_color=COLORS["muted"]
        ).pack(anchor="w", pady=5)
    else:
        history_frame = customtkinter.CTkScrollableFrame(
            status_content, fg_color="#FFFFFF", height=230,
            corner_radius=10
        )
        history_frame.pack(fill="both", expand=True, pady=(0, 12))
        for code, title, instructor, grade, encoded_at, request_status, grade_released in history_rows:
            grade_text = grade if grade else "Awaiting Registrar Encoding"
            if not grade:
                grade_state = "Not yet encoded"
            elif grade_released:
                grade_state = "RELEASED"
            else:
                grade_state = "UNRELEASED — for Program Chair verification"
            card = customtkinter.CTkFrame(
                history_frame, fg_color=COLORS["surface_alt"], corner_radius=8
            )
            card.pack(fill="x", padx=7, pady=5)
            customtkinter.CTkLabel(
                card, text=f"{code} — {title}",
                font=("Segoe UI", 14, "bold"), text_color=COLORS["purple"],
                anchor="w"
            ).pack(anchor="w", padx=12, pady=(8, 2))
            customtkinter.CTkLabel(
                card,
                text=f"Previous Instructor: {instructor or 'Not provided'}\nGrade: {grade_text}  •  {grade_state}",
                font=("Segoe UI", 12), text_color="#555555",
                justify="left", anchor="w"
            ).pack(anchor="w", padx=12, pady=(0, 8))

    # Current EAF: show only when its academic period matches the current request.
    eaf_ok, eaf_data = get_student_released_eaf(user_id)
    if not eaf_ok:
        customtkinter.CTkLabel(
            status_content, text=str(eaf_data),
            font=("Segoe UI", 13), text_color="#B00020",
            wraplength=850
        ).pack(anchor="w", pady=5)
    elif (
        status and eaf_data
        and eaf_data["enrollment"][5] == status[6]
        and eaf_data["enrollment"][6] == status[7]
    ):
        released_enrollment = eaf_data["enrollment"]
        customtkinter.CTkLabel(
            status_content, text="Current Registration Form / EAF",
            font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
        ).pack(anchor="w", pady=(18, 8))
        eaf_summary = (
            f"EAF Number: {eaf_data['eaf_number']}\n"
            f"School Year: {released_enrollment[5]}  |  Semester: {released_enrollment[6]}\n"
            f"Enrollment Status: {released_enrollment[7]}\n"
            f"Total Subjects: {len(eaf_data['subjects'])}  |  Fee Items: {len(eaf_data['fee_items'])}"
        )
        customtkinter.CTkLabel(
            status_content, text=eaf_summary,
            font=("Segoe UI", 14), text_color=COLORS["purple"],
            justify="left", anchor="w"
        ).pack(anchor="w", pady=8)
        create_styled_button(
            status_content, text="OPEN / PRINT CURRENT EAF",
            height=42, fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
            text_color="#111111",
            command=lambda: open_eaf_print_preview(eaf_data)
        ).pack(anchor="w", pady=8)
        create_styled_button(
            status_content, text="SAVE CURRENT EAF AS PDF",
            height=38, fg_color=COLORS["purple"], hover_color=COLORS["sidebar_hover"],
            text_color="#FFFFFF",
            command=lambda: export_eaf_pdf(eaf_data, status_content)
        ).pack(anchor="w", pady=(0, 8))

def show_released_eaf_page():
    _hide_student_pages()
    set_active_student_nav(EAFButton)
    for widget in EAFFrame.winfo_children():
        widget.destroy()
    EAFFrame.pack(fill="both", expand=True)

    DashboardButton.configure(fg_color="transparent", text_color="#FFFFFF")
    ProfileButton.configure(fg_color="transparent", text_color="#FFFFFF")
    EnrollmentButton.configure(fg_color="transparent", text_color="#FFFFFF")
    CurriculumButton.configure(fg_color="transparent", text_color="#FFFFFF")
    EAFButton.configure(fg_color=COLORS["gold"], text_color="#252525")

    customtkinter.CTkLabel(
        EAFFrame, text="My EAF / Registration Forms",
        font=("Segoe UI", 25, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(10, 8))

    ok, data = get_student_released_eaf(user_id)
    if not ok:
        customtkinter.CTkLabel(
            EAFFrame, text=str(data), font=("Segoe UI", 14),
            text_color="#B00020", wraplength=850
        ).pack(anchor="w", pady=8)
    elif not data:
        customtkinter.CTkLabel(
            EAFFrame,
            text="Your current EAF has not been released yet. Released forms will appear here.",
            font=("Segoe UI", 14), text_color=COLORS["muted"],
            wraplength=850, justify="left"
        ).pack(anchor="w", pady=8)
    else:
        enrollment = data["enrollment"]
        summary = (
            f"EAF Number: {data['eaf_number']}\n"
            f"School Year: {enrollment[5]}  |  Semester: {enrollment[6]}\n"
            f"Enrollment Status: {enrollment[7]}\n"
            f"Total Subjects: {len(data['subjects'])}  |  Fee Items: {len(data['fee_items'])}"
        )
        customtkinter.CTkLabel(
            EAFFrame, text="Current Released EAF",
            font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
        ).pack(anchor="w", pady=(12, 4))
        customtkinter.CTkLabel(
            EAFFrame, text=summary, font=("Segoe UI", 15),
            text_color=COLORS["purple"], justify="left", anchor="w"
        ).pack(anchor="w", pady=8)
        create_styled_button(
            EAFFrame, text="OPEN / PRINT CURRENT EAF",
            height=42, fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
            text_color="#111111",
            command=lambda: open_eaf_print_preview(data)
        ).pack(anchor="w", pady=(4, 14))
        create_styled_button(
            EAFFrame, text="SAVE CURRENT EAF AS PDF",
            height=38, fg_color=COLORS["purple"], hover_color=COLORS["sidebar_hover"],
            text_color="#FFFFFF",
            command=lambda: export_eaf_pdf(data, EAFFrame)
        ).pack(anchor="w", pady=(0, 14))

    customtkinter.CTkLabel(
        EAFFrame, text="Recent Released EAFs",
        font=("Segoe UI", 18, "bold"), text_color=COLORS["purple"]
    ).pack(anchor="w", pady=(14, 8))
    recent_ok, recent_rows = get_student_recent_released_eafs(user_id, limit=10)
    if not recent_ok:
        customtkinter.CTkLabel(
            EAFFrame, text=str(recent_rows),
            font=("Segoe UI", 13), text_color="#B00020",
            wraplength=850
        ).pack(anchor="w", pady=5)
    elif not recent_rows:
        customtkinter.CTkLabel(
            EAFFrame, text="No previously released EAF records.",
            font=("Segoe UI", 13), text_color=COLORS["muted"]
        ).pack(anchor="w", pady=5)
    else:
        recent_frame = customtkinter.CTkScrollableFrame(
            EAFFrame, fg_color="#FFFFFF", height=260, corner_radius=10
        )
        recent_frame.pack(fill="both", expand=True, pady=(0, 12))
        for enrollment_id, assessment_id, school_year, semester, released_at in recent_rows:
            recent_card = customtkinter.CTkFrame(
                recent_frame, fg_color=COLORS["surface_alt"], corner_radius=8
            )
            recent_card.pack(fill="x", padx=7, pady=5)
            eaf_number = f"MPC-EAF-{assessment_id:06d}"
            customtkinter.CTkLabel(
                recent_card,
                text=f"{eaf_number}  |  {school_year} - {semester}",
                font=("Segoe UI", 14, "bold"), text_color=COLORS["purple"],
                anchor="w"
            ).pack(anchor="w", padx=12, pady=(8, 2))
            customtkinter.CTkLabel(
                recent_card, text=f"Released: {released_at or '—'}",
                font=("Segoe UI", 12), text_color="#666666",
                anchor="w"
            ).pack(anchor="w", padx=12, pady=(0, 5))

            def open_recent_eaf(target_enrollment_id=enrollment_id):
                detail_ok, detail_data = get_student_released_eaf(
                    user_id, target_enrollment_id
                )
                if not detail_ok:
                    messagebox.showerror(
                        "Unable to Open EAF", str(detail_data),
                        parent=studentDashboard
                    )
                    return
                if not detail_data:
                    messagebox.showinfo(
                        "EAF Not Available",
                        "This released EAF could not be found.",
                        parent=studentDashboard
                    )
                    return
                open_eaf_print_preview(detail_data)

            create_styled_button(
                recent_card, text="VIEW / PRINT",
                height=32, fg_color=COLORS["purple"],
                hover_color=COLORS["sidebar_hover"], text_color="#FFFFFF",
                command=open_recent_eaf
            ).pack(side="left", padx=(12, 6), pady=(0, 8))
            def save_recent_eaf_pdf(target_enrollment_id=enrollment_id):
                detail_ok, detail_data = get_student_released_eaf(
                    user_id, target_enrollment_id
                )
                if not detail_ok or not detail_data:
                    messagebox.showerror(
                        "Unable to Export EAF",
                        str(detail_data) if not detail_ok else "This released EAF could not be found.",
                        parent=studentDashboard
                    )
                    return
                export_eaf_pdf(detail_data, studentDashboard)

            create_styled_button(
                recent_card, text="SAVE PDF",
                height=32, fg_color=COLORS["gold"], hover_color=COLORS["gold_hover"],
                text_color="#111111", command=save_recent_eaf_pdf
            ).pack(side="right", padx=12, pady=(0, 8))


# Show Dashboard Page
def show_dashboard_page():
    _hide_student_pages()
    set_active_student_nav(DashboardButton)

    DashboardEyebrow.pack(anchor="w", pady=(4, 6))
    WelcomeLabel.pack(anchor="w", pady=(0, 4))
    SubtitleLabel.pack(anchor="w", pady=(0, 16))
    DashboardHero.pack(fill="x", pady=(0, 17))
    CardsFrame.pack(fill="x", pady=(0, 17))
    QuickActionsFrame.pack(fill="x", pady=(0, 17))
    InstructionsCard.pack(fill="both", expand=True, pady=(0, 8))

    DashboardButton.configure(
        fg_color=COLORS["gold"],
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
    set_active_student_nav(CurriculumButton)
    EAFButton.configure(fg_color="transparent", text_color="#FFFFFF")

    WelcomeLabel.pack_forget()
    SubtitleLabel.pack_forget()
    CardsFrame.pack_forget()
    InstructionsCard.pack_forget()
    ProfileFrame.pack_forget()
    EnrollmentFrame.pack_forget()
    EnrollmentStatusFrame.pack_forget()
    EAFFrame.pack_forget()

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
        fg_color=COLORS["gold"],
        text_color="#252525"
    )


# Show Profile Page
def show_profile_page():
    set_active_student_nav(ProfileButton)
    EAFButton.configure(fg_color="transparent", text_color="#FFFFFF")

    WelcomeLabel.pack_forget()
    SubtitleLabel.pack_forget()
    CardsFrame.pack_forget()
    InstructionsCard.pack_forget()
    CurriculumFrame.pack_forget()
    EnrollmentFrame.pack_forget()
    EnrollmentStatusFrame.pack_forget()
    EAFFrame.pack_forget()

    ProfileFrame.pack(fill="both", expand=True)

    DashboardButton.configure(
        fg_color="transparent",
        text_color="#FFFFFF"
    )

    ProfileButton.configure(
        fg_color=COLORS["gold"],
        text_color="#252525"
    )
    
    CurriculumButton.configure(
    fg_color="transparent",
    text_color="#FFFFFF"
    )


# Sidebar navigation callbacks are bound with their active-state handlers.

maximize_window(studentDashboard)
studentDashboard.mainloop()