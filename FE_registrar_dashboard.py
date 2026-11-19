"""Registrar dashboard pages for enrollment verification and previous-grade encoding."""

import customtkinter as ctk
from tkinter import messagebox

from UI_Styles import create_styled_button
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
    """Launch the shared management dashboard for the authenticated Registrar/Admin session."""
    import FE_admin_dashboard  # The shared dashboard reads the existing user_id argument.



if __name__ == "__main__":
    main()
