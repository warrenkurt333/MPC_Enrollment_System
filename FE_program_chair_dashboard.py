import sys
import os
import subprocess

if len(sys.argv) < 2:
    print("Error: Program Chair User ID is missing.")
    sys.exit()

user_id = int(sys.argv[1])


from BE_ProgramChair import get_program_chair_curriculum, get_program_enrollment_records
from BE_Curriculum import normalize_curriculum_year_level
from DB_login import connect_db
from BE_RegistrarAssignments import normalize_program_code
from UI_Styles import create_styled_button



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
              AND u.role = 'Program Chair'
        """, (user_id,))

        return cursor.fetchone()

    finally:
        connection.close()
        
        
def _get_authorized_chair_program(cursor, chair_user_id, expected_program_code):
    cursor.execute("""
        SELECT p.program_code
        FROM program_chairs pc
        JOIN programs p ON p.program_id = pc.program_id
        JOIN users u ON u.user_id = pc.user_id
        WHERE pc.user_id = ? AND u.role = 'Program Chair'
    """, (chair_user_id,))
    assignment = cursor.fetchone()
    if (
        not assignment
        or normalize_program_code(assignment[0])
        != normalize_program_code(expected_program_code)
    ):
        return None
    return assignment[0]


def get_total_students(program_code, chair_user_id=None):
    if chair_user_id is None:
        return 0
    connection = connect_db()
    cursor = connection.cursor()
    try:
        assigned_program = _get_authorized_chair_program(
            cursor, chair_user_id, program_code
        )
        if not assigned_program:
            return 0
        cursor.execute("""
            SELECT COUNT(*)
            FROM students s
            JOIN users u ON u.user_id = s.user_id
            WHERE u.role = 'Student'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
        """, (assigned_program,))
        return cursor.fetchone()[0]
    finally:
        connection.close()


def get_enrollment_status_count(program_code, status, chair_user_id=None):
    if chair_user_id is None:
        return 0
    connection = connect_db()
    cursor = connection.cursor()
    try:
        assigned_program = _get_authorized_chair_program(
            cursor, chair_user_id, program_code
        )
        if not assigned_program:
            return 0
        cursor.execute("""
            SELECT COUNT(*)
            FROM enrollments e
            JOIN students s ON e.student_record_id = s.student_record_id
            WHERE UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
              AND LOWER(TRIM(e.status)) = LOWER(TRIM(?))
        """, (assigned_program, status))
        return cursor.fetchone()[0]
    finally:
        connection.close()


def get_program_students(program_code, chair_user_id=None):
    """Return all program students only while the caller retains that assignment."""
    if chair_user_id is None:
        return []
    connection = connect_db()
    cursor = connection.cursor()
    try:
        assigned_program = _get_authorized_chair_program(
            cursor, chair_user_id, program_code
        )
        if not assigned_program:
            return []
        cursor.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type = 'table' AND name = 'enrollment_requests'
        """)
        has_requests = cursor.fetchone() is not None
        classification_expression = (
            "(SELECT er.student_type FROM enrollment_requests er "
            "WHERE er.student_record_id = s.student_record_id "
            "ORDER BY er.request_id DESC LIMIT 1)"
            if has_requests else "'Not Submitted'"
        )
        cursor.execute("""
            SELECT
                s.student_id,
                u.full_name,
                u.email,
                s.program,
                s.year_level,
                COALESCE({}, 'Not Submitted') AS classification
            FROM students s
            JOIN users u ON s.user_id = u.user_id
            WHERE u.role = 'Student'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
            ORDER BY u.full_name COLLATE NOCASE
        """.format(classification_expression), (assigned_program,))
        return cursor.fetchall()
    finally:
        connection.close()


def open_student_list_window():
    student_window = ctk.CTkToplevel(app)
    student_window.title("Program Chair - Student List")
    student_window.geometry("1100x680")
    student_window.minsize(900, 560)
    student_window.configure(fg_color="#F6F3F8")
    bring_window_to_front(student_window)

    title = ctk.CTkLabel(
        student_window,
        text=f"{program_code} - Student List",
        font=("Arial", 24, "bold"),
        text_color="#352447"
    )
    title.pack(anchor="w", padx=25, pady=(20, 5))

    subtitle = ctk.CTkLabel(
        student_window,
        text="View all students in your assigned program; filter by year level and enrollment classification.",
        font=("Arial", 13),
        text_color="#6B587D"
    )
    subtitle.pack(anchor="w", padx=25, pady=(0, 15))

    controls = ctk.CTkFrame(student_window, fg_color="transparent")
    controls.pack(fill="x", padx=20, pady=(0, 12))
    controls.grid_columnconfigure(0, weight=3)
    controls.grid_columnconfigure(1, weight=1)
    controls.grid_columnconfigure(2, weight=1)

    search_entry = ctk.CTkEntry(
        controls,
        placeholder_text="Search student ID, name, email, program, year, or classification...",
        height=38
    )
    search_entry.grid(row=0, column=0, padx=(0, 8), sticky="ew")

    sort_menu = ctk.CTkOptionMenu(
        controls,
        values=["Full Name", "Student ID", "Program", "Year Level", "Classification"],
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

    year_filter = ctk.CTkOptionMenu(
        controls,
        values=["All Year Levels", "1st Year", "2nd Year", "3rd Year", "4th Year", "Irregular"],
        height=36,
        fg_color="#6B587D",
        button_color="#806D91",
        button_hover_color="#59436F"
    )
    year_filter.grid(row=1, column=1, padx=4, pady=(8, 0), sticky="ew")
    year_filter.set("All Year Levels")

    classification_filter = ctk.CTkOptionMenu(
        controls,
        values=["All Classifications", "Regular", "Irregular", "Not Submitted"],
        height=36,
        fg_color="#6B587D",
        button_color="#806D91",
        button_hover_color="#59436F"
    )
    classification_filter.grid(row=1, column=2, padx=(8, 0), pady=(8, 0), sticky="ew")
    classification_filter.set("All Classifications")

    table = ctk.CTkScrollableFrame(
        student_window,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    table.pack(fill="both", expand=True, padx=20, pady=(0, 10))

    columns = [
        ("Student ID", 115),
        ("Full Name", 190),
        ("Email", 230),
        ("Program", 115),
        ("Year Level", 115),
        ("Classification", 140),
    ]

    try:
        students = get_program_students(program_code, user_id)
    except Exception as error:
        messagebox.showerror(
            "Student List Error",
            f"Unable to load students: {error}",
            parent=student_window
        )
        return

    result_count = ctk.CTkLabel(
        student_window, text="", font=("Arial", 11), text_color="#6B587D"
    )
    result_count.pack(anchor="w", padx=25, pady=(0, 12))

    sort_indexes = {
        "Student ID": 0,
        "Full Name": 1,
        "Program": 3,
        "Year Level": 4,
        "Classification": 5,
    }

    def canonical_year(value):
        compact = str(value or "").strip().casefold()
        aliases = {
            "1st year": "1st Year",
            "2nd year": "2nd Year",
            "3rd year": "3rd Year",
            "4th year": "4th Year",
            "irregular": "Irregular",
        }
        return aliases.get(compact, str(value or "").strip())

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
                row=0, column=column_index, padx=3, pady=5, sticky="ew"
            )

        query = search_entry.get().strip().casefold()
        selected_year = year_filter.get()
        selected_classification = classification_filter.get()

        filtered_students = []
        for student in students:
            student_year = canonical_year(student[4])
            student_classification = str(student[5] or "Not Submitted").strip()

            if selected_year != "All Year Levels" and student_year != selected_year:
                continue
            if (
                selected_classification != "All Classifications"
                and student_classification.casefold() != selected_classification.casefold()
            ):
                continue
            searchable = " ".join(
                str(value if value is not None else "") for value in student
            ).casefold()
            if query and query not in searchable:
                continue
            filtered_students.append(student)

        sort_index = sort_indexes[sort_menu.get()]
        filtered_students.sort(
            key=lambda student: (
                canonical_year(student[sort_index])
                if sort_index == 4
                else str(student[sort_index] or "").casefold()
            ),
            reverse=(order_menu.get() == "Descending")
        )

        result_count.configure(
            text=f"Showing {len(filtered_students)} of {len(students)} students"
        )

        if not filtered_students:
            ctk.CTkLabel(
                table, text="No matching students found.",
                font=("Arial", 14), text_color="#6B587D"
            ).grid(
                row=1, column=0, columnspan=len(columns), padx=10, pady=25
            )
            return

        for row_index, student in enumerate(filtered_students, start=1):
            display_values = list(student)
            display_values[4] = canonical_year(student[4])
            display_values[5] = student[5] or "Not Submitted"
            for column_index, value in enumerate(display_values):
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
                    row=row_index, column=column_index,
                    padx=3, pady=2, sticky="ew"
                )

    search_entry.bind("<KeyRelease>", render_students)
    sort_menu.configure(command=render_students)
    order_menu.configure(command=render_students)
    year_filter.configure(command=render_students)
    classification_filter.configure(command=render_students)
    render_students()


def open_section_management_window():
    from BE_ProgramChairSections import (
        get_section_setup_options,
        create_program_section,
        get_program_sections,
        get_section_students,
        get_section_eligible_students,
        assign_student_to_section,
        update_program_section,
        delete_program_section
    )

    ok, setup = get_section_setup_options(user_id)
    if not ok:
        messagebox.showerror("Section Management", str(setup), parent=app)
        return
    setup["year_levels"] = [
        level for level in setup["year_levels"]
        if str(level).strip().casefold() != "mid-year"
    ]
    if not setup["periods"] or not setup["year_levels"]:
        messagebox.showinfo(
            "Section Management",
            "Please make sure your program has academic periods and First Year to Fourth Year curriculum levels.",
            parent=app
        )
        return

    window = ctk.CTkToplevel(app)
    window.title("Program Chair - Section Management")
    window.geometry("1120x760")
    window.minsize(900, 620)
    window.configure(fg_color="#F6F3F8")
    bring_window_to_front(window)

    ctk.CTkLabel(
        window, text=f"{setup['program_code']} - Section Management",
        font=("Arial", 24, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=24, pady=(20, 5))
    ctk.CTkLabel(
        window,
        text="Create sections for an academic period and assign students who already have an enrollment record.",
        font=("Arial", 13), text_color="#6B587D", wraplength=1000
    ).pack(anchor="w", padx=24, pady=(0, 14))

    period_labels = {
        f"{row[1]} | {row[2]}": row[0] for row in setup["periods"]
    }
    period_values = list(period_labels.keys())
    selected_period_label = StringVar(value=period_values[0])

    create_frame = ctk.CTkFrame(window, fg_color="#FFFFFF", corner_radius=12)
    create_frame.pack(fill="x", padx=22, pady=(0, 14))
    ctk.CTkLabel(
        create_frame, text="CREATE SECTION",
        font=("Arial", 15, "bold"), text_color="#352447"
    ).grid(row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 8))

    period_menu = ctk.CTkOptionMenu(
        create_frame, values=period_values, variable=selected_period_label,
        height=36, width=220, fg_color="#352447",
        button_color="#59436F", button_hover_color="#49365F"
    )
    period_menu.grid(row=1, column=0, padx=12, pady=(0, 14), sticky="ew")

    year_menu = ctk.CTkOptionMenu(
        create_frame, values=setup["year_levels"], height=36, width=190,
        fg_color="#352447", button_color="#59436F",
        button_hover_color="#49365F"
    )
    year_menu.grid(row=1, column=1, padx=12, pady=(0, 14), sticky="ew")

    section_number_entry = ctk.CTkEntry(
        create_frame, placeholder_text="Section number (e.g. 1)", height=36, width=220
    )
    section_number_entry.grid(row=1, column=2, padx=12, pady=(0, 14), sticky="ew")
    for column_index in range(4):
        create_frame.grid_columnconfigure(column_index, weight=1)

    list_frame = ctk.CTkFrame(window, fg_color="#FFFFFF", corner_radius=12)
    list_frame.pack(fill="both", expand=True, padx=22, pady=(0, 18))
    ctk.CTkLabel(
        list_frame, text="SECTIONS",
        font=("Arial", 15, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=16, pady=(14, 8))

    sections_scroll = ctk.CTkScrollableFrame(
        list_frame, fg_color="transparent"
    )
    sections_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 12))

    def refresh_sections():
        for child in sections_scroll.winfo_children():
            child.destroy()

        period_id = period_labels[selected_period_label.get()]
        success, sections = get_program_sections(user_id, period_id)
        if not success:
            ctk.CTkLabel(
                sections_scroll, text=str(sections),
                text_color="#A33A3A"
            ).pack(anchor="w", padx=10, pady=10)
            return

        if not sections:
            ctk.CTkLabel(
                sections_scroll, text="No sections created for this academic period yet.",
                text_color="#6B587D"
            ).pack(anchor="w", padx=10, pady=12)
            return

        for section in sections:
            section_id, section_name, year_level, school_year, semester, student_count = section
            card = ctk.CTkFrame(
                sections_scroll, fg_color="#F6F3F8", corner_radius=10
            )
            card.pack(fill="x", padx=5, pady=6)

            ctk.CTkLabel(
                card,
                text=f"{section_name}  |  {year_level}",
                font=("Arial", 15, "bold"), text_color="#352447"
            ).pack(anchor="w", padx=12, pady=(10, 2))
            ctk.CTkLabel(
                card,
                text=f"{school_year} - {semester}  |  {student_count} assigned student(s)",
                font=("Arial", 11), text_color="#6B587D"
            ).pack(anchor="w", padx=12, pady=(0, 8))

            action_row = ctk.CTkFrame(card, fg_color="transparent")
            action_row.pack(fill="x", padx=10, pady=(0, 10))

            def manage_section(sid=section_id, title=section_name):
                open_section_students_window(sid, title)

            create_styled_button(
                action_row, text="DELETE", height=32,
                fg_color="#A33A3A", hover_color="#842D2D",
                command=lambda sid=section_id, name=section_name: delete_section(sid, name)
            ).pack(side="right", padx=(6, 0))
            create_styled_button(
                action_row, text="EDIT", height=32,
                command=lambda sid=section_id, name=section_name: edit_section(sid, name)
            ).pack(side="right", padx=(6, 0))
            create_styled_button(
                action_row, text="MANAGE STUDENTS", height=32,
                command=manage_section
            ).pack(side="right")

    def edit_section(section_id, current_name):
        dialog = ctk.CTkInputDialog(
            title="Edit Section",
            text=f"Enter the new section number for {current_name}:"
        )
        section_number = dialog.get_input()
        if section_number is None:
            return
        ok, result = update_program_section(
            user_id, section_id, section_number
        )
        if ok:
            messagebox.showinfo("Section Management", result, parent=window)
            refresh_sections()
        else:
            messagebox.showerror("Section Management", result, parent=window)

    def delete_section(section_id, section_name):
        if not messagebox.askyesno(
            "Delete Section",
            f"Delete empty section {section_name}? Sections with assigned students cannot be deleted.",
            parent=window
        ):
            return
        ok, result = delete_program_section(user_id, section_id)
        if ok:
            messagebox.showinfo("Section Management", result, parent=window)
            refresh_sections()
        else:
            messagebox.showerror("Section Management", result, parent=window)

    def create_section():
        try:
            period_label = selected_period_label.get()
            period_id = period_labels.get(period_label)
            if period_id is None:
                messagebox.showerror(
                    "Section Management",
                    "Please select a valid academic period.",
                    parent=window
                )
                return

            selected_year = year_menu.get()
            entered_number = section_number_entry.get().strip()
            if not entered_number:
                messagebox.showwarning(
                    "Section Management",
                    "Enter a section number first (e.g. 1).",
                    parent=window
                )
                section_number_entry.focus_set()
                return

            success, message = create_program_section(
                user_id, period_id, selected_year, entered_number
            )
            if success:
                messagebox.showinfo("Section Management", message, parent=window)
                section_number_entry.delete(0, "end")
                refresh_sections()
            else:
                messagebox.showerror("Section Management", str(message), parent=window)
        except Exception as error:
            print("CREATE SECTION ERROR:", repr(error))
            messagebox.showerror(
                "Section Management",
                f"Unable to create section: {error}",
                parent=window
            )

    create_button = ctk.CTkButton(
        create_frame,
        text="CREATE SECTION",
        height=36,
        command=create_section,
        fg_color="#352447",
        hover_color="#59436F",
        text_color="#FFFFFF",
        font=("Arial", 12, "bold"),
        corner_radius=8
    )
    create_button.grid(
        row=1, column=3, padx=12, pady=(0, 14), sticky="ew"
    )
    create_frame.grid_columnconfigure(3, weight=1)

    period_menu.configure(command=lambda _value: refresh_sections())
    refresh_sections()


def open_section_students_window(section_id, section_name):
    from BE_ProgramChairSections import (
        get_section_students,
        get_section_eligible_students,
        assign_student_to_section
    )

    window = ctk.CTkToplevel(app)
    window.title(f"Section - {section_name}")
    window.geometry("850x620")
    window.minsize(700, 500)
    window.configure(fg_color="#F6F3F8")
    bring_window_to_front(window)

    ctk.CTkLabel(
        window, text=f"{section_name} - Assigned Students",
        font=("Arial", 22, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=22, pady=(18, 10))

    controls = ctk.CTkFrame(window, fg_color="#FFFFFF", corner_radius=10)
    controls.pack(fill="x", padx=20, pady=(0, 12))

    eligible_ok, eligible = get_section_eligible_students(user_id, section_id)
    if not eligible_ok:
        messagebox.showerror("Section Management", str(eligible), parent=window)
        window.destroy()
        return

    eligible_labels = {
        f"{row[1]} - {row[2]} ({row[3]})": row[0] for row in eligible
    }
    eligible_values = list(eligible_labels.keys())
    student_menu = ctk.CTkOptionMenu(
        controls, values=eligible_values or ["No eligible enrolled students"],
        height=36, width=420, fg_color="#352447",
        button_color="#59436F", button_hover_color="#49365F",
        state="normal" if eligible_values else "disabled"
    )
    student_menu.pack(side="left", padx=12, pady=12)

    students_frame = ctk.CTkScrollableFrame(
        window, fg_color="#FFFFFF", corner_radius=10
    )
    students_frame.pack(fill="both", expand=True, padx=20, pady=(0, 18))

    def refresh_students():
        for child in students_frame.winfo_children():
            child.destroy()
        ok, students = get_section_students(user_id, section_id)
        if not ok:
            ctk.CTkLabel(students_frame, text=str(students)).pack(anchor="w", padx=12, pady=10)
            return
        if not students:
            ctk.CTkLabel(
                students_frame, text="No students assigned to this section yet.",
                text_color="#6B587D"
            ).pack(anchor="w", padx=12, pady=10)
        for row in students:
            ctk.CTkLabel(
                students_frame,
                text=f"{row[0]}  |  {row[1]}  |  {row[2]}",
                font=("Arial", 12), text_color="#352447"
            ).pack(anchor="w", padx=12, pady=7)

    def add_student():
        selected = student_menu.get()
        student_record_id = eligible_labels.get(selected)
        if student_record_id is None:
            return
        ok, message = assign_student_to_section(
            user_id, section_id, student_record_id
        )
        if ok:
            messagebox.showinfo("Section Management", message, parent=window)
            eligible_labels.pop(selected, None)
            remaining = list(eligible_labels.keys())
            student_menu.configure(
                values=remaining or ["No eligible enrolled students"],
                state="normal" if remaining else "disabled"
            )
            if remaining:
                student_menu.set(remaining[0])
            refresh_students()
        else:
            messagebox.showerror("Section Management", message, parent=window)

    create_styled_button(
        controls, text="ADD STUDENT", height=36, command=add_student
    ).pack(side="left", padx=(0, 12), pady=12)
    refresh_students()


def open_enrollment_records_window():
    from BE_StudentSubjectApproval import (
        get_enrollment_approval_status,
        send_enrollment_for_student_approval,
    )
    success, records = get_program_enrollment_records(user_id)

    if not success:
        messagebox.showerror(
            "Enrollment Records",
            str(records),
            parent=app
        )
        return

    records_window = ctk.CTkToplevel(app)
    records_window.title("Program Chair - Enrollment Records")
    records_window.geometry("1100x700")
    records_window.minsize(850, 550)
    records_window.configure(fg_color="#F6F3F8")
    bring_window_to_front(records_window)

    ctk.CTkLabel(
        records_window,
        text=f"{program_code} - Enrollment Records",
        font=("Arial", 24, "bold"),
        text_color="#352447"
    ).pack(anchor="w", padx=25, pady=(20, 5))

    ctk.CTkLabel(
        records_window,
        text="Review enrollment status, academic period, and selected subjects",
        font=("Arial", 13),
        text_color="#6B587D"
    ).pack(anchor="w", padx=25, pady=(0, 15))

    controls = ctk.CTkFrame(records_window, fg_color="transparent")
    controls.pack(fill="x", padx=20, pady=(0, 10))
    controls.grid_columnconfigure(0, weight=3)
    controls.grid_columnconfigure((1, 2, 3), weight=1)

    search_entry = ctk.CTkEntry(
        controls,
        placeholder_text="Search enrollment ID, student ID, name, period, or subject...",
        height=38
    )
    search_entry.grid(row=0, column=0, padx=(0, 8), sticky="ew")

    status_values = ["All Statuses"] + sorted({
        str(record[5]) for record in records if record[5] is not None
    })
    status_menu = ctk.CTkOptionMenu(
        controls,
        values=status_values,
        height=38,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    status_menu.grid(row=0, column=1, padx=(0, 6), sticky="ew")
    status_menu.set("All Statuses")

    section_values = ["All Sections"] + sorted({
        str(record[8] or "Not Assigned") for record in records
    }, key=str.casefold)
    section_menu = ctk.CTkOptionMenu(
        controls,
        values=section_values,
        height=38,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    section_menu.grid(row=0, column=2, padx=(0, 6), sticky="ew")
    section_menu.set("All Sections")

    sort_menu = ctk.CTkOptionMenu(
        controls,
        values=[
            "Newest First", "Oldest First",
            "Student Name A-Z", "Student Name Z-A",
            "Academic Period"
        ],
        height=38,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F"
    )
    sort_menu.grid(row=0, column=3, sticky="ew")
    sort_menu.set("Newest First")

    result_label = ctk.CTkLabel(
        records_window,
        text="",
        font=("Arial", 11),
        text_color="#6B587D"
    )
    result_label.pack(anchor="w", padx=25, pady=(0, 8))

    records_frame = ctk.CTkScrollableFrame(
        records_window,
        fg_color="transparent"
    )
    records_frame.pack(fill="both", expand=True, padx=20, pady=(0, 8))

    page_controls = ctk.CTkFrame(records_window, fg_color="transparent")
    page_controls.pack(fill="x", padx=20, pady=(0, 12))
    current_page = {"value": 0}
    page_label = ctk.CTkLabel(
        page_controls, text="Page 1 of 1",
        font=("Arial", 11), text_color="#6B587D"
    )
    page_label.pack(side="left")
    previous_page_button = create_styled_button(
        page_controls, text="PREVIOUS", height=30,
        fg_color="#777777", hover_color="#5F5F5F"
    )
    previous_page_button.pack(side="right", padx=(8, 0))
    next_page_button = create_styled_button(
        page_controls, text="NEXT", height=30
    )
    next_page_button.pack(side="right")

    def open_enrollment_editor(enrollment_id):
        from BE_ProgramChairRecords import (
            get_enrollment_edit_options,
            update_enrollment_record
        )

        ok, data = get_enrollment_edit_options(user_id, enrollment_id)
        if not ok:
            messagebox.showerror(
                "Edit Enrollment Record", str(data), parent=records_window
            )
            return

        editor = ctk.CTkToplevel(records_window)
        editor.title(f"Edit Enrollment #{enrollment_id}")
        editor.geometry("900x720")
        editor.minsize(760, 560)
        editor.configure(fg_color="#F6F3F8")
        editor.transient(records_window)
        editor.grab_set()
        bring_window_to_front(editor)

        ctk.CTkLabel(
            editor, text=f"EDIT ENROLLMENT #{enrollment_id}",
            font=("Arial", 20, "bold"), text_color="#352447"
        ).pack(anchor="w", padx=22, pady=(18, 4))
        ctk.CTkLabel(
            editor,
            text=(
                "Update the student's subject assignments and section. "
                "Only For Assessment records without an EAF or grade records can be changed."
            ),
            font=("Arial", 12), text_color="#6B587D",
            wraplength=840, justify="left"
        ).pack(anchor="w", padx=22, pady=(0, 12))

        section_frame = ctk.CTkFrame(editor, fg_color="#FFFFFF", corner_radius=10)
        section_frame.pack(fill="x", padx=20, pady=(0, 12))
        ctk.CTkLabel(
            section_frame, text="SECTION ASSIGNMENT",
            font=("Arial", 14, "bold"), text_color="#352447"
        ).pack(anchor="w", padx=14, pady=(12, 6))

        section_labels = ["Not Assigned"] + [
            f"{row[1]} ({row[2]})" for row in data["sections"]
        ]
        section_lookup = {"Not Assigned": None}
        for row in data["sections"]:
            section_lookup[f"{row[1]} ({row[2]})"] = row[0]

        current_section_id = (
            data["current_section"][0] if data["current_section"] else None
        )
        current_section_label = next(
            (
                label for label, section_value in section_lookup.items()
                if section_value == current_section_id
            ),
            "Not Assigned"
        )
        section_menu = ctk.CTkOptionMenu(
            section_frame, values=section_labels, height=36,
            fg_color="#352447", button_color="#59436F",
            button_hover_color="#49365F"
        )
        section_menu.set(current_section_label)
        section_menu.pack(fill="x", padx=14, pady=(0, 12))

        subject_frame = ctk.CTkFrame(editor, fg_color="#FFFFFF", corner_radius=10)
        subject_frame.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        ctk.CTkLabel(
            subject_frame, text="SUBJECTS",
            font=("Arial", 14, "bold"), text_color="#352447"
        ).pack(anchor="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            subject_frame,
            text="Check subjects to retain or add; uncheck subjects to remove them from this enrollment.",
            font=("Arial", 11), text_color="#6B587D",
            wraplength=820, justify="left"
        ).pack(anchor="w", padx=14, pady=(0, 8))

        subject_scroll = ctk.CTkScrollableFrame(
            subject_frame, fg_color="#F6F3F8", corner_radius=8
        )
        subject_scroll.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        subject_checks = []
        current_ids = set(data["current_subject_ids"])
        available_subjects = data.get("subjects") or []
        if not available_subjects:
            ctk.CTkLabel(
                subject_scroll,
                text=(
                    "No curriculum subjects were returned for this program. "
                    "Please check the program curriculum setup."
                ),
                font=("Arial", 12),
                text_color="#A33A3A",
                wraplength=760,
                justify="left"
            ).pack(anchor="w", padx=12, pady=16)
        for subject in available_subjects:
            subject_id = subject["curriculum_subject_id"]
            prerequisite = subject.get("prerequisite") or "None"
            corequisite = subject.get("corequisite") or "None"
            label = (
                f"{subject['subject_code']} - {subject['subject_title']} "
                f"({subject['units']} units)\n"
                f"{subject.get('year_level', '')} | {subject.get('semester', '')}  "
                f"| Prerequisite: {prerequisite} | Corequisite: {corequisite}"
            )
            checkbox = ctk.CTkCheckBox(
                subject_scroll, text=label, font=("Arial", 11),
                text_color="#352447", fg_color="#352447",
                hover_color="#59436F", wraplength=790
            )
            if subject_id in current_ids:
                checkbox.select()
            checkbox.pack(anchor="w", fill="x", padx=10, pady=6)
            subject_checks.append((subject, checkbox))

        reason_entry = ctk.CTkEntry(
            editor,
            placeholder_text="Reason for changes / rule override (if applicable)",
            height=36
        )
        reason_entry.pack(fill="x", padx=20, pady=(0, 12))

        def save_enrollment_changes():
            selected_ids = [
                subject["curriculum_subject_id"]
                for subject, checkbox in subject_checks
                if checkbox.get()
            ]
            if not selected_ids:
                messagebox.showwarning(
                    "Edit Enrollment Record",
                    "At least one subject must remain assigned.",
                    parent=editor
                )
                return

            if not messagebox.askyesno(
                "Confirm Enrollment Update",
                "Save the selected subjects and section for this enrollment?",
                parent=editor
            ):
                return

            save_button.configure(state="disabled", text="Saving...")
            editor.update_idletasks()
            saved, result = update_enrollment_record(
                user_id,
                enrollment_id,
                selected_ids,
                section_lookup[section_menu.get()],
                reason_entry.get().strip()
            )
            save_button.configure(state="normal", text="SAVE CHANGES")
            if not saved:
                messagebox.showerror(
                    "Edit Enrollment Record", str(result), parent=editor
                )
                return

            messagebox.showinfo(
                "Enrollment Updated",
                f"{result['message']}\n"
                f"Subjects added: {result['added_count']}\n"
                f"Subjects removed: {result['removed_count']}\n"
                f"Section: {result['section_name']}",
                parent=editor
            )
            editor.destroy()
            refresh_records()

        action_row = ctk.CTkFrame(editor, fg_color="transparent")
        action_row.pack(fill="x", padx=20, pady=(0, 16))
        create_styled_button(
            action_row, text="CANCEL", height=38,
            fg_color="#777777", hover_color="#5F5F5F",
            command=editor.destroy
        ).pack(side="right", padx=(8, 0))
        save_button = create_styled_button(
            action_row, text="SAVE CHANGES", height=38,
            command=save_enrollment_changes
        )
        save_button.pack(side="right")

    def render_records(_value=None):
        for widget in records_frame.winfo_children():
            widget.destroy()

        query = search_entry.get().strip().casefold()
        selected_status = status_menu.get()
        selected_section = section_menu.get()
        filtered_records = []

        for record in records:
            # Completed enrollments are handled by the downstream workflow;
            # keep this workspace focused on records still being prepared.
            if str(record[5] or "").strip().casefold() == "enrolled":
                continue
            searchable = " ".join(
                str(value if value is not None else "")
                for value in record
            ).casefold()

            status_matches = (
                selected_status == "All Statuses"
                or str(record[5]) == selected_status
            )
            section_matches = (
                selected_section == "All Sections"
                or str(record[8] or "Not Assigned") == selected_section
            )
            if (
                status_matches
                and section_matches
                and (not query or query in searchable)
            ):
                filtered_records.append(record)

        sort_choice = sort_menu.get()
        if sort_choice == "Oldest First":
            filtered_records.sort(key=lambda row: str(row[6] or ""))
        elif sort_choice == "Student Name A-Z":
            filtered_records.sort(key=lambda row: str(row[2] or "").casefold())
        elif sort_choice == "Student Name Z-A":
            filtered_records.sort(
                key=lambda row: str(row[2] or "").casefold(), reverse=True
            )
        elif sort_choice == "Academic Period":
            filtered_records.sort(
                key=lambda row: (str(row[3] or ""), str(row[4] or "")),
                reverse=True
            )
        else:
            filtered_records.sort(
                key=lambda row: (str(row[6] or ""), int(row[0] or 0)),
                reverse=True
            )

        page_size = 10
        page_count = max(1, (len(filtered_records) + page_size - 1) // page_size)
        current_page["value"] = max(
            0, min(current_page["value"], page_count - 1)
        )
        start_index = current_page["value"] * page_size
        visible_records = filtered_records[start_index:start_index + page_size]
        if filtered_records:
            result_label.configure(
                text=(
                    f"Showing {start_index + 1}-{start_index + len(visible_records)} "
                    f"of {len(filtered_records)} filtered records "
                    f"({len(records)} total)"
                )
            )
        else:
            result_label.configure(text=f"Showing 0 of {len(records)} enrollment records")
        page_label.configure(text=f"Page {current_page['value'] + 1} of {page_count}")
        previous_page_button.configure(
            state="normal" if current_page["value"] > 0 else "disabled"
        )
        next_page_button.configure(
            state="normal" if current_page["value"] + 1 < page_count else "disabled"
        )

        if not filtered_records:
            ctk.CTkLabel(
                records_frame,
                text="No enrollment records found.",
                font=("Arial", 14),
                text_color="#6B587D"
            ).pack(padx=15, pady=25)
            return

        for record in visible_records:
            (
                enrollment_id,
                student_id,
                full_name,
                school_year,
                semester,
                status,
                created_at,
                subjects,
                section_name,
                student_record_id,
                academic_period_id
            ) = record

            card = ctk.CTkFrame(
                records_frame,
                fg_color="#FFFFFF",
                corner_radius=10,
                border_width=1,
                border_color="#E5BD20"
            )
            card.pack(fill="x", padx=5, pady=6)

            top_row = ctk.CTkFrame(card, fg_color="transparent")
            top_row.pack(fill="x", padx=15, pady=(12, 4))

            ctk.CTkLabel(
                top_row,
                text=f"Enrollment #{enrollment_id}  |  {student_id} - {full_name}",
                font=("Arial", 14, "bold"),
                text_color="#352447",
                anchor="w"
            ).pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                top_row,
                text=str(status),
                font=("Arial", 12, "bold"),
                text_color="#287A45" if str(status).casefold() == "enrolled" else "#8A6410"
            ).pack(side="right", padx=(8, 0))

            ctk.CTkLabel(
                card,
                text=f"Academic Period: {school_year} - {semester}    |    Created: {created_at}",
                font=("Arial", 11),
                text_color="#6B587D",
                anchor="w"
            ).pack(fill="x", padx=15, pady=3)

            ctk.CTkLabel(
                card,
                text=f"Section: {section_name}",
                font=("Arial", 11, "bold"),
                text_color="#6B587D",
                anchor="w"
            ).pack(fill="x", padx=15, pady=(3, 2))

            ctk.CTkLabel(
                card,
                text=f"Selected Subjects: {subjects}",
                font=("Arial", 11),
                text_color="#352447",
                anchor="w",
                justify="left",
                wraplength=980
            ).pack(fill="x", padx=15, pady=(3, 8))

            action_row = ctk.CTkFrame(card, fg_color="transparent")
            action_row.pack(fill="x", padx=15, pady=(0, 10))

            approval_ok, approval_info = get_enrollment_approval_status(
                user_id, enrollment_id
            )
            approval_state = (
                approval_info.get("status", "Not Sent")
                if approval_ok and isinstance(approval_info, dict)
                else "Unavailable"
            )
            has_subjects = bool(
                str(subjects or "").strip()
                and str(subjects).strip().casefold() != "no subjects recorded"
            )
            has_section = bool(
                str(section_name or "").strip()
                and str(section_name).strip().casefold() != "not assigned"
            )
            record_complete = has_subjects and has_section
            if str(status).strip().casefold() == "for assessment":
                send_button = create_styled_button(
                    action_row,
                    text=(
                        "SEND FOR STUDENT APPROVAL"
                        if approval_state == "Not Sent"
                        else (
                            "AWAITING STUDENT"
                            if approval_state == "Pending"
                            else "STUDENT APPROVAL SUBMITTED"
                        )
                    ),
                    height=30,
                    state=(
                        "normal"
                        if approval_state == "Not Sent" and record_complete
                        else "disabled"
                    ),
                    command=lambda eid=enrollment_id: send_for_student_approval(eid)
                )
                send_button.pack(side="right", padx=(8, 0))
            create_styled_button(
                action_row, text="EDIT", height=30,
                state=(
                    "normal"
                    if approval_state == "Not Sent" and record_complete
                    else "disabled"
                ),
                command=lambda eid=enrollment_id: open_enrollment_editor(eid)
            ).pack(side="right")
            if not record_complete:
                missing = []
                if not has_subjects:
                    missing.append("subjects")
                if not has_section:
                    missing.append("section")
                ctk.CTkLabel(
                    action_row,
                    text="Complete " + " and ".join(missing) + " before editing or sending.",
                    font=("Arial", 10),
                    text_color="#A33A3A"
                ).pack(side="left", padx=(0, 8))


    def send_for_student_approval(enrollment_id):
        confirmed = messagebox.askyesno(
            "Send for Student Approval",
            "Send the current subjects and section to the student? "
            "Subject and section edits will be locked after sending.",
            parent=records_window
        )
        if not confirmed:
            return
        sent, result = send_enrollment_for_student_approval(
            user_id, enrollment_id
        )
        if not sent:
            messagebox.showerror(
                "Unable to Send for Approval", str(result),
                parent=records_window
            )
            return
        messagebox.showinfo(
            "Sent for Student Approval",
            f"{result['message']}\nSubjects: {result['subject_count']}\n"
            f"Section: {result['section_name']}",
            parent=records_window
        )
        refresh_records()

    def change_page(delta):
        current_page["value"] += delta
        render_records()

    previous_page_button.configure(command=lambda: change_page(-1))
    next_page_button.configure(command=lambda: change_page(1))

    def refresh_records():
        refreshed_ok, refreshed_records = get_program_enrollment_records(user_id)
        if not refreshed_ok:
            messagebox.showerror(
                "Enrollment Records", str(refreshed_records), parent=records_window
            )
            return
        records[:] = refreshed_records
        new_sections = ["All Sections"] + sorted({
            str(record[8] or "Not Assigned") for record in records
        }, key=str.casefold)
        section_menu.configure(values=new_sections)
        if section_menu.get() not in new_sections:
            section_menu.set("All Sections")
        render_records()

    search_entry.bind("<KeyRelease>", render_records)
    status_menu.configure(command=render_records)
    section_menu.configure(command=render_records)
    sort_menu.configure(command=render_records)
    render_records()


def get_program_students_for_selection(program_code, academic_period_id):
    from BE_EnrollmentRequests import _ensure_request_tables

    connection = connect_db()
    cursor = connection.cursor()

    try:
        _ensure_request_tables(cursor)
        cursor.execute("""
            SELECT
                s.student_record_id,
                s.student_id,
                u.full_name,
                s.year_level
            FROM students s
            JOIN users u ON s.user_id = u.user_id
            JOIN enrollment_requests er
                ON er.request_id = (
                    SELECT MAX(er2.request_id)
                    FROM enrollment_requests er2
                    WHERE er2.student_record_id = s.student_record_id
                      AND er2.academic_period_id = ?
                )
            WHERE LOWER(TRIM(u.role)) = 'student'
              AND LOWER(TRIM(er.status)) = 'program chair verified'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
            ORDER BY u.full_name COLLATE NOCASE
        """, (academic_period_id, program_code))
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



def get_completed_curriculum_subject_ids(student_record_id):
    """Return curriculum subjects passed in recorded grades or reported history.

    A passing previous grade (1.00-3.00) counts even before Registrar release
    or before the previous subject is linked to student_subjects.
    """
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT DISTINCT ss.curriculum_subject_id
            FROM student_subjects ss
            JOIN grades g
                ON g.student_subject_id = ss.student_subject_id
            WHERE ss.student_record_id = ?
              AND CAST(g.final_grade AS REAL) BETWEEN 1.0 AND 3.0
        """, (student_record_id,))
        completed_ids = {row[0] for row in cursor.fetchall()}

        # Previous subjects can exist in the enrollment request before they
        # are converted into student_subjects. Match their subject codes to
        # this student's program curriculum; release status is intentionally
        # not required for a passing previous grade.
        cursor.execute("""
            SELECT DISTINCT cs.curriculum_subject_id
            FROM curriculum_subjects cs
            JOIN subjects sub
                ON sub.subject_id = cs.subject_id
            JOIN programs p
                ON p.program_id = cs.program_id
            JOIN students st
                ON st.student_record_id = ?
            WHERE UPPER(REPLACE(TRIM(p.program_code), ' ', '')) =
                  UPPER(REPLACE(TRIM(st.program), ' ', ''))
              AND UPPER(TRIM(sub.subject_code)) IN (
                  SELECT UPPER(TRIM(ers.subject_code))
                  FROM enrollment_request_subjects ers
                  JOIN enrollment_requests er
                      ON er.request_id = ers.request_id
                  WHERE er.student_record_id = ?
                    AND CAST(ers.previous_grade AS REAL) BETWEEN 1.0 AND 3.0

                  UNION

                  SELECT UPPER(TRIM(rss.subject_code))
                  FROM enrollment_request_revision_subjects rss
                  JOIN enrollment_request_revision_history rh
                      ON rh.revision_history_id = rss.revision_history_id
                  WHERE rh.request_id IN (
                      SELECT request_id
                      FROM enrollment_requests
                      WHERE student_record_id = ?
                  )
                    AND CAST(rss.previous_grade AS REAL) BETWEEN 1.0 AND 3.0
              )
        """, (student_record_id, student_record_id, student_record_id))
        completed_ids.update(row[0] for row in cursor.fetchall())
        return completed_ids
    finally:
        connection.close()


def _get_request_period_id(request_id):
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "SELECT academic_period_id FROM enrollment_requests WHERE request_id = ?",
            (request_id,)
        )
        row = cursor.fetchone()
        return row[0] if row else None
    finally:
        connection.close()


def open_enrollment_verification_window():
    from BE_EnrollmentRequests import (
        get_program_chair_verification_queue,
        get_enrollment_request_grade_subjects,
        verify_enrollment_request_by_program_chair
    )

    ok, requests = get_program_chair_verification_queue(user_id)
    if not ok:
        messagebox.showerror("Enrollment Verification", str(requests), parent=app)
        return

    window = ctk.CTkToplevel(app)
    window.title("Program Chair - Enrollment Verification")
    window.geometry("1050x720")
    window.minsize(850, 600)
    window.configure(fg_color="#F6F3F8")
    bring_window_to_front(window)

    ctk.CTkLabel(
        window, text="Enrollment Verification",
        font=("Arial", 25, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=24, pady=(20, 5))
    ctk.CTkLabel(
        window,
        text="Review the student's previous subjects, instructor details, and unreleased grades before subject assignment.",
        font=("Arial", 13), text_color="#6B587D", wraplength=950
    ).pack(anchor="w", padx=24, pady=(0, 14))

    list_frame = ctk.CTkScrollableFrame(
        window, fg_color="#FFFFFF", corner_radius=10
    )
    list_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

    def refresh_list():
        for widget in list_frame.winfo_children():
            widget.destroy()
        current_ok, current_rows = get_program_chair_verification_queue(user_id)
        if not current_ok:
            ctk.CTkLabel(
                list_frame, text=str(current_rows), text_color="#B00020"
            ).pack(padx=12, pady=12)
            return
        if not current_rows:
            ctk.CTkLabel(
                list_frame, text="No enrollment requests are waiting for academic-history verification.",
                font=("Arial", 14), text_color="#777777"
            ).pack(padx=15, pady=25)
            return
        for item in current_rows:
            (request_id, student_record_id, student_id, full_name, program,
             year_level, student_type, school_year, semester, status,
             subject_count) = item
            card = ctk.CTkFrame(list_frame, fg_color="#F6F3F8", corner_radius=9)
            card.pack(fill="x", padx=8, pady=6)
            ctk.CTkLabel(
                card,
                text=f"{full_name}  |  {student_id}",
                font=("Arial", 15, "bold"), text_color="#352447"
            ).pack(anchor="w", padx=14, pady=(10, 3))
            ctk.CTkLabel(
                card,
                text=f"{program} • {year_level} • {student_type} • {school_year} / {semester}\nPrevious subjects: {subject_count} • Status: {status}",
                font=("Arial", 12), text_color="#666666", justify="left"
            ).pack(anchor="w", padx=14, pady=(0, 8))

            def open_details(rid=request_id, current_status=status, student_name=full_name, srid=student_record_id):
                detail_ok, subjects = get_enrollment_request_grade_subjects(user_id, rid)
                if not detail_ok:
                    messagebox.showerror("Unable to Load History", str(subjects), parent=window)
                    return
                detail = ctk.CTkToplevel(window)
                detail.title(f"Academic History - {student_name}")
                detail.geometry("850x620")
                detail.minsize(650, 480)
                detail.configure(fg_color="#F6F3F8")
                bring_window_to_front(detail)
                ctk.CTkLabel(
                    detail, text=f"Academic History: {student_name}",
                    font=("Arial", 21, "bold"), text_color="#352447"
                ).pack(anchor="w", padx=20, pady=(18, 8))
                def open_student_documents():
                    from BE_ProgramChairDocuments import get_program_chair_student_documents
                    docs_ok, docs = get_program_chair_student_documents(
                        user_id, srid, _get_request_period_id(rid)
                    )
                    if not docs_ok:
                        messagebox.showerror(
                            "Student Documents", str(docs), parent=detail
                        )
                        return

                    docs_window = ctk.CTkToplevel(detail)
                    docs_window.title(f"Checklist and EAF - {student_name}")
                    docs_window.geometry("1000x720")
                    docs_window.minsize(780, 560)
                    docs_window.configure(fg_color="#F6F3F8")
                    bring_window_to_front(docs_window)

                    student_info = docs["student"]
                    ctk.CTkLabel(
                        docs_window,
                        text=f"{student_info['full_name']} | {student_info['student_id']}",
                        font=("Arial", 20, "bold"), text_color="#352447"
                    ).pack(anchor="w", padx=20, pady=(18, 3))
                    ctk.CTkLabel(
                        docs_window,
                        text=f"{student_info['program']} • {student_info['year_level']} • Date Enrolled: {docs['enrolled_date'] or 'Not enrolled yet'}",
                        font=("Arial", 12), text_color="#6B587D"
                    ).pack(anchor="w", padx=20, pady=(0, 10))

                    doc_tabs = ctk.CTkTabview(docs_window)
                    doc_tabs.pack(fill="both", expand=True, padx=18, pady=(0, 18))
                    checklist_tab = doc_tabs.add("Curriculum Checklist")
                    eaf_tab = doc_tabs.add("EAF")

                    checklist_rows = docs.get("checklist") or []
                    checklist_frame = ctk.CTkScrollableFrame(
                        checklist_tab, fg_color="#FFFFFF"
                    )
                    checklist_frame.pack(fill="both", expand=True, padx=6, pady=6)
                    ctk.CTkLabel(
                        checklist_frame,
                        text="SUBJECT CODE | SUBJECT | UNITS | YEAR / SEMESTER | GRADE",
                        font=("Arial", 11, "bold"), text_color="#352447"
                    ).pack(anchor="w", padx=10, pady=8)
                    for row in checklist_rows:
                        grade = row[9] if len(row) > 9 else None
                        ctk.CTkLabel(
                            checklist_frame,
                            text=f"{row[1]} | {row[2]} | {row[3]} | {row[4]} / {row[5]} | {grade if grade is not None else 'No released grade'}",
                            font=("Arial", 11), text_color="#352447",
                            anchor="w", justify="left", wraplength=850
                        ).pack(fill="x", padx=10, pady=5)
                    if not checklist_rows:
                        ctk.CTkLabel(
                            checklist_frame, text="No curriculum checklist records found.",
                            font=("Arial", 12), text_color="#777777"
                        ).pack(anchor="w", padx=10, pady=12)

                    eaf = docs.get("eaf")
                    if not eaf:
                        ctk.CTkLabel(
                            eaf_tab,
                            text="No EAF has been created for this academic period yet.",
                            font=("Arial", 13), text_color="#777777"
                        ).pack(anchor="w", padx=12, pady=16)
                        return

                    enrollment = eaf["enrollment"]
                    eaf_frame = ctk.CTkScrollableFrame(
                        eaf_tab, fg_color="#FFFFFF"
                    )
                    eaf_frame.pack(fill="both", expand=True, padx=6, pady=6)
                    ctk.CTkLabel(
                        eaf_frame,
                        text=f"{eaf['eaf_number']} | {enrollment[6]} / {enrollment[7]} | Status: {enrollment[11] or 'Not Started'}",
                        font=("Arial", 14, "bold"), text_color="#352447"
                    ).pack(anchor="w", padx=12, pady=(12, 5))
                    ctk.CTkLabel(
                        eaf_frame, text="ASSESSED SUBJECTS",
                        font=("Arial", 12, "bold"), text_color="#352447"
                    ).pack(anchor="w", padx=12, pady=(8, 3))
                    for subject in eaf.get("subjects") or []:
                        ctk.CTkLabel(
                            eaf_frame,
                            text=f"{subject[1]} - {subject[2]} | {subject[3]} units | Instructor: {subject[4]}",
                            font=("Arial", 11), text_color="#352447",
                            wraplength=850, justify="left"
                        ).pack(anchor="w", padx=12, pady=3)
                    ctk.CTkLabel(
                        eaf_frame, text="ASSESSMENT FEES",
                        font=("Arial", 12, "bold"), text_color="#352447"
                    ).pack(anchor="w", padx=12, pady=(10, 3))
                    for fee in eaf.get("fee_items") or []:
                        ctk.CTkLabel(
                            eaf_frame,
                            text=f"{fee[1]} - {fee[2]}: ₱{float(fee[3]):,.2f}",
                            font=("Arial", 11), text_color="#352447"
                        ).pack(anchor="w", padx=12, pady=2)
                    ctk.CTkLabel(
                        eaf_frame,
                        text=f"Total Assessment: ₱{float(eaf['total_assessment']):,.2f}",
                        font=("Arial", 14, "bold"), text_color="#352447"
                    ).pack(anchor="w", padx=12, pady=(12, 14))

                create_styled_button(
                    detail, text="VIEW CURRICULUM CHECKLIST / EAF",
                    height=36, fg_color="#6B587D",
                    hover_color="#59436F", command=open_student_documents
                ).pack(anchor="e", padx=18, pady=(0, 8))

                subject_list = ctk.CTkScrollableFrame(
                    detail, fg_color="#FFFFFF", corner_radius=9
                )
                subject_list.pack(fill="both", expand=True, padx=18, pady=8)
                if not subjects:
                    ctk.CTkLabel(
                        subject_list,
                        text="No previous subjects were submitted. This may be a first-time enrollment; verify the case manually.",
                        font=("Arial", 13), text_color="#777777", wraplength=700
                    ).pack(anchor="w", padx=12, pady=16)
                for subject in subjects:
                    (subject_id, code, title, instructor, grade, encoded_at,
                     school_year, semester) = subject
                    text = (
                        f"{code} - {title}\n"
                        f"Term: {school_year or 'Not provided'} / {semester or 'Not provided'}\n"
                        f"Previous instructor: {instructor or 'Not provided'}\n"
                        f"Previous grade: {grade or 'Not yet encoded'}"
                        + ("  •  UNRELEASED" if grade else "")
                    )
                    ctk.CTkLabel(
                        subject_list, text=text, font=("Arial", 13),
                        text_color="#352447", justify="left", anchor="w"
                    ).pack(fill="x", padx=12, pady=8)
                    ctk.CTkFrame(subject_list, height=1, fg_color="#E7E1EC").pack(fill="x", padx=10)
                if current_status == "Program Chair Verified":
                    ctk.CTkLabel(
                        detail, text="Already verified. Subject Selection is available.",
                        font=("Arial", 13, "bold"), text_color="#287A45"
                    ).pack(anchor="w", padx=20, pady=10)
                    return
                notes_entry = ctk.CTkEntry(
                    detail, placeholder_text="Optional verification note", height=38
                )
                notes_entry.pack(fill="x", padx=18, pady=(8, 5))
                def verify():
                    if not messagebox.askyesno(
                        "Confirm Verification",
                        "Confirm that you reviewed this student's previous academic history?\n\nSubject assignment will become available after verification.",
                        parent=detail
                    ):
                        return
                    saved, message = verify_enrollment_request_by_program_chair(
                        user_id, rid, notes_entry.get().strip()
                    )
                    if not saved:
                        messagebox.showerror("Verification Failed", str(message), parent=detail)
                        return
                    messagebox.showinfo("Verified", str(message), parent=detail)
                    detail.destroy()
                    refresh_list()
                create_styled_button(
                    detail, text="VERIFY ACADEMIC HISTORY",
                    height=40, fg_color="#E5BD20", hover_color="#D4AC18",
                    text_color="#111111", command=verify
                ).pack(anchor="e", padx=18, pady=(5, 16))

            create_styled_button(
                card, text="REVIEW DETAILS", height=36,
                command=open_details
            ).pack(anchor="e", padx=12, pady=(0, 10))

    refresh_list()


def get_program_verified_periods(program_code):
    """Return periods that have a latest Program Chair-verified request for this program."""
    connection = connect_db()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT DISTINCT
                ap.academic_period_id,
                ap.school_year,
                ap.semester
            FROM academic_periods ap
            JOIN enrollment_requests er
                ON er.academic_period_id = ap.academic_period_id
            JOIN students s
                ON s.student_record_id = er.student_record_id
            JOIN users u
                ON u.user_id = s.user_id
            WHERE LOWER(TRIM(u.role)) = 'student'
              AND LOWER(TRIM(er.status)) = 'program chair verified'
              AND UPPER(REPLACE(TRIM(s.program), ' ', '')) =
                  UPPER(REPLACE(TRIM(?), ' ', ''))
              AND er.request_id = (
                  SELECT MAX(er2.request_id)
                  FROM enrollment_requests er2
                  WHERE er2.student_record_id = er.student_record_id
                    AND er2.academic_period_id = er.academic_period_id
              )
            ORDER BY
                CAST(SUBSTR(ap.school_year, 1, 4) AS INTEGER) DESC,
                ap.academic_period_id DESC
        """, (program_code,))
        return cursor.fetchall()
    finally:
        connection.close()


def open_subject_selection_window():
    from BE_ProgramChair import (
        get_curriculum_with_prerequisites,
        save_student_enrollment
    )

    # Do not assume the largest period ID is the current period. IDs may
    # have been created out of chronological order; use verified requests.
    periods = get_program_verified_periods(program_code)

    if not periods:
        messagebox.showinfo(
            "Subject Selection",
            "No students with Program Chair-verified academic histories are ready for subject assignment.",
            parent=app
        )
        return

    students = get_program_students_for_selection(
        program_code, periods[0][0]
    )
    if not students:
        messagebox.showinfo(
            "Subject Selection",
            "No students with Program Chair-verified academic histories are ready for subject assignment.",
            parent=app
        )
        return

    selection_window = ctk.CTkToplevel(app)
    selection_window.title("Program Chair - Subject Selection")
    selection_window.geometry("1000x700")
    selection_window.minsize(850, 600)
    selection_window.configure(fg_color="#F6F3F8")
    selection_window.grab_set()
    bring_window_to_front(selection_window)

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

    subject_columns = ctk.CTkFrame(
        selection_window,
        fg_color="transparent"
    )
    subject_columns.pack(fill="both", expand=True, padx=20, pady=(3, 10))
    subject_columns.grid_columnconfigure((0, 1), weight=1)
    subject_columns.grid_rowconfigure(0, weight=1)

    recommendation_panel = ctk.CTkFrame(
        subject_columns,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    recommendation_panel.grid(
        row=0,
        column=0,
        sticky="nsew",
        padx=(0, 6)
    )

    recommendation_title = ctk.CTkLabel(
        recommendation_panel,
        text="Recommended Subjects",
        font=("Arial", 17, "bold"),
        text_color="#352447"
    )
    recommendation_title.pack(anchor="w", padx=15, pady=(10, 2))

    recommendation_description = ctk.CTkLabel(
        recommendation_panel,
        text="Based on current year level, selected semester, passing grades (including unreleased previous grades), and prerequisites.",
        font=("Arial", 11),
        text_color="#6B587D",
        wraplength=850,
        justify="left"
    )
    recommendation_description.pack(anchor="w", padx=15, pady=(0, 5))

    recommendation_list = ctk.CTkScrollableFrame(
        recommendation_panel,
        height=90,
        fg_color="#F6F3F8",
        corner_radius=8
    )
    recommendation_list.pack(fill="x", padx=12, pady=(0, 8))

    recommendation_count_label = ctk.CTkLabel(
        recommendation_panel,
        text="0 recommended subjects",
        font=("Arial", 11, "bold"),
        text_color="#287A45"
    )
    recommendation_count_label.pack(anchor="w", padx=15, pady=(0, 5))

    all_subjects_button = create_styled_button(
        selection_window,
        text="View All Curriculum Subjects",
        height=34,
        fg_color="#6B587D",
        hover_color="#59436F"
    )
    all_subjects_button.pack(anchor="e", padx=25, pady=(0, 7))

    all_subjects_panel = ctk.CTkFrame(
        subject_columns,
        fg_color="transparent"
    )

    subject_heading = ctk.CTkLabel(
        all_subjects_panel,
        text="All Curriculum Subjects",
        font=("Arial", 17, "bold"),
        text_color="#352447"
    )
    subject_heading.pack(anchor="w", padx=5, pady=(2, 7))

    subject_filter_row = ctk.CTkFrame(
        all_subjects_panel, fg_color="transparent"
    )
    subject_filter_row.pack(fill="x", padx=5, pady=(0, 7))
    all_subject_search = ctk.CTkEntry(
        subject_filter_row,
        placeholder_text="Search subject code or title...",
        height=34
    )
    all_subject_search.pack(side="left", fill="x", expand=True, padx=(0, 8))
    subject_sort_menu = ctk.CTkOptionMenu(
        subject_filter_row,
        values=[
            "Curriculum Order", "Subject Code A-Z", "Subject Code Z-A",
            "Title A-Z", "Year Level"
        ],
        height=34, width=175, fg_color="#352447",
        button_color="#59436F", button_hover_color="#49365F"
    )
    subject_sort_menu.pack(side="right")

    subject_frame = ctk.CTkScrollableFrame(
        all_subjects_panel,
        fg_color="#FFFFFF",
        corner_radius=10
    )
    subject_frame.pack(fill="both", expand=True, padx=5, pady=(0, 8))

    selection_hint = ctk.CTkLabel(
        all_subjects_panel,
        text="You may also manually select other subjects. Completed subjects are shown but cannot be selected again.",
        font=("Arial", 11),
        text_color="#6B587D",
        wraplength=900,
        justify="left"
    )
    selection_hint.pack(anchor="w", padx=5, pady=(0, 5))

    all_subjects_visible = False

    def toggle_all_subjects():
        nonlocal all_subjects_visible
        if all_subjects_visible:
            all_subjects_panel.grid_forget()
            all_subjects_button.configure(text="View All Curriculum Subjects")
            all_subjects_visible = False
        else:
            all_subjects_panel.grid(
                row=0,
                column=1,
                sticky="nsew",
                padx=(6, 0)
            )
            all_subjects_button.configure(text="Hide All Curriculum Subjects")
            all_subjects_visible = True

    all_subjects_button.configure(command=toggle_all_subjects)

    total_units_label = ctk.CTkLabel(
        selection_window,
        text="Selected Units: 0",
        font=("Arial", 13, "bold"),
        text_color="#352447"
    )
    total_units_label.pack(anchor="w", padx=25, pady=(0, 8))

    subject_checkboxes = []
    recommended_subject_ids = []

    def filter_all_subjects(_event=None):
        query = all_subject_search.get().strip().casefold()
        for subject, checkbox in subject_checkboxes:
            checkbox.pack_forget()

        visible_subjects = []
        for subject, checkbox in subject_checkboxes:
            searchable_text = (
                f"{subject.get('subject_code', '')} "
                f"{subject.get('subject_title', '')} "
                f"{subject.get('year_level', '')} "
                f"{subject.get('semester', '')}"
            ).casefold()
            if not query or query in searchable_text:
                visible_subjects.append((subject, checkbox))

        sort_choice = subject_sort_menu.get()
        if sort_choice == "Subject Code A-Z":
            visible_subjects.sort(
                key=lambda item: str(item[0].get("subject_code", "")).casefold()
            )
        elif sort_choice == "Subject Code Z-A":
            visible_subjects.sort(
                key=lambda item: str(item[0].get("subject_code", "")).casefold(),
                reverse=True
            )
        elif sort_choice == "Title A-Z":
            visible_subjects.sort(
                key=lambda item: str(item[0].get("subject_title", "")).casefold()
            )
        elif sort_choice == "Year Level":
            visible_subjects.sort(
                key=lambda item: (
                    normalize_curriculum_year_level(
                        item[0].get("year_level", "")
                    ).casefold(),
                    str(item[0].get("semester", "")).casefold(),
                    str(item[0].get("subject_code", "")).casefold()
                )
            )

        for _subject, checkbox in visible_subjects:
            checkbox.pack(anchor="w", fill="x", padx=12, pady=7)

    all_subject_search.bind("<KeyRelease>", filter_all_subjects)
    subject_sort_menu.configure(command=lambda _value: filter_all_subjects())

    def update_selected_units():
        total_units = sum(
            subject["units"]
            for subject, checkbox in subject_checkboxes
            if checkbox.get()
        )
        total_units_label.configure(
            text=f"Selected Units: {total_units}"
        )

    def select_recommended_subjects():
        for subject, checkbox in subject_checkboxes:
            checkbox.deselect()
            if subject["curriculum_subject_id"] in recommended_subject_ids:
                checkbox.select()
        update_selected_units()

    def load_subjects_for_student(_value=None):
        for widget in subject_frame.winfo_children():
            widget.destroy()
        for widget in recommendation_list.winfo_children():
            widget.destroy()
        subject_checkboxes.clear()
        recommended_subject_ids.clear()
        total_units_label.configure(text="Selected Units: 0")
        recommendation_count_label.configure(text="0 recommended subjects")
        all_subject_search.delete(0, "end")

        selected_student = student_lookup[student_menu.get()]
        student_record_id = selected_student[0]
        student_year_level = str(selected_student[3] or "").strip().casefold()
        selected_period = period_lookup[period_menu.get()]
        selected_semester = next(
            (
                str(period[2]).strip().casefold()
                for period in periods
                if period[0] == selected_period
            ),
            ""
        )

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

        completed_ids = get_completed_curriculum_subject_ids(student_record_id)
        recommended_subjects = []

        for subject in subjects:
            prerequisite_status = subject.get("prerequisite_status") or []
            prerequisites_satisfied = all(
                item.get("satisfied") is True
                for item in prerequisite_status
            )
            is_completed = subject["curriculum_subject_id"] in completed_ids
            matches_year = normalize_curriculum_year_level(subject.get("year_level")).casefold() == normalize_curriculum_year_level(student_year_level).casefold()
            matches_semester = str(subject.get("semester") or "").strip().casefold() == selected_semester

            if (
                matches_year
                and matches_semester
                and prerequisites_satisfied
                and not is_completed
            ):
                recommended_subjects.append(subject)
                recommended_subject_ids.append(subject["curriculum_subject_id"])

        if recommended_subjects:
            for subject in recommended_subjects:
                ctk.CTkLabel(
                    recommendation_list,
                    text=(
                        f"✓  {subject['subject_code']} - {subject['subject_title']} "
                        f"({subject['units']} units)"
                    ),
                    font=("Arial", 11),
                    text_color="#287A45",
                    anchor="w"
                ).pack(anchor="w", fill="x", padx=8, pady=3)
        else:
            ctk.CTkLabel(
                recommendation_list,
                text="No subjects currently meet all recommendation criteria.",
                font=("Arial", 11),
                text_color="#6B587D"
            ).pack(anchor="w", padx=8, pady=8)

        recommendation_count_label.configure(
            text=f"{len(recommended_subjects)} recommended subject(s)"
        )

        for subject in subjects:
            prerequisite = subject.get("prerequisite") or "None"
            corequisite = subject.get("corequisite") or "None"
            prerequisite_status = subject.get("prerequisite_status") or []
            is_completed = subject["curriculum_subject_id"] in completed_ids
            matches_year = normalize_curriculum_year_level(subject.get("year_level")).casefold() == normalize_curriculum_year_level(student_year_level).casefold()
            matches_semester = str(subject.get("semester") or "").strip().casefold() == selected_semester
            unmet_prerequisites = [
                item.get("prerequisite", "Unknown prerequisite")
                for item in prerequisite_status
                if item.get("satisfied") is not True
            ]

            if is_completed:
                reason = "COMPLETED - passing grade on record (release not required)"
            elif subject["curriculum_subject_id"] in recommended_subject_ids:
                reason = "RECOMMENDED"
            else:
                reasons = []
                if not matches_year:
                    reasons.append("different year level")
                if not matches_semester:
                    reasons.append("different semester")
                if unmet_prerequisites:
                    reasons.append(
                        "prerequisite not satisfied: " + ", ".join(unmet_prerequisites)
                    )
                if not reasons:
                    reasons.append("not included in current recommendation set")
                reason = "NOT RECOMMENDED - " + "; ".join(reasons)

            label = (
                f"{subject['subject_code']} - {subject['subject_title']} "
                f"({subject['units']} units) | "
                f"{subject['year_level']} - {subject['semester']}\n"
                f"Prerequisite: {prerequisite} | Corequisite: {corequisite}\n"
                f"{reason}"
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
            if is_completed:
                checkbox.configure(state="disabled")
            subject_checkboxes.append((subject, checkbox))

        filter_all_subjects()

    select_recommended_button = create_styled_button(
        recommendation_panel,
        text="Select Recommended Subjects",
        height=34,
        fg_color="#352447",
        hover_color="#59436F",
        command=select_recommended_subjects
    )
    select_recommended_button.pack(anchor="e", padx=12, pady=(0, 10))

    student_menu.configure(command=load_subjects_for_student)
    period_menu.configure(command=load_subjects_for_student)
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

    save_button = create_styled_button(
        button_row,
        text="Save Subject Selection",
        height=40,
        fg_color="#352447",
        hover_color="#59436F",
        command=save_selection
    )
    save_button.pack(side="right", padx=(8, 0))

    close_button = create_styled_button(
        button_row,
        text="Close",
        height=40,
        fg_color="#777777",
        hover_color="#5F5F5F",
        command=selection_window.destroy
    )
    close_button.pack(side="right")


def open_bulk_subject_assignment_window():
    from BE_ProgramChairBulk import (
        get_bulk_subject_assignment_candidates,
        bulk_assign_regular_students
    )
    from BE_ProgramChair import get_curriculum_with_prerequisites

    periods = get_academic_periods()
    if not periods:
        messagebox.showerror(
            "Bulk Subject Assignment",
            "No academic period is available.",
            parent=app
        )
        return

    year_levels = sorted(
        {str(row[4]).strip() for row in curriculum if row[4]},
        key=lambda value: (
            normalize_curriculum_year_level(value).casefold(),
            value.casefold()
        )
    )
    if not year_levels:
        messagebox.showerror(
            "Bulk Subject Assignment",
            "No curriculum year levels are available.",
            parent=app
        )
        return

    window = ctk.CTkToplevel(app)
    window.title("Program Chair - Bulk Subject Assignment")
    window.geometry("1120x760")
    window.minsize(900, 620)
    window.configure(fg_color="#F6F3F8")
    bring_window_to_front(window)

    ctk.CTkLabel(
        window,
        text="Bulk Subject Assignment - Regular Students",
        font=("Arial", 23, "bold"),
        text_color="#352447"
    ).pack(anchor="w", padx=22, pady=(18, 4))
    ctk.CTkLabel(
        window,
        text="Assign one subject set to verified Regular students in the same year level. Irregular students remain on individual assignment.",
        font=("Arial", 12),
        text_color="#6B587D",
        wraplength=1050,
        justify="left"
    ).pack(anchor="w", padx=22, pady=(0, 12))

    controls = ctk.CTkFrame(window, fg_color="#FFFFFF", corner_radius=10)
    controls.pack(fill="x", padx=18, pady=(0, 10))
    controls.grid_columnconfigure((0, 1), weight=1)

    period_labels = [f"{row[1]} - {row[2]}" for row in periods]
    period_lookup = {
        f"{row[1]} - {row[2]}": row[0] for row in periods
    }
    period_menu = ctk.CTkOptionMenu(
        controls, values=period_labels, height=36,
        fg_color="#352447", button_color="#59436F",
        button_hover_color="#49365F"
    )
    period_menu.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
    period_menu.set(period_labels[0])

    year_menu = ctk.CTkOptionMenu(
        controls, values=year_levels, height=36,
        fg_color="#352447", button_color="#59436F",
        button_hover_color="#49365F"
    )
    year_menu.grid(row=1, column=1, sticky="ew", padx=12, pady=(0, 12))
    year_menu.set(year_levels[0])

    ctk.CTkLabel(
        controls, text="Academic Period", font=("Arial", 11, "bold"),
        text_color="#352447"
    ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 3))
    ctk.CTkLabel(
        controls, text="Year Level", font=("Arial", 11, "bold"),
        text_color="#352447"
    ).grid(row=0, column=1, sticky="w", padx=12, pady=(10, 3))

    body = ctk.CTkFrame(window, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=18, pady=(0, 10))
    body.grid_columnconfigure((0, 1), weight=1)
    body.grid_rowconfigure(0, weight=1)

    student_panel = ctk.CTkFrame(body, fg_color="#FFFFFF", corner_radius=10)
    student_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    subject_panel = ctk.CTkFrame(body, fg_color="#FFFFFF", corner_radius=10)
    subject_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

    ctk.CTkLabel(
        student_panel, text="Eligible Regular Students",
        font=("Arial", 16, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=12, pady=(12, 3))
    student_count_label = ctk.CTkLabel(
        student_panel, text="0 students available",
        font=("Arial", 11), text_color="#6B587D"
    )
    student_count_label.pack(anchor="w", padx=12, pady=(0, 6))
    student_list = ctk.CTkScrollableFrame(
        student_panel, fg_color="#F6F3F8", corner_radius=8
    )
    student_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    ctk.CTkLabel(
        subject_panel, text="Subjects to Assign",
        font=("Arial", 16, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=12, pady=(12, 3))
    ctk.CTkLabel(
        subject_panel,
        text="Current year/semester recommendations are preselected. Other subjects can be selected, but rule warnings will be recorded.",
        font=("Arial", 10), text_color="#6B587D",
        wraplength=470, justify="left"
    ).pack(anchor="w", padx=12, pady=(0, 6))
    subject_list = ctk.CTkScrollableFrame(
        subject_panel, fg_color="#F6F3F8", corner_radius=8
    )
    subject_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    candidate_checks = []
    subject_checks = []
    candidates_cache = []

    def load_subjects(candidate_rows, period_id):
        for widget in subject_list.winfo_children():
            widget.destroy()
        subject_checks.clear()
        if not candidate_rows:
            ctk.CTkLabel(
                subject_list,
                text="Select a period/year level with eligible students first.",
                font=("Arial", 12), text_color="#777777",
                wraplength=430
            ).pack(anchor="w", padx=10, pady=15)
            return

        ok, subjects = get_curriculum_with_prerequisites(
            user_id, candidate_rows[0][0]
        )
        if not ok:
            ctk.CTkLabel(
                subject_list, text=str(subjects),
                font=("Arial", 12), text_color="#B00020"
            ).pack(anchor="w", padx=10, pady=15)
            return

        period_semester = next(
            (str(row[2]).strip().casefold() for row in periods if row[0] == period_id),
            ""
        )
        chosen_year = normalize_curriculum_year_level(year_menu.get()).casefold()
        for subject in subjects:
            subject_year = normalize_curriculum_year_level(
                subject.get("year_level")
            ).casefold()
            subject_semester = str(subject.get("semester") or "").strip().casefold()
            prerequisites_ok = all(
                item.get("satisfied") is True
                for item in (subject.get("prerequisite_status") or [])
            )
            recommended = (
                subject_year == chosen_year
                and subject_semester == period_semester
                and prerequisites_ok
            )
            label = (
                f"{subject['subject_code']} - {subject['subject_title']} "
                f"({subject['units']} units)\n"
                f"{subject.get('year_level')} / {subject.get('semester')}"
            )
            checkbox = ctk.CTkCheckBox(
                subject_list, text=label, font=("Arial", 11),
                text_color="#352447", fg_color="#352447",
                hover_color="#59436F"
            )
            checkbox.pack(anchor="w", fill="x", padx=8, pady=6)
            if recommended:
                checkbox.select()
            subject_checks.append((subject, checkbox))

    def refresh_candidates(_value=None):
        nonlocal candidates_cache
        for widget in student_list.winfo_children():
            widget.destroy()
        candidate_checks.clear()
        period_id = period_lookup[period_menu.get()]
        ok, rows = get_bulk_subject_assignment_candidates(
            user_id, period_id, year_menu.get()
        )
        if not ok:
            candidates_cache = []
            student_count_label.configure(text="Unable to load students")
            ctk.CTkLabel(
                student_list, text=str(rows),
                font=("Arial", 12), text_color="#B00020"
            ).pack(anchor="w", padx=10, pady=12)
            load_subjects([], period_id)
            return

        candidates_cache = rows
        student_count_label.configure(
            text=f"{len(rows)} eligible verified Regular student(s) | Max 10 per batch"
        )
        if not rows:
            ctk.CTkLabel(
                student_list,
                text="No eligible Regular students. Check the selected period, year level, and verification status.",
                font=("Arial", 12), text_color="#777777",
                wraplength=430, justify="left"
            ).pack(anchor="w", padx=10, pady=15)
        for row in rows:
            checkbox = ctk.CTkCheckBox(
                student_list,
                text=f"{row[1]} | {row[2]}",
                font=("Arial", 11), text_color="#352447",
                fg_color="#352447", hover_color="#59436F"
            )
            checkbox.pack(anchor="w", fill="x", padx=8, pady=5)

            def enforce_student_limit(check=checkbox):
                selected_count = sum(
                    1 for _student, item in candidate_checks if item.get()
                )
                if check.get() and selected_count > 10:
                    check.deselect()
                    messagebox.showwarning(
                        "Bulk Assignment Limit",
                        "You can select up to 10 students per batch. "
                        "Complete this batch, then process the remaining students.",
                        parent=window
                    )

            checkbox.configure(command=enforce_student_limit)
            candidate_checks.append((row, checkbox))
            if len(candidate_checks) <= 10:
                checkbox.select()
        load_subjects(rows, period_id)

    period_menu.configure(command=refresh_candidates)
    year_menu.configure(command=refresh_candidates)
    refresh_candidates()

    def select_all_students():
        for index, (_row, checkbox) in enumerate(candidate_checks):
            if index < 10:
                checkbox.select()
            else:
                checkbox.deselect()
        if len(candidate_checks) > 10:
            messagebox.showinfo(
                "Bulk Assignment Limit",
                "Only the first 10 students are selected. Process the remaining students in another batch.",
                parent=window
            )

    def clear_students():
        for _row, checkbox in candidate_checks:
            checkbox.deselect()

    actions = ctk.CTkFrame(window, fg_color="transparent")
    actions.pack(fill="x", padx=18, pady=(0, 16))

    create_styled_button(
        actions, text="Select All Students", height=34,
        command=select_all_students
    ).pack(side="left", padx=(0, 6))
    create_styled_button(
        actions, text="Clear Students", height=34,
        fg_color="#777777", hover_color="#5F5F5F",
        command=clear_students
    ).pack(side="left")

    reason_entry = ctk.CTkEntry(
        actions, placeholder_text="Required if rule warnings appear (override reason)",
        height=34, width=290
    )
    reason_entry.pack(side="left", padx=8, fill="x", expand=True)

    def save_bulk_assignment():
        selected_students = [
            row[0] for row, checkbox in candidate_checks if checkbox.get()
        ]
        selected_subjects = [
            subject["curriculum_subject_id"]
            for subject, checkbox in subject_checks if checkbox.get()
        ]
        if not selected_students or not selected_subjects:
            messagebox.showwarning(
                "Bulk Subject Assignment",
                "Select at least one student and one subject.",
                parent=window
            )
            return
        confirmed = messagebox.askyesno(
            "Confirm Bulk Assignment",
            f"Assign {len(selected_subjects)} selected subject(s) to "
            f"{len(selected_students)} Regular student(s)?\n\n"
            "Prerequisite/corequisite/year/semester mismatches will be saved as warnings. "
            "A documented override reason is required if any warning applies. "
            "This action creates their For Assessment enrollments.",
            parent=window
        )
        if not confirmed:
            return

        save_button.configure(state="disabled", text="Saving...")
        window.update_idletasks()
        saved, result = bulk_assign_regular_students(
            user_id,
            period_lookup[period_menu.get()],
            year_menu.get(),
            selected_students,
            selected_subjects,
            reason_entry.get().strip()
        )
        save_button.configure(state="normal", text="SAVE BULK ASSIGNMENT")
        if not saved:
            messagebox.showerror(
                "Bulk Assignment Failed", str(result), parent=window
            )
            return

        messagebox.showinfo(
            "Bulk Assignment Saved",
            f"Successfully created {result['student_count']} enrollment(s).\n"
            f"Students with rule warnings: {result['warning_count']}\n\n"
            "You can review the resulting records in Enrollment Records.",
            parent=window
        )
        window.destroy()

    save_button = create_styled_button(
        actions, text="SAVE BULK ASSIGNMENT", height=38,
        fg_color="#352447", hover_color="#59436F",
        command=save_bulk_assignment
    )
    save_button.pack(side="right", padx=(8, 0))


success, curriculum = get_program_chair_curriculum(user_id)

if not success:
    print("Error:", curriculum)
    sys.exit()


chair_details = get_program_chair_details(user_id)

if chair_details is None:
    print("Error: Program Chair details not found.")
    sys.exit()

chair_name, program_code = chair_details
    
    
total_students = get_total_students(program_code, user_id)
for_assessment_count = get_enrollment_status_count(
    program_code,
    "For Assessment",
    user_id
)
enrolled_count = get_enrollment_status_count(
    program_code,
    "Enrolled",
    user_id
)

print("Total Students:", total_students)
print("For Assessment:", for_assessment_count)
print("Enrolled:", enrolled_count)
    
print("Program Chair User ID:", user_id)
print("Curriculum successfully loaded!")
print("Total Curriculum Subjects:", len(curriculum))


import customtkinter as ctk
from tkinter import messagebox, StringVar


def bring_window_to_front(window):
    """Raise a child window above the main dashboard when it opens."""
    window.transient(app)
    window.attributes("-topmost", True)
    window.lift()
    window.focus_force()
    window.after(250, lambda: window.attributes("-topmost", False))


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
    "Enrollment Verification",
    "Subject Selection",
    "Bulk Subject Assignment",
    "Enrollment Records",
    "Section Management"
]

navigation_actions = {
    "Student List": open_student_list_window,
    "Enrollment Verification": open_enrollment_verification_window,
    "Subject Selection": open_subject_selection_window,
    "Bulk Subject Assignment": open_bulk_subject_assignment_window,
    "Enrollment Records": open_enrollment_records_window,
    "Section Management": open_section_management_window
}

for button_text in navigation_buttons:
    nav_button = create_styled_button(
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


def logout_user():
    global user_id, chair_name, program_code

    confirm = messagebox.askyesno(
        "Confirm Logout",
        "Are you sure you want to log out?",
        parent=app
    )
    if not confirm:
        return

    user_id = None
    chair_name = None
    program_code = None

    login_path = os.path.join(os.path.dirname(__file__), "FE_Login.py")
    app.destroy()
    subprocess.Popen([sys.executable, login_path])


logoutButton = create_styled_button(
    sidebar,
    text="Logout",
    font=("Arial", 14, "bold"),
    height=40,
    corner_radius=8,
    fg_color="#8B3030",
    hover_color="#702424",
    text_color="#FFFFFF",
    command=logout_user
)
logoutButton.pack(side="bottom", fill="x", padx=15, pady=20)

app.mainloop()
