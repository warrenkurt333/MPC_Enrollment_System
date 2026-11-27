import csv
from tkinter import filedialog, messagebox

import customtkinter

from UI_Styles import create_styled_button
from BE_AdminReports import (
    get_admin_enrollment_export_rows,
    get_admin_report_data,
    get_admin_student_export_rows,
)


def build_admin_reports_page(parent, admin_user_id):
    """Render Admin-only enrollment summaries and CSV exports."""
    for widget in parent.winfo_children():
        widget.destroy()

    customtkinter.CTkLabel(
        parent,
        text="Reports",
        font=("Arial", 27, "bold"),
        text_color="#402D5A"
    ).pack(anchor="w", padx=30, pady=(26, 6))

    customtkinter.CTkLabel(
        parent,
        text="View enrollment summaries and export student or enrollment records.",
        font=("Arial", 13),
        text_color="gray"
    ).pack(anchor="w", padx=30, pady=(0, 18))

    success, data = get_admin_report_data(admin_user_id)
    if not success:
        messagebox.showerror("Unable to Load Reports", str(data))
        return

    cards = customtkinter.CTkFrame(parent, fg_color="transparent")
    cards.pack(anchor="w", padx=30, pady=(0, 18))

    for label, value, color in (
        ("TOTAL STUDENTS", data["total_students"], "#EAE3F2"),
        ("ACTIVE PROGRAMS", data["total_programs"], "#F7EDC8"),
    ):
        card = customtkinter.CTkFrame(
            cards,
            fg_color=color,
            corner_radius=12,
            width=230,
            height=105
        )
        card.pack(side="left", padx=(0, 14))
        card.pack_propagate(False)
        customtkinter.CTkLabel(
            card,
            text=label,
            font=("Arial", 12, "bold"),
            text_color="#402D5A"
        ).pack(anchor="w", padx=16, pady=(15, 3))
        customtkinter.CTkLabel(
            card,
            text=str(value),
            font=("Arial", 27, "bold"),
            text_color="#402D5A"
        ).pack(anchor="w", padx=16)

    def add_report_section(title, rows):
        frame = customtkinter.CTkFrame(
            parent,
            fg_color="white",
            corner_radius=12
        )
        frame.pack(fill="x", padx=30, pady=8)
        customtkinter.CTkLabel(
            frame,
            text=title,
            font=("Arial", 16, "bold"),
            text_color="#402D5A"
        ).pack(anchor="w", padx=18, pady=(14, 8))
        if not rows:
            customtkinter.CTkLabel(
                frame,
                text="No records available.",
                font=("Arial", 12),
                text_color="gray"
            ).pack(anchor="w", padx=20, pady=(0, 14))
            return
        for label, count in rows:
            line = customtkinter.CTkFrame(frame, fg_color="#F8F6FA")
            line.pack(fill="x", padx=14, pady=3)
            customtkinter.CTkLabel(
                line,
                text=str(label),
                font=("Arial", 12),
                text_color="#352447"
            ).pack(side="left", padx=12, pady=8)
            customtkinter.CTkLabel(
                line,
                text=str(count),
                font=("Arial", 12, "bold"),
                text_color="#402D5A"
            ).pack(side="right", padx=12, pady=8)

    add_report_section("STUDENTS BY PROGRAM", data["by_program"])
    add_report_section("STUDENTS BY YEAR LEVEL / CLASSIFICATION", data["by_year_level"])
    add_report_section("ENROLLMENT REQUESTS BY STATUS", data["request_statuses"])
    add_report_section("ENROLLMENTS BY STATUS", data["enrollment_statuses"])
    add_report_section("EAF ASSESSMENTS BY STATUS", data["eaf_statuses"])

    export_frame = customtkinter.CTkFrame(parent, fg_color="transparent")
    export_frame.pack(fill="x", padx=30, pady=(18, 30))

    def export_csv(title, headers, rows, getter):
        ok, result = getter(admin_user_id)
        if not ok:
            messagebox.showerror("Export Failed", str(result), parent=parent.winfo_toplevel())
            return
        if not result:
            messagebox.showinfo("No Records", "There are no records to export.", parent=parent.winfo_toplevel())
            return
        path = filedialog.asksaveasfilename(
            parent=parent.winfo_toplevel(),
            title=title,
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=title.lower().replace(" ", "_") + ".csv"
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as output:
                writer = csv.writer(output)
                writer.writerow(headers)
                writer.writerows(result)
            messagebox.showinfo(
                "Export Complete",
                f"CSV report saved successfully:\n{path}",
                parent=parent.winfo_toplevel()
            )
        except OSError as error:
            messagebox.showerror(
                "Export Failed",
                f"Unable to save the report: {error}",
                parent=parent.winfo_toplevel()
            )

    create_styled_button(
        export_frame,
        text="Export Student Directory (CSV)",
        width=250,
        height=42,
        fg_color="#402D5A",
        hover_color="#352447",
        text_color="white",
        command=lambda: export_csv(
            "Student Directory",
            ["Student ID", "Full Name", "Email", "Program", "Year Level"],
            None,
            get_admin_student_export_rows
        )
    ).pack(side="left", padx=(0, 12))

    create_styled_button(
        export_frame,
        text="Export Enrollment Requests (CSV)",
        width=280,
        height=42,
        fg_color="#402D5A",
        hover_color="#352447",
        text_color="white",
        command=lambda: export_csv(
            "Enrollment Requests",
            [
                "Student ID", "Full Name", "Program", "Year Level",
                "Student Type", "Status", "School Year", "Semester",
                "Submitted At"
            ],
            None,
            get_admin_enrollment_export_rows
        )
    ).pack(side="left")
