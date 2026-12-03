"""Registrar dashboard pages for enrollment verification and previous-grade encoding."""

import customtkinter as ctk
from tkinter import messagebox

from UI_Styles import create_styled_button, apply_app_theme, COLORS, FONTS
from BE_EnrollmentRequests import (
    get_enrollment_control_status,
    get_enrollment_control_details,
    create_academic_period,
    set_enrollment_control,
    APPROVED_PREVIOUS_GRADES,
    get_registrar_previous_grade_queue,
    get_enrollment_request_grade_subjects,
    save_previous_subject_grades,
)
from BE_Grades import (
    get_registrar_students,
    get_registrar_academic_periods,
    get_student_subjects,
    set_student_subject_drop,
)
from EAF_Print import open_eaf_print_preview
from BE_EAF import (
    FEE_CATEGORIES,
    get_registrar_eaf_queue,
    get_registrar_recent_released_eafs,
    get_eaf_details,
    save_eaf_draft,
    release_eaf,
)
from BE_StudentDocuments import (
    get_documents_for_registrar,
    review_student_document,
    get_document_storage_path,
)
import os

apply_app_theme()

PURPLE = COLORS["purple"]
GOLD = COLORS["gold"]
DARK = COLORS["text"]
MUTED = COLORS["muted"]
WHITE = COLORS["white"]

def build_previous_grade_queue_page(parent, registrar_user_id):
    """Render the Registrar queue for encoding prior academic-history grades."""
    for child in parent.winfo_children():
        child.destroy()

    page = ctk.CTkFrame(parent, fg_color=COLORS["background"], corner_radius=0)
    page.pack(fill="both", expand=True)
    ctk.CTkLabel(
        page, text="PREVIOUS GRADES QUEUE",
        font=("Segoe UI", 25, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=24, pady=(22, 4))
    ctk.CTkLabel(
        page,
        text="Encode available previous-subject grades. Save partial entries while missing grades remain in Pending Grades; completed entries proceed to Program Chair verification.",
        font=("Segoe UI", 13), text_color=MUTED, wraplength=1100, justify="left"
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
        queue_panel, text="PREVIOUS GRADES QUEUE",
        font=("Segoe UI", 17, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=14, pady=(16, 10))
    queue_filter = ctk.CTkOptionMenu(
        queue_panel,
        values=["All", "Pending Grades", "Previous Grades Encoded"],
        width=220, height=34, fg_color=PURPLE,
        button_color=PURPLE,
        command=lambda _value: refresh_queue()
    )
    queue_filter.set("All")
    queue_filter.pack(anchor="w", padx=14, pady=(0, 8))
    queue_list = ctk.CTkScrollableFrame(queue_panel, fg_color=COLORS["surface_alt"])
    queue_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    selected = {"request_id": None, "student": None}
    grade_values = {}

    ctk.CTkLabel(
        grade_panel, text="PREVIOUS SUBJECT GRADES",
        font=("Segoe UI", 17, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=16, pady=(16, 6))
    student_label = ctk.CTkLabel(
        grade_panel, text="Select a student from the queue.",
        font=("Segoe UI", 13), text_color=MUTED, anchor="w", justify="left"
    )
    student_label.pack(anchor="w", padx=16, pady=(0, 10))
    subject_list = ctk.CTkScrollableFrame(
        grade_panel, fg_color=COLORS["surface_alt"], height=400
    )
    subject_list.pack(fill="both", expand=True, padx=12, pady=(0, 10))
    save_button = create_styled_button(
        grade_panel, text="SAVE AVAILABLE PREVIOUS GRADES",
        height=42, fg_color=GOLD, hover_color=COLORS["gold_hover"],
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
                font=("Segoe UI", 13), text_color=MUTED,
                wraplength=540, justify="left"
            ).pack(anchor="w", padx=12, pady=18)
        for subject in subjects:
            (subject_id, code, title, instructor, saved_grade, encoded_at,
             school_year, semester) = subject
            row = ctk.CTkFrame(subject_list, fg_color=WHITE, corner_radius=8)
            row.pack(fill="x", padx=5, pady=5)
            ctk.CTkLabel(
                row,
                text=(
                    f"{code} — {title}\n"
                    f"Term: {school_year or 'Not provided'} / {semester or 'Not provided'}\n"
                    f"Previous instructor: {instructor or 'Not provided'}"
                ),
                font=("Segoe UI", 13), text_color=DARK,
                anchor="w", justify="left"
            ).pack(side="left", fill="x", expand=True, padx=10, pady=10)
            menu = ctk.CTkOptionMenu(
                row, values=["Select grade", "DROP"] + list(APPROVED_PREVIOUS_GRADES),
                width=118, height=36, fg_color=PURPLE,
                button_color=PURPLE,
                command=lambda value, sid=subject_id: grade_values.__setitem__(
                    sid, "" if value == "Select grade" else value
                )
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
        supplied_count = sum(
            1 for item in subjects
            if grade_values.get(item[0]) in APPROVED_PREVIOUS_GRADES
        )
        if subjects and not supplied_count:
            messagebox.showwarning(
                "No Grades Entered",
                "Select at least one available grade. Leave grades that are still to follow blank.",
                parent=page
            )
            return
        if not messagebox.askyesno(
            "Confirm Previous Grades",
            f"Student: {request[3]} ({request[2]})\nPrevious subjects: {len(subjects)}\nGrades entered now: {supplied_count}\nStill to follow: {len(subjects) - supplied_count}\n\nSave the available grades as UNRELEASED? Missing grades will remain in Pending Grades.",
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
        if "remain in Pending Grades" not in str(message):
            save_button.configure(state="disabled")

    save_button.configure(command=save_grades)

    def refresh_queue():
        for widget in queue_list.winfo_children():
            widget.destroy()
        ok, requests = get_registrar_previous_grade_queue(registrar_user_id)
        if not ok:
            ctk.CTkLabel(queue_list, text=str(requests), text_color="#B00020").pack(padx=10, pady=10)
            return
        selected_status = queue_filter.get()
        visible_requests = [
            request for request in requests
            if selected_status == "All" or request[9] == selected_status
        ]
        if not visible_requests:
            ctk.CTkLabel(
                queue_list, text=f"No requests found for {selected_status}.",
                font=("Segoe UI", 13), text_color=MUTED, wraplength=300
            ).pack(padx=12, pady=18)
            return
        for request in visible_requests:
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
    """Launch the shared management dashboard for the authenticated Registrar/Admin session."""
    import FE_admin_dashboard  # The shared dashboard reads the existing user_id argument.



if __name__ == "__main__":
    main()


def build_subject_status_page(parent, registrar_user_id):
    """Registrar-only subject DROP workflow, opened from Previous Grades Queue."""
    for child in parent.winfo_children():
        child.destroy()

    page = ctk.CTkFrame(parent, fg_color=COLORS["background"], corner_radius=0)
    page.pack(fill="both", expand=True)
    create_styled_button(
        page, text="← BACK TO PREVIOUS GRADES QUEUE", width=250, height=36,
        fg_color=PURPLE, hover_color="#59436F", text_color=WHITE,
        command=lambda: build_previous_grade_queue_page(parent, registrar_user_id)
    ).pack(anchor="w", padx=24, pady=(16, 0))
    ctk.CTkLabel(
        page, text="SUBJECT DROP MANAGEMENT",
        font=("Segoe UI", 25, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=24, pady=(22, 4))
    ctk.CTkLabel(
        page,
        text="Mark a subject as DROP when officially confirmed by the Registrar. Dropped subjects appear with an empty grade and do not satisfy prerequisites. Released grades cannot be dropped.",
        font=("Segoe UI", 13), text_color=MUTED, wraplength=1100, justify="left"
    ).pack(anchor="w", padx=24, pady=(0, 16))

    panel = ctk.CTkFrame(page, fg_color=WHITE, corner_radius=12)
    panel.pack(fill="both", expand=True, padx=24, pady=(0, 20))
    period_rows = get_registrar_academic_periods()
    period_labels = {
        f"{school_year} | {semester}": period_id
        for period_id, school_year, semester in period_rows
    }
    period_menu = ctk.CTkOptionMenu(
        panel, values=list(period_labels) or ["No academic periods"],
        width=280, height=36
    )
    period_menu.pack(anchor="w", padx=22, pady=(22, 10))

    search_row = ctk.CTkFrame(panel, fg_color="transparent")
    search_row.pack(fill="x", padx=22, pady=8)
    search_entry = ctk.CTkEntry(
        search_row, placeholder_text="Search student ID, name, or program",
        width=360, height=36
    )
    search_entry.pack(side="left", padx=(0, 10))
    student_menu = ctk.CTkOptionMenu(
        panel, values=["Select an academic period first"],
        width=520, height=36
    )
    student_menu.pack(anchor="w", padx=22, pady=8)
    subject_menu = ctk.CTkOptionMenu(
        panel, values=["Select a student first"],
        width=650, height=36
    )
    subject_menu.pack(anchor="w", padx=22, pady=8)
    status_label = ctk.CTkLabel(
        panel, text="Choose an academic period and student.",
        font=("Segoe UI", 13), text_color=MUTED,
        wraplength=900, justify="left"
    )
    status_label.pack(anchor="w", padx=22, pady=(8, 16))
    action_row = ctk.CTkFrame(panel, fg_color="transparent")
    action_row.pack(anchor="w", padx=22, pady=(0, 22))
    refresh_button = create_styled_button(
        action_row, text="LOAD STUDENTS", width=150, height=38,
        fg_color=PURPLE, hover_color="#59436F", text_color=WHITE
    )
    refresh_button.pack(side="left", padx=(0, 10))
    drop_button = create_styled_button(
        action_row, text="MARK SUBJECT AS DROP", width=210, height=38,
        fg_color="#A33A3A", hover_color="#812D2D", text_color=WHITE,
        state="disabled"
    )
    drop_button.pack(side="left")

    state = {"students": {}, "subjects": {}, "selected_subject_id": None}

    def load_subjects(*_args):
        student_record_id = state["students"].get(student_menu.get())
        state["subjects"].clear()
        state["selected_subject_id"] = None
        if not student_record_id:
            subject_menu.configure(values=["Select a student first"])
            subject_menu.set("Select a student first")
            status_label.configure(text="Select a student to view assigned subjects.")
            drop_button.configure(state="disabled")
            return
        rows = get_student_subjects(student_record_id, period_labels.get(period_menu.get()), registrar_user_id)
        labels = []
        row_by_label = {}
        for row in rows:
            label = f"{row[2]} - {row[3]} | Status: {row[8] or 'Unspecified'} | Grade: {row[9] if row[10] else '—'}"
            state["subjects"][label] = row[0]
            row_by_label[label] = row
            labels.append(label)
        subject_menu.configure(values=labels or ["No assigned subjects"])
        subject_menu.set(labels[0] if labels else "No assigned subjects")
        if labels:
            selected = row_by_label[labels[0]]
            state["selected_subject_id"] = selected[0]
            status_label.configure(
                text=f"Current status: {selected[8] or 'Unspecified'}. "
                     f"Released grade: {selected[9] if selected[10] else 'None'}."
            )
            drop_button.configure(
                state="disabled" if str(selected[8] or "").strip().upper() == "DROP"
                or bool(selected[10]) else "normal"
            )
        else:
            status_label.configure(text="No assigned subjects found for this student and period.")
            drop_button.configure(state="disabled")

    def on_subject_change(value):
        subject_id = state["subjects"].get(value)
        state["selected_subject_id"] = subject_id
        if not subject_id:
            drop_button.configure(state="disabled")
            return
        student_record_id = state["students"].get(student_menu.get())
        rows = get_student_subjects(student_record_id, period_labels.get(period_menu.get()), registrar_user_id)
        selected = next((row for row in rows if row[0] == subject_id), None)
        if not selected:
            drop_button.configure(state="disabled")
            return
        status_label.configure(
            text=f"Current status: {selected[8] or 'Unspecified'}. "
                 f"Released grade: {selected[9] if selected[10] else 'None'}."
        )
        drop_button.configure(
            state="disabled" if str(selected[8] or "").strip().upper() == "DROP"
            or bool(selected[10]) else "normal"
        )

    def load_students():
        period_id = period_labels.get(period_menu.get())
        if not period_id:
            status_label.configure(text="No valid academic period is selected.")
            return
        rows = get_registrar_students(
            search_entry.get().strip(), period_id, registrar_user_id
        )
        state["students"].clear()
        for row in rows:
            label = f"{row[1]} - {row[2]} ({row[3]}, {row[4]})"
            state["students"][label] = row[0]
        labels = list(state["students"])
        student_menu.configure(values=labels or ["No authorized students found"])
        student_menu.set(labels[0] if labels else "No authorized students found")
        load_subjects()

    def mark_drop():
        subject_id = state.get("selected_subject_id")
        if not subject_id:
            return
        if not messagebox.askyesno(
            "Confirm DROP",
            "Mark this subject as DROP? It will be treated as an empty subject "
            "for the Curriculum Checklist and prerequisite checking.",
            parent=page
        ):
            return
        ok, result = set_student_subject_drop(subject_id, registrar_user_id)
        if not ok:
            messagebox.showerror("Unable to Mark DROP", str(result), parent=page)
            load_subjects()
            return
        messagebox.showinfo("Subject Updated", str(result), parent=page)
        load_subjects()

    student_menu.configure(command=lambda _value: load_subjects())
    subject_menu.configure(command=on_subject_change)
    refresh_button.configure(command=load_students)
    drop_button.configure(command=mark_drop)
    if period_labels:
        period_menu.set(next(iter(period_labels)))
        load_students()


def build_eaf_processing_page(parent, registrar_user_id):
    """Render manual EAF assessment and controlled release for Registrar/Admin."""
    for child in parent.winfo_children():
        child.destroy()

    page = ctk.CTkFrame(parent, fg_color=COLORS["background"], corner_radius=0)
    page.pack(fill="both", expand=True)
    ctk.CTkLabel(
        page, text="EAF / REGISTRATION FORM PROCESSING",
        font=("Segoe UI", 25, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=24, pady=(22, 4))
    ctk.CTkLabel(
        page,
        text="Review assigned subjects, enter the school's fees manually, save the assessment, then release the EAF to confirm enrollment.",
        font=("Segoe UI", 13), text_color=MUTED, wraplength=1100, justify="left"
    ).pack(anchor="w", padx=24, pady=(0, 14))

    body = ctk.CTkFrame(page, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=18, pady=(0, 18))
    body.grid_columnconfigure(0, weight=2, uniform="eaf")
    body.grid_columnconfigure(1, weight=5, uniform="eaf")
    body.grid_rowconfigure(0, weight=1)

    queue_panel = ctk.CTkFrame(body, fg_color=WHITE, corner_radius=12)
    queue_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    detail_panel = ctk.CTkFrame(body, fg_color=WHITE, corner_radius=12)
    detail_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    ctk.CTkLabel(
        queue_panel, text="CURRENT",
        font=("Segoe UI", 17, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=14, pady=(16, 6))
    queue_list = ctk.CTkScrollableFrame(
        queue_panel, fg_color=COLORS["surface_alt"], height=330
    )
    queue_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    ctk.CTkLabel(
        queue_panel, text="RECENT — LAST 10 RELEASED",
        font=("Segoe UI", 15, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=14, pady=(4, 6))
    recent_list = ctk.CTkScrollableFrame(
        queue_panel, fg_color=COLORS["surface_alt"], height=220
    )
    recent_list.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    detail_scroll = ctk.CTkScrollableFrame(detail_panel, fg_color="transparent")
    detail_scroll.pack(fill="both", expand=True, padx=12, pady=10)
    selected = {"enrollment_id": None, "released": False}
    fee_entries = {}
    upon_entry = None
    total_label = None
    balance_label = None
    save_button = None
    release_button = None

    def update_totals(*_):
        total = 0.0
        for fields in fee_entries.values():
            try:
                total += float(fields["amount"].get().strip() or "0")
            except ValueError:
                pass
        try:
            upon = float(upon_entry.get().strip() or "0") if upon_entry else 0.0
        except ValueError:
            upon = 0.0
        balance = max(0.0, total - upon)
        if total_label:
            total_label.configure(text=f"Total Assessment: ₱{total:,.2f}")
        if balance_label:
            balance_label.configure(text=f"Balance Payable: ₱{balance:,.2f}")

    def load_eaf(enrollment_id):
        nonlocal upon_entry, total_label, balance_label, save_button, release_button
        selected["enrollment_id"] = enrollment_id
        selected["released"] = False
        ok, data = get_eaf_details(registrar_user_id, enrollment_id)
        if not ok:
            messagebox.showerror("Unable to Load EAF", str(data))
            return

        for child in detail_scroll.winfo_children():
            child.destroy()
        fee_entries.clear()
        enrollment = data["enrollment"]
        eaf_status = enrollment[11] or "Not Started"
        selected["released"] = eaf_status == "Released"

        ctk.CTkLabel(
            detail_scroll,
            text=f"{enrollment[3]}  |  Student ID: {enrollment[2]}",
            font=("Segoe UI", 19, "bold"), text_color=PURPLE
        ).pack(anchor="w", pady=(4, 2))
        ctk.CTkLabel(
            detail_scroll,
            text=f"{enrollment[4]} | Year {enrollment[5]} | {enrollment[6]} - {enrollment[7]}",
            font=("Segoe UI", 13), text_color=MUTED
        ).pack(anchor="w", pady=(0, 3))
        ctk.CTkLabel(
            detail_scroll,
            text=f"Enrollment #{enrollment_id}  |  EAF: {data['eaf_number']}  |  Status: {eaf_status}",
            font=("Segoe UI", 12, "bold"), text_color=PURPLE
        ).pack(anchor="w", pady=(0, 12))

        ctk.CTkLabel(
            detail_scroll, text="ASSIGNED SUBJECTS",
            font=("Segoe UI", 15, "bold"), text_color=PURPLE
        ).pack(anchor="w", pady=(0, 6))
        subject_frame = ctk.CTkFrame(detail_scroll, fg_color=COLORS["surface_alt"], corner_radius=8)
        subject_frame.pack(fill="x", pady=(0, 14))
        if data["subjects"]:
            for subject in data["subjects"]:
                ctk.CTkLabel(
                    subject_frame,
                    text=f"{subject[1]}  |  {subject[2]}  |  {subject[3]} unit(s)  |  {subject[4]}",
                    font=("Segoe UI", 12), text_color=DARK, anchor="w",
                    wraplength=720, justify="left"
                ).pack(fill="x", padx=10, pady=5)
        else:
            ctk.CTkLabel(
                subject_frame, text="No assigned subjects found.",
                text_color="#A33A3A"
            ).pack(anchor="w", padx=10, pady=8)

        ctk.CTkLabel(
            detail_scroll, text="ASSESSMENT OF FEES",
            font=("Segoe UI", 15, "bold"), text_color=PURPLE
        ).pack(anchor="w", pady=(0, 6))
        fee_frame = ctk.CTkFrame(detail_scroll, fg_color=COLORS["surface_alt"], corner_radius=8)
        fee_frame.pack(fill="x", pady=(0, 12))
        for category in FEE_CATEGORIES:
            row = ctk.CTkFrame(fee_frame, fg_color="transparent")
            row.pack(fill="x", padx=8, pady=5)
            ctk.CTkLabel(
                row, text=category, width=155, anchor="w",
                font=("Segoe UI", 12, "bold"), text_color=DARK
            ).pack(side="left", padx=(4, 8))
            description = ctk.CTkEntry(
                row, placeholder_text="Description", width=210, height=34
            )
            description.pack(side="left", padx=4, fill="x", expand=True)
            amount = ctk.CTkEntry(
                row, placeholder_text="Amount", width=125, height=34
            )
            amount.pack(side="left", padx=4)
            amount.bind("<KeyRelease>", update_totals)
            fee_entries[category] = {
                "description": description,
                "amount": amount,
            }

        for item in data["fee_items"]:
            fields = fee_entries.get(item[1])
            if fields:
                fields["description"].insert(0, item[2])
                fields["amount"].insert(0, f"{float(item[3]):.2f}")

        upon_frame = ctk.CTkFrame(detail_scroll, fg_color="transparent")
        upon_frame.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            upon_frame, text="Upon Enrollment (₱)",
            font=("Segoe UI", 12, "bold"), text_color=DARK
        ).pack(side="left", padx=(4, 8))
        upon_entry = ctk.CTkEntry(upon_frame, width=150, height=34)
        upon_entry.pack(side="left")
        upon_entry.insert(0, f"{float(enrollment[12] or 0):.2f}")
        upon_entry.bind("<KeyRelease>", update_totals)

        total_label = ctk.CTkLabel(
            detail_scroll, text="Total Assessment: ₱0.00",
            font=("Segoe UI", 16, "bold"), text_color=PURPLE
        )
        total_label.pack(anchor="e", pady=(2, 3))
        balance_label = ctk.CTkLabel(
            detail_scroll, text="Balance Payable: ₱0.00",
            font=("Segoe UI", 14, "bold"), text_color=DARK
        )
        balance_label.pack(anchor="e", pady=(0, 12))
        update_totals()

        actions = ctk.CTkFrame(detail_scroll, fg_color="transparent")
        actions.pack(fill="x", pady=(4, 14))
        save_button = create_styled_button(
            actions, text="SAVE AS DRAFT", width=170, height=40,
            fg_color=GOLD, hover_color=COLORS["gold_hover"], text_color=DARK,
            state="disabled" if selected["released"] else "normal"
        )
        save_button.pack(side="left", padx=(0, 8))
        preview_button = create_styled_button(
            actions, text="PREVIEW / PRINT EAF", width=190, height=40,
            fg_color=PURPLE, hover_color="#59436F", text_color=WHITE
        )
        preview_button.pack(side="left", padx=(0, 8))
        preview_button.configure(
            command=lambda preview_data=data: open_eaf_print_preview(preview_data)
        )
        release_button = create_styled_button(
            actions, text="RELEASE EAF / CONFIRM ENROLLMENT",
            width=280, height=40, fg_color=PURPLE,
            hover_color="#59436F", text_color=WHITE,
            state="disabled" if selected["released"] else "normal"
        )
        release_button.pack(side="left")

        def save_draft():
            items = []
            for category, fields in fee_entries.items():
                amount_text = fields["amount"].get().strip()
                description_text = fields["description"].get().strip()
                if amount_text or description_text:
                    items.append({
                        "category": category,
                        "description": description_text or category,
                        "amount": amount_text or "0",
                    })
            ok, result = save_eaf_draft(
                registrar_user_id, enrollment_id, items,
                upon_entry.get().strip() or "0"
            )
            if not ok:
                messagebox.showerror("Unable to Save EAF", str(result))
                return
            messagebox.showinfo(
                "EAF Draft Saved",
                f"{result['eaf_number']} saved as Draft.\n"
                f"Total Assessment: ₱{result['total_assessment']:,.2f}\n"
                f"Balance Payable: ₱{result['balance_payable']:,.2f}"
            )
            refresh_queue()
            load_eaf(enrollment_id)

        def release_assessment():
            if not messagebox.askyesno(
                "Release EAF",
                "Release this EAF to the student?\n\n"
                "This will officially mark the student ENROLLED and release "
                "their verified previous grades. This action cannot be undone "
                "from this screen."
            ):
                return
            ok, result = release_eaf(registrar_user_id, enrollment_id)
            if not ok:
                messagebox.showerror("Unable to Release EAF", str(result))
                return
            messagebox.showinfo(
                "EAF Released",
                f"{result['eaf_number']} released successfully.\n"
                "Enrollment status is now ENROLLED."
            )
            refresh_queue()
            load_eaf(enrollment_id)

        save_button.configure(command=save_draft)
        release_button.configure(command=release_assessment)

    def refresh_queue():
        for child in queue_list.winfo_children():
            child.destroy()
        for child in recent_list.winfo_children():
            child.destroy()
        ok, rows = get_registrar_eaf_queue(registrar_user_id)
        if not ok:
            ctk.CTkLabel(
                queue_list, text=str(rows), text_color="#A33A3A",
                wraplength=260
            ).pack(padx=10, pady=10)
            return
        if not rows:
            ctk.CTkLabel(
                queue_list, text="No enrollments are waiting for EAF assessment.",
                text_color=MUTED, wraplength=250, justify="left"
            ).pack(padx=10, pady=14)
            return
        for row in rows:
            ctk.CTkButton(
                queue_list,
                text=(
                    f"{row[2]}  |  {row[1]}\n"
                    f"{row[3]} | Year {row[4]} | {row[5]} - {row[6]}\n"
                    f"{row[7]} / EAF: {row[8]}\n"
                    "OPEN EAF  →"
                ),
                font=("Segoe UI", 12, "bold"),
                text_color=WHITE,
                fg_color=PURPLE,
                hover_color="#59436F",
                anchor="w",
                height=88,
                corner_radius=8,
                command=lambda eid=row[0]: load_eaf(eid)
            ).pack(fill="x", padx=5, pady=5)

    refresh_queue()

def build_enrollment_control_page(parent, admin_user_id):
    """Render Admin controls for a selected academic enrollment period."""
    for child in parent.winfo_children():
        child.destroy()
    page = ctk.CTkFrame(parent, fg_color=COLORS["background"], corner_radius=0)
    page.pack(fill="both", expand=True)
    ctk.CTkLabel(
        page, text="ENROLLMENT PERIOD CONTROL",
        font=("Segoe UI", 25, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=24, pady=(22, 6))
    ctk.CTkLabel(
        page,
        text="Choose the school year and semester before opening student enrollment.",
        font=("Segoe UI", 14), text_color=MUTED
    ).pack(anchor="w", padx=24, pady=(0, 22))

    panel = ctk.CTkFrame(page, fg_color=WHITE, corner_radius=12)
    panel.pack(fill="x", padx=24, pady=8)
    period_options = {}

    add_period_frame = ctk.CTkFrame(panel, fg_color="transparent")
    add_period_frame.pack(fill="x", padx=22, pady=(20, 16))
    start_year_entry = ctk.CTkEntry(
        add_period_frame, placeholder_text="Start Year (e.g. 2026)",
        width=125, height=36
    )
    start_year_entry.pack(side="left", padx=(0, 8))
    ctk.CTkLabel(
        add_period_frame, text="-",
        font=("Segoe UI", 18, "bold"), text_color=DARK
    ).pack(side="left", padx=(0, 8))
    end_year_entry = ctk.CTkEntry(
        add_period_frame, placeholder_text="End Year (e.g. 2027)",
        width=125, height=36
    )
    end_year_entry.pack(side="left", padx=(0, 8))
    semester_menu = ctk.CTkOptionMenu(
        add_period_frame,
        values=["First Semester", "Second Semester", "Summer"],
        width=170, height=36
    )
    semester_menu.pack(side="left", padx=(0, 8))
    add_period_button = create_styled_button(
        add_period_frame, text="ADD PERIOD", width=130, height=36,
        fg_color=GOLD, hover_color=COLORS["gold_hover"], text_color=DARK
    )
    add_period_button.pack(side="left")

    period_selection = {}
    period_menu = ctk.CTkOptionMenu(
        panel, values=["No academic periods"], width=300, height=36,
        command=lambda value: select_academic_period(value)
    )
    period_menu.pack(anchor="w", padx=22, pady=(0, 12))

    year_level_frame = ctk.CTkFrame(panel, fg_color="transparent")
    year_level_frame.pack(fill="x", padx=22, pady=(0, 12))
    ctk.CTkLabel(
        year_level_frame, text="YEAR LEVELS ALLOWED TO ENROLL:",
        font=("Segoe UI", 12, "bold"), text_color=DARK
    ).pack(anchor="w", pady=(0, 6))
    year_level_vars = {}
    for year_level in ("1st Year", "2nd Year", "3rd Year", "4th Year"):
        variable = ctk.BooleanVar(value=False)
        year_level_vars[year_level] = variable
        ctk.CTkCheckBox(
            year_level_frame, text=year_level, variable=variable,
            font=("Segoe UI", 12), text_color=DARK,
            command=lambda: open_button.configure(
                state="normal" if period_options.get("selected") and any(v.get() for v in year_level_vars.values()) else "disabled"
            )
        ).pack(side="left", padx=(0, 18))

    status_label = ctk.CTkLabel(
        panel, text="Checking enrollment status...",
        font=("Segoe UI", 22, "bold"), text_color=PURPLE
    )
    status_label.pack(anchor="w", padx=22, pady=(4, 8))
    period_label = ctk.CTkLabel(
        panel, text="", font=("Segoe UI", 14, "bold"), text_color=DARK
    )
    period_label.pack(anchor="w", padx=22, pady=(0, 4))
    updated_label = ctk.CTkLabel(
        panel, text="", font=("Segoe UI", 12), text_color=MUTED
    )
    updated_label.pack(anchor="w", padx=22, pady=(0, 16))
    actions = ctk.CTkFrame(panel, fg_color="transparent")
    actions.pack(anchor="w", padx=18, pady=(0, 22))

    open_button = create_styled_button(
        actions, text="OPEN ENROLLMENT", width=190, height=44,
        fg_color="#287A45", hover_color="#1F6237", text_color=WHITE
    )
    open_button.pack(side="left", padx=6)
    close_button = create_styled_button(
        actions, text="CLOSE ENROLLMENT", width=190, height=44,
        fg_color="#A33A3A", hover_color="#812D2D", text_color=WHITE
    )
    close_button.pack(side="left", padx=6)

    def select_academic_period(label):
        selected_period_id = period_selection.get(label)
        if not selected_period_id:
            return
        ok, result = set_enrollment_control(admin_user_id, False, selected_period_id)
        if not ok:
            messagebox.showerror("Unable to Select Period", str(result), parent=page)
            refresh_status()
            return
        refresh_status()

    def refresh_status():
        details = get_enrollment_control_details()
        is_open = details["is_open"]
        selected_id = details["academic_period_id"]
        periods = details["periods"]
        period_selection.clear()
        for period_id, school_year, semester in periods:
            period_selection[f"{school_year} | {semester}"] = period_id
        period_menu.configure(values=list(period_selection) or ["No academic periods"])
        for year_level, variable in year_level_vars.items():
            variable.set(year_level in details.get("year_levels", ()))
        period_options.clear()
        selected_period = next(
            (
                (period_id, school_year, semester)
                for period_id, school_year, semester in periods
                if period_id == selected_id
            ),
            periods[0] if periods else None
        )

        if selected_period:
            selected_id, school_year, semester = selected_period
            period_options["selected"] = selected_id
            selected_label = f"{school_year} | {semester}"
            period_label.configure(text=f"Selected period: {selected_label}")
            period_menu.set(selected_label)
        else:
            period_label.configure(text="Add an academic period before opening enrollment.")
            period_menu.set("No academic periods")

        status_label.configure(
            text=("ENROLLMENT IS OPEN" if is_open else "ENROLLMENT IS CLOSED"),
            text_color=("#287A45" if is_open else "#B00020")
        )
        updated_label.configure(
            text=f"Last updated: {details['updated_at'] or 'Not recorded'}"
        )
        has_period = selected_period is not None
        selected_year_levels = [
            year for year, variable in year_level_vars.items() if variable.get()
        ]
        open_button.configure(
            state=("disabled" if is_open or not has_period or not selected_year_levels else "normal")
        )
        close_button.configure(state=("normal" if is_open else "disabled"))
        start_year_entry.configure(state=("disabled" if is_open else "normal"))
        end_year_entry.configure(state=("disabled" if is_open else "normal"))
        semester_menu.configure(state=("disabled" if is_open else "normal"))
        add_period_button.configure(state=("disabled" if is_open else "normal"))
        period_menu.configure(state=("disabled" if is_open else "normal"))
        for checkbox in year_level_frame.winfo_children():
            if isinstance(checkbox, ctk.CTkCheckBox):
                checkbox.configure(state=("disabled" if is_open else "normal"))

    def add_period():
        start_year = start_year_entry.get().strip()
        end_year = end_year_entry.get().strip()
        if (
            len(start_year) != 4 or not start_year.isdigit()
            or len(end_year) != 4 or not end_year.isdigit()
            or int(end_year) != int(start_year) + 1
        ):
            messagebox.showwarning(
                "Invalid School Year",
                "Enter consecutive four-digit years, for example 2026 - 2027.",
                parent=page
            )
            return
        school_year = f"{start_year}-{end_year}"
        semester = semester_menu.get()
        ok, result = create_academic_period(
            admin_user_id, school_year, semester
        )
        if not ok:
            messagebox.showerror("Unable to Add Period", str(result), parent=page)
            return
        ok, select_result = set_enrollment_control(
            admin_user_id, False, result["academic_period_id"]
        )
        if not ok:
            messagebox.showerror(
                "Period Added, Selection Failed", str(select_result), parent=page
            )
            return
        start_year_entry.delete(0, "end")
        end_year_entry.delete(0, "end")
        messagebox.showinfo(
            "Academic Period Ready",
            f"{result['school_year']} - {result['semester']} is ready for enrollment.",
            parent=page
        )
        refresh_status()

    def change_status(is_open):
        action = "OPEN" if is_open else "CLOSE"
        selected_period_id = period_options.get("selected")
        if is_open and not selected_period_id:
            messagebox.showwarning(
                "Select Academic Period",
                "Please select a school year and semester first.",
                parent=page
            )
            return
        period_text = period_label.cget("text").replace("Selected period: ", "", 1)
        if not messagebox.askyesno(
            f"{action} ENROLLMENT",
            f"Are you sure you want to {action.lower()} student enrollment "
            f"for {period_text}?",
            parent=page
        ):
            return
        ok, result = set_enrollment_control(
            admin_user_id, is_open,
            selected_period_id if is_open else None,
            [year for year, variable in year_level_vars.items() if variable.get()] if is_open else None
        )
        if not ok:
            messagebox.showerror("Unable to Update", str(result), parent=page)
            return
        messagebox.showinfo("Enrollment Control", str(result), parent=page)
        refresh_status()

    add_period_button.configure(command=add_period)
    open_button.configure(command=lambda: change_status(True))
    close_button.configure(command=lambda: change_status(False))
    refresh_status()



def build_document_review_page(parent, registrar_user_id):
    """Registrar queue for viewing and verifying submitted student documents."""
    for child in parent.winfo_children():
        child.destroy()

    page = ctk.CTkFrame(parent, fg_color=COLORS["background"], corner_radius=0)
    page.pack(fill="both", expand=True)
    ctk.CTkLabel(
        page, text="STUDENT DOCUMENT VERIFICATION",
        font=("Segoe UI", 25, "bold"), text_color=PURPLE
    ).pack(anchor="w", padx=24, pady=(22, 4))
    ctk.CTkLabel(
        page,
        text="Review documents submitted by students within your assigned program and year-level slot. Add remarks when requesting correction or rejecting a submission.",
        font=("Segoe UI", 13), text_color=MUTED, wraplength=1100, justify="left"
    ).pack(anchor="w", padx=24, pady=(0, 14))

    queue = ctk.CTkScrollableFrame(page, fg_color=WHITE)
    queue.pack(fill="both", expand=True, padx=22, pady=(0, 20))

    def refresh():
        for child in queue.winfo_children():
            child.destroy()
        ok, rows = get_documents_for_registrar(registrar_user_id)
        if not ok:
            ctk.CTkLabel(queue, text=str(rows), text_color="#B00020").pack(
                anchor="w", padx=14, pady=14
            )
            return
        if not rows:
            ctk.CTkLabel(
                queue, text="No submitted documents are currently available in your assigned scope.",
                font=("Segoe UI", 13), text_color=MUTED
            ).pack(anchor="w", padx=14, pady=18)
            return

        for row in rows:
            (document_id, student_record_id, full_name, student_number,
             program_code, year_level, document_name, filename, version,
             status, uploaded_at, period_id) = row
            card = ctk.CTkFrame(queue, fg_color=COLORS["surface_alt"], corner_radius=10)
            card.pack(fill="x", padx=8, pady=7)
            ctk.CTkLabel(
                card,
                text=f"{document_name} — {full_name} ({student_number})",
                font=("Segoe UI", 15, "bold"), text_color=PURPLE
            ).pack(anchor="w", padx=14, pady=(12, 3))
            ctk.CTkLabel(
                card,
                text=f"{program_code} • {year_level} • {filename} • Version {version}\nStatus: {status} • Uploaded: {uploaded_at}",
                font=("Segoe UI", 12), text_color=DARK, justify="left"
            ).pack(anchor="w", padx=14, pady=(0, 8))

            actions = ctk.CTkFrame(card, fg_color="transparent")
            actions.pack(fill="x", padx=10, pady=(0, 10))

            def open_document(doc_id=document_id):
                allowed, path = get_document_storage_path(registrar_user_id, doc_id)
                if not allowed:
                    messagebox.showerror("Unable to Open Document", str(path), parent=page)
                    return
                try:
                    os.startfile(path)
                except Exception as error:
                    messagebox.showerror("Unable to Open Document", str(error), parent=page)

            create_styled_button(
                actions, text="OPEN DOCUMENT", width=140, height=34,
                fg_color=PURPLE, hover_color="#59436F",
                command=open_document
            ).pack(side="left", padx=4)

            if status not in ("Pending", "For Correction"):
                continue

            decision = ctk.CTkOptionMenu(
                actions, values=["Verified", "For Correction", "Rejected"],
                width=150, height=34, fg_color=PURPLE, button_color=PURPLE
            )
            decision.set("Verified")
            decision.pack(side="left", padx=4)
            remarks = ctk.CTkEntry(
                actions, width=330, height=34,
                placeholder_text="Remarks (required for correction/rejection)"
            )
            remarks.pack(side="left", padx=4)

            def save_review(doc_id=document_id, choice=decision, note=remarks):
                saved, result = review_student_document(
                    registrar_user_id, doc_id, choice.get(), note.get()
                )
                if not saved:
                    messagebox.showerror("Review Not Saved", str(result), parent=page)
                    return
                messagebox.showinfo("Review Saved", str(result), parent=page)
                refresh()

            create_styled_button(
                actions, text="SAVE DECISION", width=130, height=34,
                fg_color=GOLD, hover_color=COLORS["gold_hover"], text_color=DARK,
                command=save_review
            ).pack(side="left", padx=4)

    create_styled_button(
        page, text="REFRESH QUEUE", width=150, height=36,
        fg_color=PURPLE, hover_color="#59436F",
        command=refresh
    ).pack(anchor="e", padx=24, pady=(0, 10))
    refresh()
