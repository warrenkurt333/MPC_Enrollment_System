"""Reusable Change Password dialog for authenticated dashboards."""

import customtkinter as ctk
from tkinter import messagebox

from BE_Login import change_account_password


PURPLE = "#402D5A"
GOLD = "#E5BD20"
WHITE = "#FFFFFF"


def open_change_password_window(parent, user_id):
    """Open a modal dialog requiring the current password before changing it."""
    dialog = ctk.CTkToplevel(parent)
    dialog.title("Change Password")
    dialog.geometry("480x540")
    dialog.resizable(False, False)
    dialog.configure(fg_color="#F6F3F8")
    dialog.transient(parent)
    dialog.update_idletasks()
    parent.update_idletasks()
    dialog_width, dialog_height = 480, 540
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - dialog_width) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - dialog_height) // 2)
    dialog.geometry(f"{dialog_width}x{dialog_height}+{x}+{y}")
    dialog.grab_set()

    card = ctk.CTkFrame(
        dialog, fg_color=WHITE, corner_radius=16,
        border_width=1, border_color="#E5BD20"
    )
    card.pack(fill="both", expand=True, padx=22, pady=22)

    ctk.CTkLabel(
        card, text="CHANGE PASSWORD",
        font=("Arial", 22, "bold"), text_color=PURPLE
    ).pack(pady=(22, 8))

    ctk.CTkLabel(
        card,
        text="Enter your current password, then choose a new password.",
        font=("Arial", 12), text_color="#666666",
        wraplength=360, justify="center"
    ).pack(padx=22, pady=(0, 16))

    fields = []
    for label, placeholder in (
        ("CURRENT PASSWORD", "Enter current password"),
        ("NEW PASSWORD", "At least 8 characters"),
        ("CONFIRM NEW PASSWORD", "Re-enter new password"),
    ):
        ctk.CTkLabel(
            card, text=label, font=("Arial", 11, "bold"),
            text_color=PURPLE
        ).pack(anchor="w", padx=30, pady=(8, 4))
        entry = ctk.CTkEntry(
            card, placeholder_text=placeholder, show="*", height=38
        )
        entry.pack(fill="x", padx=30)
        fields.append(entry)

    current_entry, new_entry, confirm_entry = fields

    def toggle_visibility():
        show_value = "" if current_entry.cget("show") == "*" else "*"
        for entry in fields:
            entry.configure(show=show_value)
        visibility_button.configure(
            text="HIDE PASSWORDS" if show_value == "" else "SHOW PASSWORDS"
        )

    visibility_button = ctk.CTkButton(
        card, text="SHOW PASSWORDS", height=28, width=130,
        fg_color="transparent", hover_color="#EEEAF2",
        text_color=PURPLE, command=toggle_visibility
    )
    visibility_button.pack(anchor="e", padx=30, pady=(6, 4))

    def submit_change():
        current_password = current_entry.get()
        new_password = new_entry.get()
        confirmation = confirm_entry.get()

        if not current_password or not new_password or not confirmation:
            messagebox.showerror(
                "Incomplete Information",
                "Please complete all password fields.",
                parent=dialog
            )
            return

        if new_password != confirmation:
            messagebox.showerror(
                "Password Mismatch",
                "The new password and confirmation do not match.",
                parent=dialog
            )
            confirm_entry.focus_set()
            return

        success, result = change_account_password(
            user_id, current_password, new_password
        )
        if not success:
            messagebox.showerror("Unable to Change Password", result, parent=dialog)
            new_entry.focus_set()
            return

        messagebox.showinfo("Password Changed", result, parent=dialog)
        dialog.grab_release()
        dialog.destroy()

    ctk.CTkButton(
        card, text="SAVE NEW PASSWORD", height=42,
        fg_color=GOLD, hover_color="#D4AC18",
        text_color="#252525", command=submit_change
    ).pack(fill="x", padx=30, pady=(12, 20))

    dialog.protocol(
        "WM_DELETE_WINDOW",
        lambda: (dialog.grab_release(), dialog.destroy())
    )
    current_entry.focus_set()
    return dialog
