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
    student_window.geometry("1050x650")
    student_window.minsize(850, 500)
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
        text="Search and sort students under your assigned program",
        font=("Arial", 13),
        text_color="#6B587D"
    )
    subtitle.pack(anchor="w", padx=25, pady=(0, 15))

    controls = ctk.CTkFrame(
        student_window,
        fg_color="transparent"
    )
    controls.pack(fill="x", padx=20, pady=(0, 12))
    controls.grid_columnconfigure(0, weight=3)
    controls.grid_columnconfigure(1, weight=1)
    controls.grid_columnconfigure(2, weight=1)

    search_entry = ctk.CTkEntry(
        controls,
        placeholder_text="Search Student ID, name, email, program, or year level...",
        height=38
    )
    search_entry.grid(row=0, column=0, padx=(0, 8), sticky="ew")

    sort_menu = ctk.CTkOptionMenu(
        controls,
        values=["Full Name", "Student ID", "Program", "Year Level"],
        height=38,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    sort_menu.grid(row=0, column=1, padx=4, sticky="ew")
    sort_menu.set("Full Name")

    order_menu = ctk.CTkOptionMenu(
        controls,
        values=["Ascending", "Descending"],
        height=38,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    order_menu.grid(row=0, column=2, padx=(8, 0), sticky="ew")
    order_menu.set("Ascending")

    table = ctk.CTkScrollableFrame(
        student_window,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    table.pack(fill="both", expand=True, padx=20, pady=(0, 10))

    columns = [
        ("Student ID", 140),
        ("Full Name", 220),
        ("Email", 280),
        ("Program", 130),
        ("Year Level", 130)
    ]

    try:
        students = get_program_students(program_code)
    except Exception as error:
        messagebox.showerror(
            "Student List Error",
            f"Unable to load students: {error}",
            parent=student_window
        )
        return

    result_count = ctk.CTkLabel(
        student_window,
        text="",
        font=("Arial", 11),
        text_color="#6B587D"
    )
    result_count.pack(anchor="w", padx=25, pady=(0, 12))

    sort_indexes = {
        "Student ID": 0,
        "Full Name": 1,
        "Program": 3,
        "Year Level": 4
    }

    def render_students(_value=None):
        for widget in table.winfo_children():
            widget.destroy()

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

        query = search_entry.get().strip().casefold()
        filtered_students = [
            student for student in students
            if not query or any(
                query in str(value if value is not None else "").casefold()
                for value in student
            )
        ]

        sort_index = sort_indexes[sort_menu.get()]
        filtered_students.sort(
            key=lambda student: str(
                student[sort_index] if student[sort_index] is not None else ""
            ).casefold(),
            reverse=(order_menu.get() == "Descending")
        )

        result_count.configure(
            text=f"Showing {len(filtered_students)} of {len(students)} students"
        )

        if not filtered_students:
            empty_label = ctk.CTkLabel(
                table,
                text="No matching students found.",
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

        for row_index, student in enumerate(filtered_students, start=1):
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

    search_entry.bind("<KeyRelease>", render_students)
    sort_menu.configure(command=render_students)
    order_menu.configure(command=render_students)
    render_students()

def get_program_students_for_selection(program_code):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                s.student_record_id,
                s.student_id,
                u.full_name,
                s.year_level
            FROM students s
            JOIN users u ON s.user_id = u.user_id
            WHERE u.role = 'Student'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
            ORDER BY u.full_name COLLATE NOCASE
        """, (program_code,))
        return cursor.fetchall()
    finally:
        connection.close()


def get_academic_periods():
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT academic_period_id, school_year, semester
            FROM academic_periods
            ORDER BY academic_period_id DESC
        """)
        return cursor.fetchall()
    finally:
        connection.close()


def open_subject_selection_window():
    from BE_ProgramChair import (
        get_curriculum_with_prerequisites,
        save_student_enrollment
    )

    students = get_program_students_for_selection(program_code)
    periods = get_academic_periods()

    if not students:
        messagebox.showinfo(
            "Subject Selection",
            "No students found under your assigned program.",
            parent=app
        )
        return

    if not periods:
        messagebox.showerror(
            "Subject Selection",
            "No academic period is available. Please set up an academic period first.",
            parent=app
        )
        return

    selection_window = ctk.CTkToplevel(app)
    selection_window.title("Program Chair - Subject Selection")
    selection_window.geometry("1000x700")
    selection_window.minsize(850, 600)
    selection_window.configure(fg_color="#F6F3F8")
    selection_window.grab_set()

    heading = ctk.CTkLabel(
        selection_window,
        text="Subject Selection",
        font=("Arial", 25, "bold"),
        text_color="#352447"
    )
    heading.pack(anchor="w", padx=25, pady=(20, 5))

    subtitle = ctk.CTkLabel(
        selection_window,
        text=f"Prepare subject enrollment for {program_code} students",
        font=("Arial", 13),
        text_color="#6B587D"
    )
    subtitle.pack(anchor="w", padx=25, pady=(0, 15))

    controls = ctk.CTkFrame(
        selection_window,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    controls.pack(fill="x", padx=20, pady=(0, 12))
    controls.grid_columnconfigure((0, 1), weight=1)

    student_labels = [
        f"{student[1]} | {student[2]} | {student[3]}"
        for student in students
    ]
    student_lookup = {
        label: student
        for label, student in zip(student_labels, students)
    }

    period_labels = [
        f"{period[1]} - {period[2]}"
        for period in periods
    ]
    period_lookup = {
        label: period[0]
        for label, period in zip(period_labels, periods)
    }

    ctk.CTkLabel(
        controls,
        text="Select Student",
        font=("Arial", 12, "bold"),
        text_color="#352447"
    ).grid(row=0, column=0, sticky="w", padx=15, pady=(12, 4))

    student_menu = ctk.CTkOptionMenu(
        controls,
        values=student_labels,
        width=400,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    student_menu.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 12))

    ctk.CTkLabel(
        controls,
        text="Academic Period",
        font=("Arial", 12, "bold"),
        text_color="#352447"
    ).grid(row=0, column=1, sticky="w", padx=15, pady=(12, 4))

    period_menu = ctk.CTkOptionMenu(
        controls,
        values=period_labels,
        width=300,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    period_menu.grid(row=1, column=1, sticky="ew", padx=15, pady=(0, 12))

    student_menu.set(student_labels[0])
    period_menu.set(period_labels[0])

    subject_heading = ctk.CTkLabel(
        selection_window,
        text="Available Curriculum Subjects",
        font=("Arial", 17, "bold"),
        text_color="#352447"
    )
    subject_heading.pack(anchor="w", padx=25, pady=(3, 7))

    subject_frame = ctk.CTkScrollableFrame(
        selection_window,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    subject_frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))

    selection_hint = ctk.CTkLabel(
        selection_window,
        text="Choose the subjects to include in this student's enrollment.",
        font=("Arial", 11),
        text_color="#6B587D"
    )
    selection_hint.pack(anchor="w", padx=25, pady=(0, 5))

    total_units_label = ctk.CTkLabel(
        selection_window,
        text="Selected Units: 0",
        font=("Arial", 13, "bold"),
        text_color="#352447"
    )
    total_units_label.pack(anchor="w", padx=25, pady=(0, 8))

    subject_checkboxes = []

    def update_selected_units():
        total_units = sum(
            subject["units"]
            for subject, checkbox in subject_checkboxes
            if checkbox.get()
        )
        total_units_label.configure(
            text=f"Selected Units: {total_units}"
        )

    def load_subjects_for_student():
        for widget in subject_frame.winfo_children():
            widget.destroy()
        subject_checkboxes.clear()
        total_units_label.configure(text="Selected Units: 0")

        selected_student = student_lookup[student_menu.get()]
        student_record_id = selected_student[0]

        success, subjects = get_curriculum_with_prerequisites(
            user_id,
            student_record_id
        )

        if not success:
            ctk.CTkLabel(
                subject_frame,
                text=str(subjects),
                text_color="#B00020",
                font=("Arial", 13)
            ).pack(padx=15, pady=20)
            return

        if not subjects:
            ctk.CTkLabel(
                subject_frame,
                text="No curriculum subjects found.",
                text_color="#6B587D",
                font=("Arial", 13)
            ).pack(padx=15, pady=20)
            return

        for subject in subjects:
            prerequisite = subject.get("prerequisite") or "None"
            corequisite = subject.get("corequisite") or "None"
            label = (
                f"{subject['subject_code']} - {subject['subject_title']} "
                f"({subject['units']} units) | "
                f"{subject['year_level']} - {subject['semester']}\n"
                f"Prerequisite: {prerequisite} | Corequisite: {corequisite}"
            )

            checkbox = ctk.CTkCheckBox(
                subject_frame,
                text=label,
                font=("Arial", 12),
                text_color="#352447",
                fg_color="#352447",
                hover_color="#59436F",
                command=update_selected_units
            )
            checkbox.pack(anchor="w", fill="x", padx=12, pady=7)
            subject_checkboxes.append((subject, checkbox))

    student_menu.configure(command=lambda _value: load_subjects_for_student())
    load_subjects_for_student()

    def save_selection():
        selected_student = student_lookup[student_menu.get()]
        student_record_id = selected_student[0]
        academic_period_id = period_lookup[period_menu.get()]

        selected_ids = [
            subject["curriculum_subject_id"]
            for subject, checkbox in subject_checkboxes
            if checkbox.get()
        ]

        if not selected_ids:
            messagebox.showwarning(
                "Subject Selection",
                "Please select at least one subject.",
                parent=selection_window
            )
            return

        confirmed = messagebox.askyesno(
            "Confirm Enrollment",
            "Save the selected subjects and create this student's enrollment "
            "with status 'For Assessment'?",
            parent=selection_window
        )
        if not confirmed:
            return

        success, result = save_student_enrollment(
            user_id,
            student_record_id,
            academic_period_id,
            selected_ids
        )

        if not success:
            messagebox.showerror(
                "Unable to Save",
                str(result),
                parent=selection_window
            )
            return

        messagebox.showinfo(
            "Enrollment Saved",
            f"Enrollment #{result['enrollment_id']} created successfully.\n"
            f"Selected subjects: {len(result['selected_subjects'])}\n"
            f"Total units: {result['total_units']}\n"
            f"Status: {result['status']}",
            parent=selection_window
        )
        selection_window.destroy()

    button_row = ctk.CTkFrame(
        selection_window,
        fg_color="transparent"
    )
    button_row.pack(fill="x", padx=20, pady=(0, 18))

    save_button = ctk.CTkButton(
        button_row,
        text="Save Subject Selection",
        height=40,
        fg_color="#352447",
        hover_color="#59436F",
        command=save_selection
    )
    save_button.pack(side="right", padx=(8, 0))

    close_button = ctk.CTkButton(
        button_row,
        text="Close",
        height=40,
        fg_color="#777777",
        hover_color="#5F5F5F",
        command=selection_window.destroy
    )
    close_button.pack(side="right")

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
    "Student List": open_student_list_window,
    "Subject Selection": open_subject_selection_window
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
