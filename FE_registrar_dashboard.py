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
    save_student_subject_grade,
    release_student_subject_grade,
)
from UI_Styles import create_styled_button, create_primary_button, create_secondary_button

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

if len(sys.argv) < 2:
    messagebox.showerror("Access Denied", "Admin or Registrar account information is missing.")
    raise SystemExit(1)

try:
    registrar_user_id = int(sys.argv[1])
except (TypeError, ValueError):
    messagebox.showerror("Access Denied", "Invalid Admin or Registrar account information.")
    raise SystemExit(1)

if not is_registrar_account(registrar_user_id):
    messagebox.showerror("Access Denied", "This dashboard is available to Admin and Registrar accounts only.")
    raise SystemExit(1)

PURPLE = "#402D5A"
GOLD = "#E5BD20"
DARK = "#252525"
MUTED = "#777777"
WHITE = "#FFFFFF"

app = ctk.CTk()
app.title("MPC Enrollment System - Registrar")
app.geometry("1500x850")
app.minsize(1250, 720)
app.configure(fg_color="#F4F1F7")

selected_student = {"record": None}
selected_subject = {"id": None, "row": None}
period_lookup = {}
student_buttons = []

# Header
header = ctk.CTkFrame(app, fg_color=PURPLE, corner_radius=0, height=76)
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
main = ctk.CTkFrame(app, fg_color="transparent")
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
period_menu = ctk.CTkOptionMenu(period_row, values=["No academic periods"], command=lambda choice: load_subjects(), fg_color=PURPLE, button_color=PURPLE, button_hover_color="#352447", height=38, font=("Arial", 13))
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
save_button = create_primary_button(editor, text="SAVE GRADE", command=lambda: save_grade(), width=220, height=46, font=("Arial", 14, "bold"), text_color="#111111")
save_button.grid(row=4, column=0, sticky="ew", padx=14, pady=6)
save_button.configure(state="disabled")
release_button = create_primary_button(editor, text="RELEASE GRADE", command=lambda: release_grade(), width=220, height=46, font=("Arial", 14, "bold"), text_color="#111111")
release_button.grid(row=5, column=0, sticky="ew", padx=14, pady=6)
release_button.configure(state="disabled")
grade_status_label = ctk.CTkLabel(editor, text="Saved grades remain unreleased until officially approved.", font=("Arial", 13), text_color=MUTED, wraplength=280, justify="left", anchor="w")
grade_status_label.grid(row=6, column=0, sticky="ew", padx=14, pady=(10, 14))
ctk.CTkLabel(right_panel, text="Workflow: select a student → choose a subject → save → release when approved.", font=("Arial", 12), text_color=MUTED, wraplength=290, justify="left").pack(anchor="w", padx=16, pady=10)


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
    students = get_registrar_students(search_entry.get())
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

    if released:
        grade_status_label.configure(
            text=f"Released grade: {grade_value}. Editing is locked.",
            text_color="#247A43"
        )
        save_button.configure(state="disabled")
        release_button.configure(state="disabled")
        grade_menu.configure(state="disabled")
    elif grade_value:
        grade_status_label.configure(
            text=f"Saved but not released: {grade_value}",
            text_color="#9A6A00"
        )
        save_button.configure(state="normal")
        release_button.configure(state="normal")
        grade_menu.configure(state="normal")
    else:
        grade_status_label.configure(
            text="No grade encoded yet. Select a grade and save it first.",
            text_color=MUTED
        )
        save_button.configure(state="normal")
        release_button.configure(state="disabled")
        grade_menu.configure(state="normal")


def load_subjects():
    for widget in subject_frame.winfo_children():
        widget.destroy()

    student = selected_student["record"]
    period_id = current_period_id()
    selected_subject["id"] = None
    selected_subject["row"] = None
    save_button.configure(state="disabled")
    release_button.configure(state="disabled")
    grade_menu.configure(state="disabled")
    selected_subject_label.configure(text="Choose a subject above.")

    if student is None:
        clear_subjects()
        return
    if period_id is None:
        clear_subjects("No academic period is available.")
        return

    rows = get_student_subjects(student[0], period_id)
    all_rows = rows[:]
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
        create_secondary_button(
            item, text="SELECT", width=90, height=40,
            font=("Arial", 13, "bold"),
            command=lambda subject=row: choose_subject(subject)
        ).pack(side="right", padx=10, pady=10)


def save_grade():
    subject_id = selected_subject["id"]
    if subject_id is None:
        messagebox.showwarning("Select Subject", "Please select an assigned subject first.")
        return
    row = selected_subject["row"]
    if grade_menu.get() not in APPROVED_GRADES:
        messagebox.showwarning("Select Grade", "Please choose an approved grade before saving.")
        return
    if row and row[10]:
        messagebox.showwarning("Grade Locked", "This grade has already been released.")
        return
    success, message = save_student_subject_grade(
        subject_id, grade_menu.get(), registrar_user_id
    )
    if success:
        messagebox.showinfo("Grade Saved", message)
        load_subjects()
        # Re-select the same subject after refreshing the list.
        refreshed = get_student_subjects(selected_student["record"][0], current_period_id())
        match = next((item for item in refreshed if item[0] == subject_id), None)
        if match:
            choose_subject(match)
    else:
        messagebox.showerror("Unable to Save Grade", message)


def release_grade():
    subject_id = selected_subject["id"]
    if subject_id is None:
        messagebox.showwarning("Select Subject", "Please select an assigned subject first.")
        return
    row = selected_subject["row"]
    if not row or not row[9]:
        messagebox.showwarning("Grade Required", "Save a grade before releasing it.")
        return
    if not messagebox.askyesno(
        "Confirm Grade Release",
        "Release this grade now? The student will be able to see it, and it cannot be edited through this screen."
    ):
        return

    success, message = release_student_subject_grade(
        subject_id, registrar_user_id
    )
    if success:
        messagebox.showinfo("Grade Released", message)
        load_subjects()
        refreshed = get_student_subjects(selected_student["record"][0], current_period_id())
        match = next((item for item in refreshed if item[0] == subject_id), None)
        if match:
            choose_subject(match)
    else:
        messagebox.showerror("Unable to Release Grade", message)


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
refresh_students()
load_periods()
clear_subjects()

app.mainloop()
