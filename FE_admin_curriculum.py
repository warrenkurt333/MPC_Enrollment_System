import customtkinter
import tkinter
from tkinter import messagebox

from UI_Styles import create_styled_button


def bring_admin_window_to_front(window, parent):
    """Raise Admin curriculum dialogs after Tk maps their windows."""
    window.transient(parent)

    def raise_window():
        try:
            if window.winfo_exists():
                window.lift()
                window.focus_force()
        except tkinter.TclError:
            pass

    window.after(100, raise_window)

from BE_Curriculum import normalize_curriculum_year_level
from BE_AdminCurriculum import (
    YEAR_LEVELS,
    SEMESTERS,
    add_admin_curriculum_subject,
    delete_admin_curriculum_subject,
    get_admin_curriculum_subjects,
    get_admin_programs,
    add_admin_program,
    update_admin_program,
    delete_admin_program,
    update_admin_curriculum_subject,
)


def build_admin_curriculum_page(parent, admin_user_id):
    """Render the Admin-only curriculum editor inside the dashboard content area."""
    for widget in parent.winfo_children():
        widget.destroy()

    customtkinter.CTkLabel(
        parent,
        text="Curriculum Management",
        font=("Arial", 27, "bold"),
        text_color="#402D5A"
    ).pack(anchor="w", padx=30, pady=(26, 6))

    customtkinter.CTkLabel(
        parent,
        text="Manage curriculum subjects, units, year levels, terms, prerequisites, and ordering.",
        font=("Arial", 13),
        text_color="gray"
    ).pack(anchor="w", padx=30, pady=(0, 16))

    success, programs = get_admin_programs(admin_user_id)
    if not success:
        messagebox.showerror("Access Denied", str(programs))
        return
    program_lookup = {
        f"{row[1]} — {row[2]}": row[1]
        for row in programs
    }

    program_toolbar = customtkinter.CTkFrame(parent, fg_color="transparent")
    program_toolbar.pack(fill="x", padx=30, pady=(0, 8))
    program_menu = customtkinter.CTkOptionMenu(
        program_toolbar,
        values=list(program_lookup) or ["No programs available"],
        width=460,
        height=38
    )
    program_menu.pack(side="left", padx=(0, 10), pady=(0, 4))

    def refresh_program_menu(select_code=None):
        nonlocal programs
        ok, updated_programs = get_admin_programs(admin_user_id)
        if not ok:
            messagebox.showerror("Unable to Load Programs", str(updated_programs), parent=parent.winfo_toplevel())
            return
        programs = updated_programs
        program_lookup.clear()
        program_lookup.update({f"{row[1]} — {row[2]}": row[1] for row in updated_programs})
        labels = list(program_lookup)
        program_menu.configure(values=labels or ["No programs available"])
        if labels:
            chosen = next((label for label, code in program_lookup.items() if code == select_code), labels[0])
            program_menu.set(chosen)
        refresh_subjects()

    def open_program_form(existing=None):
        editing = existing is not None
        window = customtkinter.CTkToplevel(parent)
        bring_admin_window_to_front(window, parent.winfo_toplevel())
        window.title("Edit Program" if editing else "Add Program")
        window.geometry("440x300")
        window.transient(parent.winfo_toplevel())
        window.grab_set()
        form = customtkinter.CTkFrame(window, fg_color="#F6F3F8")
        form.pack(fill="both", expand=True, padx=16, pady=16)
        customtkinter.CTkLabel(form, text="PROGRAM CODE", font=("Arial", 12, "bold"), text_color="#352447").pack(anchor="w", padx=16, pady=(12, 4))
        code_entry = customtkinter.CTkEntry(form, width=360, height=38)
        code_entry.pack(padx=16)
        customtkinter.CTkLabel(form, text="PROGRAM NAME", font=("Arial", 12, "bold"), text_color="#352447").pack(anchor="w", padx=16, pady=(12, 4))
        name_entry = customtkinter.CTkEntry(form, width=360, height=38)
        name_entry.pack(padx=16)
        if editing:
            code_entry.insert(0, existing[1])
            name_entry.insert(0, existing[2])
        error = customtkinter.CTkLabel(form, text="", text_color="#B3261E", wraplength=360)
        error.pack(pady=6)
        def save_program():
            if editing:
                ok, message = update_admin_program(admin_user_id, existing[0], code_entry.get(), name_entry.get())
            else:
                ok, message = add_admin_program(admin_user_id, code_entry.get(), name_entry.get())
            if not ok:
                error.configure(text=str(message))
                return
            window.destroy()
            refresh_program_menu(code_entry.get().strip().upper())
        create_styled_button(form, text="SAVE PROGRAM", width=360, height=40, fg_color="#402D5A", hover_color="#352447", text_color="white", command=save_program).pack(padx=16, pady=12)

    def edit_selected_program():
        code = selected_program_code()
        existing = next((row for row in programs if row[1] == code), None)
        if existing:
            open_program_form(existing)

    def remove_selected_program():
        code = selected_program_code()
        existing = next((row for row in programs if row[1] == code), None)
        if not existing:
            return
        if not messagebox.askyesno("Delete Program", f"Delete {existing[1]} — {existing[2]}? This is allowed only if no records use it.", parent=parent.winfo_toplevel()):
            return
        ok, message = delete_admin_program(admin_user_id, existing[0])
        if not ok:
            messagebox.showerror("Cannot Delete Program", str(message), parent=parent.winfo_toplevel())
            return
        refresh_program_menu()

    create_styled_button(program_toolbar, text="+ Add Program", width=120, height=34, fg_color="#402D5A", hover_color="#352447", text_color="white", command=lambda: open_program_form()).pack(side="left", padx=4)
    create_styled_button(program_toolbar, text="Edit Program", width=120, height=34, fg_color="#5D4772", hover_color="#49375A", text_color="white", command=edit_selected_program).pack(side="left", padx=4)
    create_styled_button(program_toolbar, text="Delete Program", width=125, height=34, fg_color="#A93232", hover_color="#7B2525", text_color="white", command=remove_selected_program).pack(side="left", padx=4)

    toolbar = customtkinter.CTkFrame(parent, fg_color="transparent")
    toolbar.pack(fill="x", padx=30, pady=(0, 12))

    search_entry = customtkinter.CTkEntry(
        toolbar,
        placeholder_text="Search subject code or title",
        width=300,
        height=36
    )
    search_entry.pack(side="left", padx=(0, 10))

    pagination = customtkinter.CTkFrame(parent, fg_color="transparent")
    pagination.pack(fill="x", padx=28, pady=(0, 8))
    page_info = customtkinter.CTkLabel(
        pagination,
        text="Showing 0 subjects",
        font=("Arial", 12),
        text_color="#666666"
    )
    page_info.pack(side="left")

    previous_page_button = create_styled_button(
        pagination,
        text="PREVIOUS",
        width=105,
        height=32,
        fg_color="#59436F",
        hover_color="#402D5A",
        command=lambda: change_subject_page(-1)
    )
    previous_page_button.pack(side="right", padx=(6, 0))

    next_page_button = create_styled_button(
        pagination,
        text="NEXT",
        width=105,
        height=32,
        fg_color="#59436F",
        hover_color="#402D5A",
        command=lambda: change_subject_page(1)
    )
    next_page_button.pack(side="right")

    subject_list = customtkinter.CTkScrollableFrame(
        parent,
        fg_color="white",
        corner_radius=12,
        height=650
    )
    subject_list.pack(fill="both", expand=True, padx=20, pady=(0, 18))

    current_rows = []
    page_state = {"value": 1}
    page_size = 20

    def selected_program_code():
        return program_lookup.get(program_menu.get())

    def change_subject_page(direction):
        page_state["value"] = max(1, page_state["value"] + direction)
        refresh_subjects()

    def refresh_subjects(*_args):
        nonlocal current_rows
        for child in subject_list.winfo_children():
            child.destroy()

        ok, result = get_admin_curriculum_subjects(
            admin_user_id,
            selected_program_code()
        )
        if not ok:
            messagebox.showerror("Unable to Load Curriculum", str(result))
            return

        current_rows = result
        keyword = search_entry.get().strip().casefold()
        visible_rows = [
            row for row in current_rows
            if not keyword
            or keyword in str(row[1]).casefold()
            or keyword in str(row[2]).casefold()
        ]

        total = len(visible_rows)
        total_pages = max(1, (total + page_size - 1) // page_size)
        if page_state["value"] > total_pages:
            page_state["value"] = total_pages
            return refresh_subjects()

        start_index = (page_state["value"] - 1) * page_size
        page_rows = visible_rows[start_index:start_index + page_size]
        if total:
            page_info.configure(
                text=(
                    f"Showing {start_index + 1}-{start_index + len(page_rows)} "
                    f"of {total} subjects | Page {page_state['value']} of {total_pages}"
                )
            )
        else:
            page_info.configure(text="Showing 0 subjects | Page 1 of 1")
        previous_page_button.configure(
            state="normal" if page_state["value"] > 1 else "disabled"
        )
        next_page_button.configure(
            state="normal" if page_state["value"] < total_pages else "disabled"
        )

        header = customtkinter.CTkFrame(
            subject_list,
            fg_color="#EAE3F2",
            corner_radius=8
        )
        header.pack(fill="x", padx=8, pady=(8, 4))
        for label, width in (
            ("Code", 105), ("Subject Title", 230), ("Units", 55),
            ("Year", 90), ("Semester", 125), ("Actions", 150)
        ):
            customtkinter.CTkLabel(
                header,
                text=label,
                width=width,
                font=("Arial", 11, "bold"),
                text_color="#402D5A"
            ).pack(side="left", padx=3, pady=9)

        if not visible_rows:
            customtkinter.CTkLabel(
                subject_list,
                text="No curriculum subjects match this search.",
                text_color="gray",
                font=("Arial", 13)
            ).pack(pady=25)
            return

        for subject in page_rows:
            row_frame = customtkinter.CTkFrame(
                subject_list,
                fg_color="#F8F6FA",
                corner_radius=7
            )
            row_frame.pack(fill="x", padx=8, pady=3)

            values = (
                (subject[1], 105),
                (subject[2], 230),
                (str(subject[3]), 55),
                (subject[4], 90),
                (subject[5], 125),
            )
            for value, width in values:
                customtkinter.CTkLabel(
                    row_frame,
                    text=str(value),
                    width=width,
                    anchor="w",
                    text_color="#352447",
                    font=("Arial", 11)
                ).pack(side="left", padx=3, pady=8)

            actions = customtkinter.CTkFrame(
                row_frame,
                fg_color="transparent",
                width=150
            )
            actions.pack(side="left", padx=3)

            create_styled_button(
                actions,
                text="Edit",
                width=62,
                height=28,
                fg_color="#402D5A",
                hover_color="#352447",
                text_color="white",
                command=lambda item=subject: open_subject_form(item)
            ).pack(side="left", padx=(0, 5))

            create_styled_button(
                actions,
                text="Delete",
                width=68,
                height=28,
                fg_color="#A93232",
                hover_color="#7B2525",
                text_color="white",
                command=lambda item=subject: confirm_delete(item)
            ).pack(side="left")

    def open_subject_form(existing=None):
        editing = existing is not None
        form_window = customtkinter.CTkToplevel(parent)
        bring_admin_window_to_front(form_window, parent.winfo_toplevel())
        form_window.title("Edit Curriculum Subject" if editing else "Add Curriculum Subject")
        form_window.geometry("560x720")
        form_window.minsize(520, 650)
        form_window.configure(fg_color="#F6F3F8")
        form_window.transient(parent.winfo_toplevel())
        form_window.grab_set()

        form = customtkinter.CTkScrollableFrame(
            form_window,
            fg_color="#F6F3F8"
        )
        form.pack(fill="both", expand=True, padx=12, pady=12)

        customtkinter.CTkLabel(
            form,
            text="Edit Curriculum Subject" if editing else "Add Curriculum Subject",
            font=("Arial", 22, "bold"),
            text_color="#402D5A"
        ).pack(pady=(12, 16))
        customtkinter.CTkLabel(
            form,
            text="Note: Subject code, title, and units are shared when the same subject is used in multiple programs.",
            font=("Arial", 11),
            text_color="#755F18",
            wraplength=440
        ).pack(pady=(0, 8))

        def add_label(text):
            customtkinter.CTkLabel(
                form,
                text=text,
                font=("Arial", 12, "bold"),
                text_color="#352447"
            ).pack(anchor="w", padx=38, pady=(7, 3))

        def add_entry(label, value="", placeholder=""):
            add_label(label)
            entry = customtkinter.CTkEntry(
                form,
                width=430,
                height=38,
                placeholder_text=placeholder
            )
            entry.pack(pady=(0, 3))
            if value is not None:
                entry.insert(0, str(value))
            return entry

        code_entry = add_entry("SUBJECT CODE", existing[1] if editing else "", "e.g. CPE101")
        title_entry = add_entry("SUBJECT TITLE", existing[2] if editing else "", "Subject title")
        units_entry = add_entry("UNITS", existing[3] if editing else "3", "Whole number")

        add_label("YEAR LEVEL")
        year_menu = customtkinter.CTkOptionMenu(
            form,
            values=list(YEAR_LEVELS),
            width=430,
            height=38
        )
        year_menu.pack(pady=(0, 3))
        year_value = normalize_curriculum_year_level(existing[4]) if editing else YEAR_LEVELS[0]
        year_menu.set(year_value if year_value in YEAR_LEVELS else YEAR_LEVELS[0])

        add_label("SEMESTER / TERM")
        semester_menu = customtkinter.CTkOptionMenu(
            form,
            values=list(SEMESTERS),
            width=430,
            height=38
        )
        semester_menu.pack(pady=(0, 3))
        semester_menu.set(existing[5] if editing and existing[5] in SEMESTERS else SEMESTERS[0])

        prerequisite_entry = add_entry(
            "PREREQUISITE (OPTIONAL)", existing[6] if editing else ""
        )
        corequisite_entry = add_entry(
            "COREQUISITE (OPTIONAL)", existing[7] if editing else ""
        )
        order_entry = add_entry(
            "DISPLAY ORDER", existing[8] if editing and existing[8] is not None else "1"
        )

        error_label = customtkinter.CTkLabel(
            form,
            text="",
            text_color="#B3261E",
            font=("Arial", 11),
            wraplength=440
        )
        error_label.pack(pady=(8, 0))

        def save_subject():
            try:
                units = int(units_entry.get().strip())
                display_order = int(order_entry.get().strip())
            except ValueError:
                error_label.configure(text="Units and display order must be whole numbers.")
                return

            arguments = (
                admin_user_id,
                existing[0] if editing else selected_program_code(),
                code_entry.get(),
                title_entry.get(),
                units,
                year_menu.get(),
                semester_menu.get(),
                prerequisite_entry.get(),
                corequisite_entry.get(),
                display_order,
            )

            if editing:
                ok, message = update_admin_curriculum_subject(
                    arguments[0], arguments[1], *arguments[2:]
                )
            else:
                ok, message = add_admin_curriculum_subject(*arguments)

            if not ok:
                error_label.configure(text=str(message))
                return

            messagebox.showinfo("Success", str(message), parent=form_window)
            form_window.destroy()
            refresh_subjects()

        create_styled_button(
            form,
            text="SAVE CURRICULUM SUBJECT",
            width=430,
            height=42,
            fg_color="#402D5A",
            hover_color="#352447",
            text_color="white",
            font=("Arial", 13, "bold"),
            command=save_subject
        ).pack(pady=(16, 20))

    def confirm_delete(subject):
        if not messagebox.askyesno(
            "Confirm Removal",
            f"Remove {subject[1]} — {subject[2]} from this curriculum?",
            parent=parent.winfo_toplevel()
        ):
            return
        ok, message = delete_admin_curriculum_subject(
            admin_user_id,
            subject[0]
        )
        if ok:
            messagebox.showinfo("Success", str(message), parent=parent.winfo_toplevel())
            refresh_subjects()
        else:
            messagebox.showerror("Cannot Remove Subject", str(message), parent=parent.winfo_toplevel())

    create_styled_button(
        toolbar,
        text="+ Add Subject",
        width=145,
        height=36,
        fg_color="#402D5A",
        hover_color="#352447",
        text_color="white",
        command=lambda: open_subject_form()
    ).pack(side="right")

    def handle_subject_search(_event=None):
        page_state["value"] = 1
        refresh_subjects()

    def handle_program_change(_value=None):
        page_state["value"] = 1
        refresh_subjects()

    search_entry.bind("<KeyRelease>", handle_subject_search)
    program_menu.configure(command=handle_program_change)
    refresh_subjects()
