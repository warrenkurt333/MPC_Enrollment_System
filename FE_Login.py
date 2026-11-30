import sys
import os
import subprocess
import re

sys.path.append(os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
))

from UI_Styles import create_styled_button
from BE_Login import (
    login_user, complete_first_login,
    get_account_security_question, reset_account_password,
    validate_password_strength, initialize_login_database
)

import customtkinter
import tkinter
from tkinter import messagebox

# Prepare the schema on first run. Never silently recreate an existing
# zero-byte database, because it may indicate that a populated DB was lost.
try:
    initialize_login_database()
except Exception as error:
    error_root = tkinter.Tk()
    error_root.withdraw()
    messagebox.showerror(
        "Database Initialization Failed",
        str(error),
        parent=error_root
    )
    error_root.destroy()
    raise SystemExit(1)

customtkinter.set_appearance_mode("light")
customtkinter.set_default_color_theme("blue")

SECURITY_QUESTIONS = [
    "What was the name of your first school?",
    "What is the name of your favorite teacher?",
    "What city were you born in?",
    "What is the name of your childhood best friend?",
    "What was your favorite subject in school?"
]




def open_dashboard(user_data):
    role = user_data["role"]

    if role in ("Admin", "Registrar"):
        dashboard_file = "FE_admin_dashboard.py"
    elif role == "Student":
        dashboard_file = "FE_student_dashboard.py"
    elif role == "Program Chair":
        program_code = user_data["program_code"]
        if program_code in ("BSCpE", "BSECE"):
            dashboard_file = "FE_program_chair_dashboard.py"
        else:
            messagebox.showerror(
                "Login Error",
                "Invalid assigned program!",
                parent=login
            )
            login.deiconify()
            return
    else:
        messagebox.showerror(
            "Access Denied",
            "Unknown account role!",
            parent=login
        )
        login.deiconify()
        return

    dashboard_path = os.path.join(
        os.path.dirname(__file__),
        dashboard_file
    )

    if not os.path.exists(dashboard_path):
        messagebox.showinfo(
            "Login Successful",
            f"Welcome, {user_data['full_name']}!\n"
            f"Role: {role}\n\n"
            "Dashboard is not yet available.",
            parent=login
        )
        login.deiconify()
        return

    login.destroy()
    subprocess.Popen([
        sys.executable,
        dashboard_path,
        str(user_data["user_id"])
    ])


def open_first_login_setup(user_data):
    login.withdraw()

    setup_window = customtkinter.CTkToplevel(login)
    setup_window.title("Complete Your Account Setup")
    setup_window.geometry("560x650")
    setup_window.resizable(False, False)
    setup_window.configure(fg_color="#402D5A")
    setup_window.transient(login)
    setup_window.grab_set()

    card = customtkinter.CTkFrame(
        setup_window,
        fg_color="#FFFFFF",
        corner_radius=18,
        border_width=2,
        border_color="#E5C12E"
    )
    card.pack(fill="both", expand=True, padx=28, pady=24)

    customtkinter.CTkLabel(
        card,
        text="SECURE YOUR ACCOUNT",
        font=("Arial", 23, "bold"),
        text_color="#352447"
    ).pack(pady=(24, 8))

    customtkinter.CTkLabel(
        card,
        text=(
            "Before opening your dashboard, you must set a new "
            "password and choose a security question for account recovery."
        ),
        font=("Arial", 13),
        text_color="#666666",
        wraplength=440,
        justify="center"
    ).pack(padx=24, pady=(0, 18))

    customtkinter.CTkLabel(
        card, text="NEW PASSWORD",
        font=("Arial", 12, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=38, pady=(4, 5))

    new_password = customtkinter.CTkEntry(
        card, placeholder_text="At least 8 characters",
        show="*", height=42
    )
    new_password.pack(fill="x", padx=38)

    customtkinter.CTkLabel(
        card, text="CONFIRM NEW PASSWORD",
        font=("Arial", 12, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=38, pady=(14, 5))

    confirm_password = customtkinter.CTkEntry(
        card, placeholder_text="Re-enter your new password",
        show="*", height=42
    )
    confirm_password.pack(fill="x", padx=38)

    customtkinter.CTkLabel(
        card, text="SECURITY QUESTION",
        font=("Arial", 12, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=38, pady=(14, 5))

    question_menu = customtkinter.CTkOptionMenu(
        card,
        values=SECURITY_QUESTIONS,
        height=40,
        fg_color="#352447",
        button_color="#59436F",
        button_hover_color="#49365F",
        dropdown_fg_color="#FFFFFF",
        dropdown_text_color="#352447"
    )
    question_menu.pack(fill="x", padx=38)

    customtkinter.CTkLabel(
        card, text="SECURITY ANSWER",
        font=("Arial", 12, "bold"), text_color="#352447"
    ).pack(anchor="w", padx=38, pady=(14, 5))

    answer_entry = customtkinter.CTkEntry(
        card, placeholder_text="Enter your answer",
        height=42
    )
    answer_entry.pack(fill="x", padx=38)

    def toggle_password_visibility():
        show_value = "" if new_password.cget("show") == "*" else "*"
        new_password.configure(show=show_value)
        confirm_password.configure(show=show_value)
        visibility_button.configure(
            text="HIDE PASSWORD" if show_value == "" else "SHOW PASSWORD"
        )

    visibility_button = create_styled_button(
        card,
        text="SHOW PASSWORD",
        height=30,
        fg_color="transparent",
        hover_color="#EEEAF2",
        text_color="#352447",
        command=toggle_password_visibility
    )
    visibility_button.pack(anchor="e", padx=38, pady=(5, 0))

    def finish_setup():
        password = new_password.get()
        confirmation = confirm_password.get()
        question = question_menu.get()
        answer = answer_entry.get()

        if not all([password, confirmation, question, answer.strip()]):
            messagebox.showerror(
                "Incomplete Information",
                "Please complete all fields.",
                parent=setup_window
            )
            return

        password_ok, password_message = validate_password_strength(password)
        if not password_ok:
            messagebox.showerror(
                "Invalid Password", password_message, parent=setup_window
            )
            new_password.focus_set()
            return

        if password != confirmation:
            messagebox.showerror(
                "Password Mismatch",
                "The new password and confirmation do not match.",
                parent=setup_window
            )
            confirm_password.focus_set()
            return

        success, result = complete_first_login(
            user_data["user_id"],
            password,
            question,
            answer
        )

        if not success:
            messagebox.showerror(
                "Setup Failed", str(result), parent=setup_window
            )
            return

        messagebox.showinfo(
            "Account Secured",
            "Your password and recovery question have been saved.",
            parent=setup_window
        )

        setup_window.grab_release()
        setup_window.destroy()
        open_dashboard(user_data)

    create_styled_button(
        card,
        text="SAVE AND CONTINUE",
        height=44,
        fg_color="#E5BD20",
        hover_color="#CDA719",
        text_color="#252525",
        command=finish_setup
    ).pack(fill="x", padx=38, pady=(20, 18))

    def close_setup():
        setup_window.grab_release()
        setup_window.destroy()
        login.destroy()

    setup_window.protocol("WM_DELETE_WINDOW", close_setup)
    new_password.focus_set()



def open_forgot_password():
    recovery = customtkinter.CTkToplevel(login)
    recovery.title("Account Password Recovery")
    recovery.geometry("540x570")
    recovery.resizable(False, False)
    recovery.configure(fg_color="#402D5A")
    recovery.transient(login)
    recovery.grab_set()

    card = customtkinter.CTkFrame(
        recovery, fg_color="#FFFFFF", corner_radius=18,
        border_width=2, border_color="#E5C12E"
    )
    card.pack(fill="both", expand=True, padx=24, pady=22)

    customtkinter.CTkLabel(
        card, text="FORGOT PASSWORD",
        font=("Arial", 22, "bold"), text_color="#352447"
    ).pack(pady=(20, 8))

    customtkinter.CTkLabel(
        card, text="Enter your school email to retrieve your security question.",
        font=("Arial", 12), text_color="#666666", wraplength=430
    ).pack(padx=24, pady=(0, 14))

    email_entry = customtkinter.CTkEntry(
        card, placeholder_text="School email", height=40
    )
    email_entry.pack(fill="x", padx=32)
    email_entry.insert(0, schoolMail.get().strip())

    question_label = customtkinter.CTkLabel(
        card, text="Security question will appear here.",
        font=("Arial", 13, "bold"), text_color="#352447",
        wraplength=430, justify="left"
    )
    question_label.pack(anchor="w", padx=32, pady=(18, 8))

    answer_entry = customtkinter.CTkEntry(
        card, placeholder_text="Your security answer", height=40
    )
    answer_entry.pack(fill="x", padx=32)

    new_entry = customtkinter.CTkEntry(
        card, placeholder_text="New password (at least 8 characters)",
        show="*", height=40
    )
    new_entry.pack(fill="x", padx=32, pady=(12, 0))

    confirm_entry = customtkinter.CTkEntry(
        card, placeholder_text="Confirm new password", show="*", height=40
    )
    confirm_entry.pack(fill="x", padx=32, pady=(10, 0))

    status_label = customtkinter.CTkLabel(
        card, text="", font=("Arial", 11), text_color="#C0392B",
        wraplength=430
    )
    status_label.pack(padx=28, pady=(8, 0))

    recovery_state = {"question_loaded": False}

    def load_question():
        email = email_entry.get().strip()
        success, result = get_account_security_question(email)
        if not success:
            recovery_state["question_loaded"] = False
            question_label.configure(text="Security question unavailable.")
            status_label.configure(text=str(result), text_color="#C0392B")
            return

        recovery_state["question_loaded"] = True
        question_label.configure(text=f"Security Question: {result}")
        status_label.configure(
            text="Enter your answer and choose a new password.",
            text_color="#287A3D"
        )
        answer_entry.focus_set()

    def save_new_password():
        if not recovery_state["question_loaded"]:
            status_label.configure(
                text="Please load your security question first.",
                text_color="#C0392B"
            )
            return

        password = new_entry.get()
        confirmation = confirm_entry.get()

        if not all([
            email_entry.get().strip(), answer_entry.get().strip(),
            password, confirmation
        ]):
            status_label.configure(
                text="Please complete all recovery fields.",
                text_color="#C0392B"
            )
            return

        password_ok, password_message = validate_password_strength(password)
        if not password_ok:
            status_label.configure(
                text=password_message, text_color="#C0392B"
            )
            new_entry.focus_set()
            return

        if password != confirmation:
            status_label.configure(
                text="Passwords do not match.",
                text_color="#C0392B"
            )
            confirm_entry.focus_set()
            return

        success, result = reset_account_password(
            email_entry.get().strip(),
            answer_entry.get(),
            password
        )

        if not success:
            status_label.configure(text=str(result), text_color="#C0392B")
            answer_entry.focus_set()
            return

        messagebox.showinfo(
            "Password Reset",
            str(result),
            parent=recovery
        )
        recovery.grab_release()
        recovery.destroy()
        passwordInput.delete(0, "end")
        passwordInput.focus_set()

    create_styled_button(
        card, text="LOAD SECURITY QUESTION", height=40,
        fg_color="#352447", hover_color="#49365F",
        text_color="#FFFFFF", command=load_question
    ).pack(fill="x", padx=32, pady=(14, 8))

    create_styled_button(
        card, text="RESET PASSWORD", height=42,
        fg_color="#E5BD20", hover_color="#CDA719",
        text_color="#252525", command=save_new_password
    ).pack(fill="x", padx=32, pady=(4, 14))

    email_entry.focus_set()



def show_login_error(message, color="#C0392B"):
    login_status.configure(text=message, text_color=color)


def clear_login_fields():
    schoolMail.delete(0, "end")
    passwordInput.delete(0, "end")
    show_login_error("")
    schoolMail.focus_set()


def toggle_login_password():
    is_hidden = passwordInput.cget("show") == "*"
    passwordInput.configure(show="" if is_hidden else "*")
    password_visibility_button.configure(
        text="HIDE" if is_hidden else "SHOW",
    )


def handle_login():
    email = schoolMail.get().strip()
    password = passwordInput.get()

    show_login_error("")

    if not email:
        show_login_error("Please enter your school email.")
        schoolMail.focus_set()
        return

    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        show_login_error("Please enter a valid school email address.")
        schoolMail.focus_set()
        return

    if not password:
        show_login_error("Please enter your password.")
        passwordInput.focus_set()
        return

    success, result = login_user(email, password)

    if not success:
        show_login_error(str(result))
        passwordInput.delete(0, "end")
        passwordInput.focus_set()
        return

    user_data = result

    if user_data.get("must_change_password"):
        open_first_login_setup(user_data)
        return

    open_dashboard(user_data)


login = customtkinter.CTk()
login.title("MPES - Marikina Polytechnic Enrollment System")
login.geometry("1100x650")
login.minsize(1000, 600)
login.configure(fg_color="#F3F0F7")

# Left branding panel
BrandPanel = customtkinter.CTkFrame(
    master=login,
    corner_radius=24,
    fg_color="#402D5A",
    border_width=1,
    border_color="#5B4772"
)
BrandPanel.place(
    relx=0.045, rely=0.08, relwidth=0.405, relheight=0.84
)

customtkinter.CTkLabel(
    master=BrandPanel,
    text="MPES",
    font=("Arial", 54, "bold"),
    text_color="#E5BD20"
).place(relx=0.5, rely=0.27, anchor=tkinter.CENTER)

customtkinter.CTkFrame(
    master=BrandPanel,
    fg_color="#E5BD20",
    corner_radius=4,
    width=82,
    height=4
).place(relx=0.5, rely=0.39, anchor=tkinter.CENTER)

customtkinter.CTkLabel(
    master=BrandPanel,
    text="MARIKINA POLYTECHNIC",
    font=("Arial", 17, "bold"),
    text_color="#FFFFFF"
).place(relx=0.5, rely=0.49, anchor=tkinter.CENTER)

customtkinter.CTkLabel(
    master=BrandPanel,
    text="ENROLLMENT SYSTEM",
    font=("Arial", 14),
    text_color="#E5DDEC"
).place(relx=0.5, rely=0.56, anchor=tkinter.CENTER)

customtkinter.CTkLabel(
    master=BrandPanel,
    text="STUDENT AND STAFF PORTAL",
    font=("Arial", 10, "bold"),
    text_color="#D7C9E3"
).place(relx=0.5, rely=0.88, anchor=tkinter.CENTER)

# Login card
LoginFrame = customtkinter.CTkFrame(
    master=login,
    corner_radius=24,
    fg_color="#FFFFFF",
    border_width=1,
    border_color="#E6DFEC"
)
LoginFrame.place(
    relx=0.505, rely=0.08, relwidth=0.45, relheight=0.84
)

welcomeText = customtkinter.CTkLabel(
    master=LoginFrame,
    text="Welcome MPCian!",
    font=("Arial", 29, "bold"),
    text_color="#352447"
)
welcomeText.place(relx=0.5, rely=0.17, anchor=tkinter.CENTER)

customtkinter.CTkLabel(
    master=LoginFrame,
    text="Sign in to continue to your account",
    font=("Arial", 12),
    text_color="#77717E"
).place(relx=0.5, rely=0.235, anchor=tkinter.CENTER)

customtkinter.CTkLabel(
    master=LoginFrame,
    text="SCHOOL EMAIL",
    font=("Arial", 11, "bold"),
    text_color="#49365F"
).place(relx=0.12, rely=0.315, anchor="w")

schoolMail = customtkinter.CTkEntry(
    master=LoginFrame,
    placeholder_text="Enter your school email",
    font=("Arial", 14),
    height=46,
    corner_radius=10,
    border_width=1,
    border_color="#D6C9E2",
    fg_color="#FBFAFC",
    text_color="#25212A"
)
schoolMail.place(
    relx=0.5, rely=0.385, relwidth=0.76,
    relheight=0.085, anchor=tkinter.CENTER
)

customtkinter.CTkLabel(
    master=LoginFrame,
    text="PASSWORD",
    font=("Arial", 11, "bold"),
    text_color="#49365F"
).place(relx=0.12, rely=0.485, anchor="w")

passwordInput = customtkinter.CTkEntry(
    master=LoginFrame,
    placeholder_text="Enter your password",
    font=("Arial", 14),
    height=46,
    corner_radius=10,
    show="*",
    border_width=1,
    border_color="#D6C9E2",
    fg_color="#FBFAFC",
    text_color="#25212A"
)
passwordInput.place(
    relx=0.435, rely=0.555, relwidth=0.63,
    relheight=0.085, anchor=tkinter.CENTER
)

password_visibility_button = customtkinter.CTkButton(
    master=LoginFrame,
    text="SHOW",
    width=62,
    height=34,
    corner_radius=8,
    font=("Arial", 10, "bold"),
    fg_color="#EEEAF2",
    hover_color="#DDD5E6",
    text_color="#352447",
    command=toggle_login_password
)
password_visibility_button.place(
    relx=0.865, rely=0.555, anchor=tkinter.CENTER
)

login_status = customtkinter.CTkLabel(
    master=LoginFrame,
    text="",
    font=("Arial", 11),
    text_color="#C0392B",
    wraplength=360,
    justify="center"
)
login_status.place(
    relx=0.5, rely=0.675, relwidth=0.82,
    anchor=tkinter.CENTER
)

SignInButton = create_styled_button(
    master=LoginFrame,
    text="SIGN IN",
    font=("Arial", 14, "bold"),
    height=46,
    corner_radius=10,
    fg_color="#E5BD20",
    hover_color="#CDA719",
    text_color="#252525",
    command=handle_login
)
SignInButton.place(
    relx=0.30, rely=0.785, relwidth=0.37,
    relheight=0.095, anchor=tkinter.CENTER
)

ClearButton = customtkinter.CTkButton(
    master=LoginFrame,
    text="CLEAR",
    font=("Arial", 12, "bold"),
    height=46,
    corner_radius=10,
    fg_color="#EEEAF2",
    hover_color="#DDD5E6",
    text_color="#352447",
    command=clear_login_fields
)
ClearButton.place(
    relx=0.70, rely=0.785, relwidth=0.37,
    relheight=0.095, anchor=tkinter.CENTER
)

ForgotPasswordButton = customtkinter.CTkButton(
    master=LoginFrame,
    text="Forgot Password?",
    font=("Arial", 12, "underline"),
    fg_color="transparent",
    hover_color="#F4F0F7",
    text_color="#59436F",
    height=30,
    command=open_forgot_password
)
ForgotPasswordButton.place(
    relx=0.5, rely=0.91, relwidth=0.75,
    relheight=0.06, anchor=tkinter.CENTER
)

login.bind("<Return>", lambda _event: handle_login())
login.after(100, schoolMail.focus_set)
login.mainloop()
