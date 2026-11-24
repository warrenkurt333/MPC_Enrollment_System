import sys
import os
import subprocess

sys.path.append(os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
))

from UI_Styles import create_styled_button
from BE_Login import login_user, complete_student_first_login

import customtkinter
import tkinter
from tkinter import messagebox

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
    setup_window.title("Complete Your Student Account Setup")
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
            "Before opening your Student Dashboard, you must set a new "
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

        if len(password) < 8:
            messagebox.showerror(
                "Invalid Password",
                "Your new password must be at least 8 characters long.",
                parent=setup_window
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

        success, result = complete_student_first_login(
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


def handle_login():
    email = schoolMail.get().strip()
    password = passwordInput.get()

    if not email or not password:
        messagebox.showerror(
            "Login Failed",
            "Please enter your school email and password.",
            parent=login
        )
        schoolMail.focus_set() if not email else passwordInput.focus_set()
        return

    success, result = login_user(email, password)

    if not success:
        messagebox.showerror(
            "Login Failed",
            result,
            parent=login
        )
        passwordInput.focus_set()
        return

    user_data = result

    if (
        user_data["role"] == "Student"
        and user_data.get("must_change_password")
    ):
        open_first_login_setup(user_data)
        return

    open_dashboard(user_data)


login = customtkinter.CTk()
login.title("MPC Enrollment System")
login.geometry("1000x500")
login.configure(fg_color="#402D5A")

LoginFrame = customtkinter.CTkFrame(
    master=login,
    width=400,
    height=400,
    corner_radius=20,
    fg_color="#FFFFFF",
    border_width=2,
    border_color="#E5C12E"
)
LoginFrame.place(
    relx=0.5,
    rely=0.5,
    relwidth=0.4,
    relheight=0.8,
    anchor=tkinter.CENTER
)

welcomeText = customtkinter.CTkLabel(
    master=LoginFrame,
    text="Welcome MPCian!",
    font=("Arial", 30, "bold"),
    text_color="#252525"
)
welcomeText.place(relx=0.5, rely=0.18, anchor=tkinter.CENTER)

schoolMail = customtkinter.CTkEntry(
    master=LoginFrame,
    placeholder_text="Enter your school email",
    font=("Arial", 14),
    height=45,
    corner_radius=8,
    border_color="#D6B52B"
)
schoolMail.place(
    relx=0.5, rely=0.38, relwidth=0.75,
    relheight=0.12, anchor=tkinter.CENTER
)

passwordInput = customtkinter.CTkEntry(
    master=LoginFrame,
    placeholder_text="Enter your password",
    font=("Arial", 14),
    height=45,
    corner_radius=8,
    show="*",
    border_color="#D6B52B"
)
passwordInput.place(
    relx=0.5, rely=0.55, relwidth=0.75,
    relheight=0.12, anchor=tkinter.CENTER
)

SignInButton = create_styled_button(
    master=LoginFrame,
    text="SIGN IN",
    font=("Arial", 15, "bold"),
    height=45,
    corner_radius=8,
    fg_color="#E5BD20",
    hover_color="#CDA719",
    text_color="#252525",
    command=handle_login
)
SignInButton.place(
    relx=0.5, rely=0.75, relwidth=0.75,
    relheight=0.12, anchor=tkinter.CENTER
)

login.bind("<Return>", lambda _event: handle_login())
login.after(100, schoolMail.focus_set)
login.mainloop()
