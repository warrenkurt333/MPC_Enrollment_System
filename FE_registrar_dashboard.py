"""Registrar dashboard for encoding and releasing student grades."""

import sys
import customtkinter as ctk
from tkinter import messagebox

from BE_Grades import (
    APPROVED_GRADES,
    get_registrar_students,
    get_registrar_academic_periods,
    get_student_subjects,
    is_registrar_account,
    save_all_student_period_grades,
    release_all_student_period_grades,
    correct_released_student_subject_grade,
    get_grade_correction_history,
)
from UI_Styles import create_styled_button, create_primary_button, create_secondary_button
from BE_EnrollmentRequests import (
    APPROVED_PREVIOUS_GRADES,
    get_registrar_previous_grade_queue,
    get_enrollment_request_grade_subjects,
    save_previous_subject_grades,
)

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

PURPLE = "#402D5A"
GOLD = "#E5BD20"
DARK = "#252525"
MUTED = "#777777"
WHITE = "#FFFFFF"

def build_grade_management_page(parent, registrar_user_id):
    """Render Grade Management inside the supplied dashboard content frame."""
    for child in parent.winfo_children():
        child.destroy()

    page = ctk.CTkFrame(parent, fg_color="#F4F1F7", corner_radius=0)
    page.pack(fill="both", expand=True)

    selected_student = {"record": None}
    selected_subject = {"id": None, "row": None}
    draft_grades = {}
    period_lookup = {}
    student_buttons = []
    
    # Header
    header = ctk.CTkFrame(page, fg_color=PURPLE, corner_radius=0, height=76)
    header.pack(fill="x")
    header.pack_propagate(False)
    ctk.CTkLabel(
        header, text="GRADE MANAGEMENT",
        font=("Arial", 24, "bold"), text_color=WHITE
    ).pack(side="left", padx=28, pady=18)
    ctk.CTkLabel(
        header, text="Grade Management",
        font=("Arial", 14), text_color=GOLD
    ).pack(side="right", padx=28)
    
    # Main layout: three visible columns (Students / Subjects / Grade Entry)
    main = ctk.CTkFrame(page, fg_color="transparent")
    main.pack(fill="both", expand=True, padx=16, pady=16)
    main.grid_columnconfigure(0, weight=3, minsize=300, uniform="grade_columns")
    main.grid_columnconfigure(1, weight=4, minsize=390, uniform="grade_columns")
    main.grid_columnconfigure(2, weight=3, minsize=330, uniform="grade_columns")
    main.grid_rowconfigure(0, weight=1)
    
    left_panel = ctk.CTkFrame(main, fg_color=WHITE, corner_radius=14)
    left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    middle_panel = ctk.CTkFrame(main, fg_color=WHITE, corner_radius=14)
    middle_panel.grid(row=0, column=1, sticky="nsew", padx=8)
    right_panel = ctk.CTkFrame(main, fg_color=WHITE, corner_radius=14)
    right_panel.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
    
    ctk.CTkLabel(left_panel, text="STUDENT LIST", font=("Arial", 22, "bold"), text_color=PURPLE).pack(anchor="w", padx=16, pady=(18, 10))
    search_entry = ctk.CTkEntry(left_panel, placeholder_text="Search name, ID, or program", height=42, corner_radius=8, font=("Arial", 14))
    search_entry.pack(fill="x", padx=14, pady=(0, 8))
    student_sort_menu = ctk.CTkOptionMenu(left_panel, values=["Name A–Z", "Name Z–A", "Student ID"], height=36, font=("Arial", 13), command=lambda choice: refresh_students())
    student_sort_menu.pack(fill="x", padx=14, pady=(0, 10))
    student_sort_menu.set("Name A–Z")
    student_list_frame = ctk.CTkScrollableFrame(left_panel, fg_color="#F7F5F9", corner_radius=10)
    student_list_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    
    ctk.CTkLabel(middle_panel, text="ASSIGNED SUBJECTS", font=("Arial", 22, "bold"), text_color=PURPLE).pack(anchor="w", padx=16, pady=(18, 10))
    student_info_label = ctk.CTkLabel(middle_panel, text="Select a student from the list.", font=("Arial", 14), text_color=MUTED, anchor="w", justify="left")
    student_info_label.pack(anchor="w", fill="x", padx=16, pady=(0, 10))
    period_row = ctk.CTkFrame(middle_panel, fg_color="transparent")
    period_row.pack(fill="x", padx=14, pady=(0, 8))
    ctk.CTkLabel(period_row, text="Academic Period", font=("Arial", 14, "bold"), text_color=DARK).pack(anchor="w", pady=(0, 4))
    period_menu = ctk.CTkOptionMenu(period_row, values=["No academic periods"], command=lambda choice: (selected_student.update({"record": None}), load_subjects(), refresh_students()), fg_color=PURPLE, button_color=PURPLE, button_hover_color="#352447", height=38, font=("Arial", 13))
    period_menu.pack(fill="x")
    subject_search_entry = ctk.CTkEntry(middle_panel, placeholder_text="Search subject code or title", height=40, corner_radius=8, font=("Arial", 13))
    subject_search_entry.pack(fill="x", padx=14, pady=(2, 8))
    subject_controls = ctk.CTkFrame(middle_panel, fg_color="transparent")
    subject_controls.pack(fill="x", padx=14, pady=(0, 8))
    subject_controls.grid_columnconfigure((0, 1), weight=1)
    subject_sort_menu = ctk.CTkOptionMenu(subject_controls, values=["Curriculum Order", "Subject A–Z", "Subject Z–A", "Grade Status"], height=36, font=("Arial", 12), command=lambda choice: load_subjects())
    subject_sort_menu.grid(row=0, column=0, sticky="ew", padx=(0, 4))
    subject_sort_menu.set("Curriculum Order")
    queue_filter_menu = ctk.CTkOptionMenu(subject_controls, values=["All Subjects", "Needs Encoding", "Saved / Unreleased", "Released"], height=36, font=("Arial", 12), command=lambda choice: load_subjects())
    queue_filter_menu.grid(row=0, column=1, sticky="ew", padx=(4, 0))
    queue_filter_menu.set("All Subjects")
    queue_count_label = ctk.CTkLabel(middle_panel, text="Queue: 0 subjects", font=("Arial", 12, "bold"), text_color="#8A6500", anchor="w")
    queue_count_label.pack(fill="x", padx=16, pady=(0, 6))
    batch_actions = ctk.CTkFrame(middle_panel, fg_color="transparent")
    batch_actions.pack(fill="x", padx=14, pady=(0, 8))
    batch_actions.grid_columnconfigure((0, 1), weight=1)
    create_primary_button(batch_actions, text="SAVE ALL GRADES", command=lambda: save_all_grades(), height=42, font=("Arial", 13, "bold"), text_color="#111111").grid(row=0, column=0, sticky="ew", padx=(0, 4))
    create_secondary_button(batch_actions, text="RELEASE ALL GRADES", command=lambda: release_all_grades(), height=42, font=("Arial", 13, "bold")).grid(row=0, column=1, sticky="ew", padx=(4, 0))
    subject_frame = ctk.CTkScrollableFrame(middle_panel, fg_color="#F7F5F9", corner_radius=10)
    subject_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    
    ctk.CTkLabel(right_panel, text="GRADE ENTRY", font=("Arial", 22, "bold"), text_color=PURPLE).pack(anchor="w", padx=16, pady=(18, 14))
    editor = ctk.CTkFrame(right_panel, fg_color="#F0ECF5", corner_radius=10)
    editor.pack(fill="x", padx=14, pady=(0, 12))
    editor.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(editor, text="Selected Subject", font=("Arial", 16, "bold"), text_color=PURPLE).grid(row=0, column=0, sticky="w", padx=14, pady=(14, 6))
    selected_subject_label = ctk.CTkLabel(editor, text="Choose a subject from the middle column.", font=("Arial", 14), text_color=DARK, anchor="w", justify="left", wraplength=280)
    selected_subject_label.grid(row=1, column=0, sticky="ew", padx=14, pady=6)
    ctk.CTkLabel(editor, text="Final Grade", font=("Arial", 14, "bold"), text_color=DARK).grid(row=2, column=0, sticky="w", padx=14, pady=(12, 4))
    grade_menu = ctk.CTkOptionMenu(editor, values=["Select grade"] + list(APPROVED_GRADES), height=42, font=("Arial", 14), fg_color=PURPLE, button_color=PURPLE, button_hover_color="#352447")
    grade_menu.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 12))
    grade_menu.set("Select grade")
    grade_menu.configure(state="disabled")
    grade_action_button = create_primary_button(editor, text="CORRECT RELEASED GRADE", command=lambda: save_or_correct_grade(), width=220, height=46, font=("Arial", 14, "bold"), text_color="#111111")
    grade_action_button.grid(row=4, column=0, sticky="ew", padx=14, pady=6)
    grade_action_button.configure(state="disabled")
    correction_reason_entry = ctk.CTkEntry(editor, placeholder_text="Reason for correction (required for released grades)", height=38, font=("Arial", 12))
    correction_reason_entry.grid(row=5, column=0, sticky="ew", padx=14, pady=6)
    history_button = create_secondary_button(editor, text="VIEW CORRECTION HISTORY", command=lambda: view_correction_history(), width=220, height=40, font=("Arial", 12, "bold"))
    history_button.grid(row=6, column=0, sticky="ew", padx=14, pady=6)
    history_button.configure(state="disabled")
    grade_status_label = ctk.CTkLabel(editor, text="Select a released subject to correct it. For new grades, use the batch buttons in the subject panel.", font=("Arial", 13), text_color=MUTED, wraplength=280, justify="left", anchor="w")
    grade_status_label.grid(row=7, column=0, sticky="ew", padx=14, pady=(10, 14))
    ctk.CTkLabel(right_panel, text="Enter grades beside all assigned subjects, Save All as unreleased, then Release All after review. Released grades require an audited correction.", font=("Arial", 12), text_color=MUTED, wraplength=290, justify="left").pack(anchor="w", padx=16, pady=10)
    
    
    def current_period_id():
        return period_lookup.get(period_menu.get())
    
    
    def clear_subjects(message="Select a student to view assigned subjects."):
        for widget in subject_frame.winfo_children():
            widget.destroy()
        ctk.CTkLabel(
            subject_frame, text=message, font=("Arial", 13),
            text_color=MUTED
        ).pack(padx=12, pady=24)
    
    
    def refresh_students():
        global student_buttons
        for widget in student_list_frame.winfo_children():
            widget.destroy()
        student_buttons = []
        students = get_registrar_students(search_entry.get(), current_period_id())
        sort_choice = student_sort_menu.get()
        if sort_choice == "Name A–Z":
            students.sort(key=lambda item: str(item[2]).casefold())
        elif sort_choice == "Name Z–A":
            students.sort(key=lambda item: str(item[2]).casefold(), reverse=True)
        elif sort_choice == "Student ID":
            students.sort(key=lambda item: str(item[1]).casefold())
        if not students:
            ctk.CTkLabel(
                student_list_frame, text="No students found.",
                text_color=MUTED, font=("Arial", 12)
            ).pack(pady=20)
            return
    
        for student in students:
            record_id, student_id, full_name, program, year_level = student
            label = f"{full_name}\n{student_id} • {program} • {year_level}"
            button = create_styled_button(
                student_list_frame,
                text=label,
                height=58,
                anchor="w",
                fg_color=PURPLE,
                command=lambda row=student: select_student(row)
            )
            button.pack(fill="x", padx=5, pady=4)
            student_buttons.append(button)
    
    
    def select_student(student):
        selected_student["record"] = student
        selected_subject["id"] = None
        selected_subject["row"] = None
        draft_grades.clear()
        record_id, student_id, full_name, program, year_level = student
        student_info_label.configure(
            text=f"{full_name}  |  {student_id}  |  {program}  |  {year_level}",
            text_color=DARK
        )
        selected_subject_label.configure(text="Choose a subject above.")
        grade_status_label.configure(
            text="Grades are saved as unreleased until officially approved.",
            text_color=MUTED
        )
        load_subjects()
    
    
    def choose_subject(row):
        # Row indexes follow get_student_subjects(): ID, curriculum ID, code,
        # title, units, year, semester, instructor, status, grade, released.
        selected_subject["id"] = row[0]
        selected_subject["row"] = row
        grade_value = row[9]
        released = bool(row[10]) if row[10] is not None else False
        selected_subject_label.configure(
            text=f"{row[2]} — {row[3]} ({row[4]} unit/s)"
        )
    
        if grade_value:
            grade_menu.set(str(grade_value))
        else:
            grade_menu.set("Select grade")
    
        correction_reason_entry.delete(0, "end")
        if released:
            grade_status_label.configure(
                text=f"Released grade: {grade_value}. Registrar/Admin may correct it with a reason.",
                text_color="#247A43"
            )
            grade_action_button.configure(text="CORRECT RELEASED GRADE", state="normal")
            history_button.configure(state="normal")
            grade_menu.configure(state="normal")
        elif grade_value:
            grade_status_label.configure(
                text=f"Saved but not released: {grade_value}. Use the batch Release All button after all grades are saved.",
                text_color="#9A6A00"
            )
            grade_action_button.configure(text="CORRECT RELEASED GRADE", state="disabled")
            history_button.configure(state="disabled")
            grade_menu.configure(state="disabled")
        else:
            grade_status_label.configure(
                text="No grade encoded yet. Select a grade in the subject list, then use Save All.",
                text_color=MUTED
            )
            grade_action_button.configure(text="CORRECTION ONLY", state="disabled")
            history_button.configure(state="disabled")
            grade_menu.configure(state="disabled")
    
    
    def load_subjects():
        for widget in subject_frame.winfo_children():
            widget.destroy()
    
        student = selected_student["record"]
        period_id = current_period_id()
        selected_subject["id"] = None
        selected_subject["row"] = None
        grade_action_button.configure(state="disabled", text="CORRECT RELEASED GRADE")
        history_button.configure(state="disabled")
        grade_menu.configure(state="disabled")
        correction_reason_entry.delete(0, "end")
        selected_subject_label.configure(text="Choose a subject above.")
    
        if student is None:
            clear_subjects()
            return
        if period_id is None:
            clear_subjects("No academic period is available.")
            return
    
        rows = get_student_subjects(student[0], period_id)
        all_rows = rows[:]
        for subject_row in all_rows:
            draft_grades.setdefault(subject_row[0], str(subject_row[9]).strip().upper() if subject_row[9] else "")
        subject_term = subject_search_entry.get().strip().casefold()
        if subject_term:
            rows = [row for row in rows if subject_term in str(row[2]).casefold() or subject_term in str(row[3]).casefold()]
    
        queue_choice = queue_filter_menu.get()
        if queue_choice == "Needs Encoding":
            rows = [row for row in rows if not row[9] and not row[10]]
        elif queue_choice == "Saved / Unreleased":
            rows = [row for row in rows if row[9] and not row[10]]
        elif queue_choice == "Released":
            rows = [row for row in rows if bool(row[10])]
    
        sort_choice = subject_sort_menu.get()
        if sort_choice == "Subject A–Z":
            rows.sort(key=lambda row: str(row[3]).casefold())
        elif sort_choice == "Subject Z–A":
            rows.sort(key=lambda row: str(row[3]).casefold(), reverse=True)
        elif sort_choice == "Grade Status":
            rows.sort(key=lambda row: (2 if row[10] else (1 if row[9] else 0), str(row[3]).casefold()))
    
        queue_total = sum(1 for row in all_rows if not row[10])
        queue_count_label.configure(text=f"Queue: {queue_total} subjects awaiting encoding/release")
        if not rows:
            clear_subjects("No subjects have been assigned to this student for this period.")
            return
    
        for row in rows:
            grade_value = row[9] if row[9] else "—"
            released = bool(row[10]) if row[10] is not None else False
            state_text = "Released" if released else ("Saved / Unreleased" if row[9] else "No grade")
            details = f"{row[2]}  |  {row[3]}\n{row[5]} • {row[6]} • {row[4]} unit/s\nGrade: {grade_value}    Status: {state_text}"
            item = ctk.CTkFrame(subject_frame, fg_color=WHITE, corner_radius=8)
            item.pack(fill="x", padx=5, pady=4)
            ctk.CTkLabel(
                item, text=details, font=("Arial", 14),
                text_color=DARK, justify="left", anchor="w"
            ).pack(side="left", fill="x", expand=True, padx=12, pady=10)
            grade_picker = ctk.CTkOptionMenu(
                item, values=["Select grade"] + list(APPROVED_GRADES),
                width=112, height=38, font=("Arial", 12),
                fg_color=PURPLE, button_color=PURPLE,
                command=lambda value, sid=row[0]: draft_grades.__setitem__(sid, value)
            )
            grade_picker.set(str(row[9]) if released else (draft_grades.get(row[0]) or "Select grade"))
            if released:
                grade_picker.configure(state="disabled")
            grade_picker.pack(side="right", padx=5, pady=8)
            create_secondary_button(
                item, text="SELECT", width=82, height=38,
                font=("Arial", 12, "bold"),
                command=lambda subject=row: choose_subject(subject)
            ).pack(side="right", padx=5, pady=8)
    
    
    def save_all_grades():
        student = selected_student["record"]
        period_id = current_period_id()
        if student is None or period_id is None:
            messagebox.showwarning("Select Student", "Select a student and academic period first.")
            return
        rows = get_student_subjects(student[0], period_id)
        if not rows:
            messagebox.showwarning("No Subjects", "No assigned subjects found.")
            return
        values = {}
        missing = []
        for row in rows:
            if row[10]:
                values[row[0]] = str(row[9]).strip().upper()
                continue
            value = str(draft_grades.get(row[0], "")).strip().upper()
            if value not in APPROVED_GRADES:
                missing.append(f"{row[2]} — {row[3]}")
            else:
                values[row[0]] = value
        if missing:
            messagebox.showwarning("Incomplete Grades", "Enter a grade for every assigned subject:\n\n" + "\n".join(missing[:10]))
            return
        confirm = f"Student: {student[2]} ({student[1]})\nPeriod: {period_menu.get()}\nSubjects: {len(rows)}\n\nSave all grades as UNRELEASED? Students cannot view them yet."
        if not messagebox.askyesno("Confirm Save All", confirm):
            return
        ok, msg = save_all_student_period_grades(student[0], period_id, values, registrar_user_id)
        if ok:
            messagebox.showinfo("Grades Saved", msg)
            load_subjects()
        else:
            messagebox.showerror("Unable to Save", msg)
    
    
    def release_all_grades():
        student = selected_student["record"]
        period_id = current_period_id()
        if student is None or period_id is None:
            messagebox.showwarning("Select Student", "Select a student and academic period first.")
            return
        rows = get_student_subjects(student[0], period_id)
        if not rows:
            messagebox.showwarning("No Subjects", "No assigned subjects found.")
            return
        missing = [row for row in rows if not row[9]]
        if missing:
            messagebox.showwarning("Grades Incomplete", f"{len(missing)} subject(s) have no saved grade. Save all grades first.")
            return
        waiting = [row for row in rows if not row[10]]
        if not waiting:
            messagebox.showinfo("Already Released", "All grades are already released.")
            return
        confirm = f"Student: {student[2]} ({student[1]})\nPeriod: {period_menu.get()}\nGrades to release: {len(waiting)}\n\nRelease all saved grades? The student can view them."
        if not messagebox.askyesno("Confirm Release All", confirm):
            return
        ok, msg = release_all_student_period_grades(student[0], period_id, registrar_user_id)
        if ok:
            messagebox.showinfo("Grades Released", msg)
            load_subjects()
        else:
            messagebox.showerror("Unable to Release", msg)
    
    
    def save_or_correct_grade():
        subject_id = selected_subject["id"]
        row = selected_subject["row"]
        if subject_id is None or not row or not row[10]:
            messagebox.showinfo("Batch Workflow", "Use SAVE ALL GRADES and RELEASE ALL GRADES for unreleased subjects.")
            return
        grade_value = grade_menu.get()
        if grade_value not in APPROVED_GRADES:
            messagebox.showwarning("Select Grade", "Choose an approved grade.")
            return
        student = selected_student["record"]
        reason = correction_reason_entry.get().strip()
        if not reason:
            messagebox.showwarning("Reason Required", "Enter a reason for this correction.")
            return
        confirm = f"STUDENT: {student[2]} ({student[1]})\nSUBJECT: {row[2]} — {row[3]}\nPREVIOUS: {row[9]}\nCORRECTED: {grade_value}\nREASON: {reason}\n\nConfirm correction? It will be recorded in audit history."
        if not messagebox.askyesno("Confirm Correction", confirm):
            return
        ok, msg = correct_released_student_subject_grade(subject_id, grade_value, registrar_user_id, reason)
        if ok:
            messagebox.showinfo("Grade Corrected", msg)
            load_subjects()
            updated = get_student_subjects(student[0], current_period_id())
            match = next((item for item in updated if item[0] == subject_id), None)
            if match:
                choose_subject(match)
        else:
            messagebox.showerror("Unable to Correct", msg)
    
    
    def view_correction_history():
        subject_id = selected_subject["id"]
        if subject_id is None:
            messagebox.showwarning("Select Subject", "Please select a subject first.")
            return
    
        history = get_grade_correction_history(subject_id)
        if not history:
            messagebox.showinfo("Correction History", "No corrections have been recorded for this subject.")
            return
    
        lines = []
        for previous, corrected, reason, changed_by, changed_at in history:
            lines.append(
                f"{previous} → {corrected}\n"
                f"By: {changed_by}\n"
                f"When: {changed_at}\n"
                f"Reason: {reason}"
            )
        messagebox.showinfo("Grade Correction History", "\n\n".join(lines))
    
    
    def load_periods():
        periods = get_registrar_academic_periods()
        period_lookup.clear()
        labels = []
        for period_id, school_year, semester in periods:
            label = f"{school_year} • {semester}"
            period_lookup[label] = period_id
            labels.append(label)
        if labels:
            period_menu.configure(values=labels)
            period_menu.set(labels[0])
        else:
            period_menu.configure(values=["No academic periods"])
            period_menu.set("No academic periods")
    
    
    search_entry.bind("<KeyRelease>", lambda event: refresh_students())
    subject_search_entry.bind("<KeyRelease>", lambda event: load_subjects())
    load_periods()
    refresh_students()
    clear_subjects()
    


def build_previous_grade_queue_page(parent, registrar_user_id):
    """Render the Registrar queue for encoding prior academic-history grades."""
    for child in parent.winfo_children():
        child.destroy()

    page = ctk.CTkFrame(parent, fg_color="#F4F1F7", corner_radius=0)
    page.pack(fill="both", expand=True)
    ctk.CTkLabel(
        page, text="PREVIOUS GRADES QUEUE",
        font=("Arial", 25, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=24, pady=(22, 4))
    ctk.CTkLabel(
        page,
        text="Encode grades for previous subjects after Registrar verification. These grades remain UNRELEASED until enrollment is confirmed.",
        font=("Arial", 13), text_color=MUTED, wraplength=1100, justify="left"
    ).pack(anchor="w", padx=24, pady=(0, 14))

    columns = ctk.CTkFrame(page, fg_color="transparent")
    columns.pack(fill="both", expand=True, padx=18, pady=(0, 18))
    columns.grid_columnconfigure(0, weight=2, uniform="previous_grade")
    columns.grid_columnconfigure(1, weight=3, uniform="previous_grade")
    columns.grid_rowconfigure(0, weight=1)

    queue_panel = ctk.CTkFrame(columns, fg_color=WHITE, corner_radius=12)
    queue_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    grade_panel = ctk.CTkFrame(columns, fg_color=WHITE, corner_radius=12)
    grade_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    ctk.CTkLabel(
        queue_panel, text="VERIFIED ENROLLMENT REQUESTS",
        font=("Arial", 17, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=14, pady=(16, 10))
    queue_list = ctk.CTkScrollableFrame(queue_panel, fg_color="#F7F5F9")
    queue_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    selected = {"request_id": None, "student": None}
    grade_values = {}

    ctk.CTkLabel(
        grade_panel, text="PREVIOUS SUBJECT GRADES",
        font=("Arial", 17, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=16, pady=(16, 6))
    student_label = ctk.CTkLabel(
        grade_panel, text="Select a student from the queue.",
        font=("Arial", 13), text_color=MUTED, anchor="w", justify="left"
    )
    student_label.pack(anchor="w", padx=16, pady=(0, 10))
    subject_list = ctk.CTkScrollableFrame(
        grade_panel, fg_color="#F7F5F9", height=400
    )
    subject_list.pack(fill="both", expand=True, padx=12, pady=(0, 10))
    save_button = create_styled_button(
        grade_panel, text="SAVE ALL PREVIOUS GRADES AS UNRELEASED",
        height=42, fg_color=GOLD, hover_color="#D4AC18",
        text_color="#111111", state="disabled"
    )
    save_button.pack(fill="x", padx=14, pady=(0, 14))

    def load_request(request):
        request_id = request[0]
        selected["request_id"] = request_id
        selected["student"] = request
        grade_values.clear()
        ok, subjects = get_enrollment_request_grade_subjects(
            registrar_user_id, request_id
        )
        if not ok:
            messagebox.showerror("Unable to Load Subjects", str(subjects), parent=page)
            return
        student_label.configure(
            text=f"{request[3]} ({request[2]})\n{request[4]} • {request[5]} • {request[6]}\n{request[7]} / {request[8]} • {request[9]}"
        )
        for widget in subject_list.winfo_children():
            widget.destroy()
        if not subjects:
            ctk.CTkLabel(
                subject_list,
                text="No previous subjects were submitted. Save this request to pass it to Program Chair for manual academic-history verification.",
                font=("Arial", 13), text_color=MUTED,
                wraplength=540, justify="left"
            ).pack(anchor="w", padx=12, pady=18)
        for subject in subjects:
            subject_id, code, title, instructor, saved_grade, encoded_at = subject
            row = ctk.CTkFrame(subject_list, fg_color=WHITE, corner_radius=8)
            row.pack(fill="x", padx=5, pady=5)
            ctk.CTkLabel(
                row,
                text=f"{code} — {title}\nPrevious instructor: {instructor or 'Not provided'}",
                font=("Arial", 13), text_color=DARK,
                anchor="w", justify="left"
            ).pack(side="left", fill="x", expand=True, padx=10, pady=10)
            menu = ctk.CTkOptionMenu(
                row, values=["Select grade"] + list(APPROVED_PREVIOUS_GRADES),
                width=118, height=36, fg_color=PURPLE,
                button_color=PURPLE,
                command=lambda value, sid=subject_id: grade_values.__setitem__(sid, value)
            )
            menu.set(saved_grade if saved_grade else "Select grade")
            grade_values[subject_id] = saved_grade or ""
            menu.pack(side="right", padx=8, pady=8)
        save_button.configure(state="normal")

    def save_grades():
        request_id = selected["request_id"]
        request = selected["student"]
        if request_id is None or request is None:
            messagebox.showwarning("Select Student", "Select an enrollment request first.", parent=page)
            return
        ok, subjects = get_enrollment_request_grade_subjects(registrar_user_id, request_id)
        if not ok:
            messagebox.showerror("Unable to Load Subjects", str(subjects), parent=page)
            return
        missing = [
            f"{item[1]} — {item[2]}"
            for item in subjects
            if grade_values.get(item[0]) not in APPROVED_PREVIOUS_GRADES
        ]
        if missing:
            messagebox.showwarning(
                "Incomplete Grades",
                "Select a valid grade for every previous subject:\n\n" + "\n".join(missing[:12]),
                parent=page
            )
            return
        if not messagebox.askyesno(
            "Confirm Previous Grades",
            f"Student: {request[3]} ({request[2]})\nPrevious subjects: {len(subjects)}\n\nSave these grades as UNRELEASED? They will be sent to Program Chair for verification and will not appear as official grades yet.",
            parent=page
        ):
            return
        saved, message = save_previous_subject_grades(
            registrar_user_id, request_id, grade_values
        )
        if not saved:
            messagebox.showerror("Unable to Save Grades", str(message), parent=page)
            return
        messagebox.showinfo("Previous Grades Saved", str(message), parent=page)
        refresh_queue()
        load_request(request)

    save_button.configure(command=save_grades)

    def refresh_queue():
        for widget in queue_list.winfo_children():
            widget.destroy()
        ok, requests = get_registrar_previous_grade_queue(registrar_user_id)
        if not ok:
            ctk.CTkLabel(queue_list, text=str(requests), text_color="#B00020").pack(padx=10, pady=10)
            return
        if not requests:
            ctk.CTkLabel(
                queue_list, text="No Registrar-verified requests are waiting for previous-grade encoding.",
                font=("Arial", 13), text_color=MUTED, wraplength=300
            ).pack(padx=12, pady=18)
            return
        for request in requests:
            request_id, student_record_id, student_id, full_name, program, year_level, student_type, school_year, semester, status, subject_count, graded_count = request
            label = (
                f"{full_name}\n{student_id} • {program} • {student_type}\n"
                f"{school_year} / {semester}\n{graded_count or 0}/{subject_count} grades • {status}"
            )
            create_styled_button(
                queue_list, text=label, height=78, anchor="w",
                fg_color=PURPLE,
                command=lambda item=request: load_request(item)
            ).pack(fill="x", padx=5, pady=5)

    refresh_queue()


def main():
    """Compatibility launcher; all management roles use the shared dashboard."""
    import FE_admin_dashboard  # The shared dashboard reads the existing user_id argument.



if __name__ == "__main__":
    main()
