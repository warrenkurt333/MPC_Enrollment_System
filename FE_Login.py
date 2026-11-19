
import sys
import os

sys.path.append(os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
))

from UI_Styles import create_styled_button

def handle_login():
    email = schoolMail.get()
    password = passwordInput.get()

    success, result = login_user(email, password)

    if not success:
        messagebox.showerror(
            "Login Failed",
            result
        )
        return

    user_data = result
    role = user_data["role"]

    if role in ("Admin", "Registrar"):
        dashboard_file = "FE_admin_dashboard.py"

    elif role == "Student":
        dashboard_file = "FE_student_dashboard.py"

    elif role == "Registrar":
        dashboard_file = "FE_registrar_dashboard.py"

    elif role == "Program Chair":
        program_code = user_data["program_code"]

        if program_code == "BSCpE":
            dashboard_file = "FE_program_chair_dashboard.py"

        elif program_code == "BSECE":
            dashboard_file = "FE_program_chair_dashboard.py"

        else:
            messagebox.showerror(
                "Login Error",
                "Invalid assigned program!"
            )
            return

    else:
        messagebox.showerror(
            "Access Denied",
            "Unknown account role!"
        )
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
            "Dashboard is not yet available."
        )
        return

    import subprocess

    login.destroy()

    if role in ["Student", "Program Chair"]:
        subprocess.Popen([
            sys.executable,
            dashboard_path,
            str(user_data["user_id"])
        ])
    else:
        subprocess.Popen([
            sys.executable,
            dashboard_path,
            str(user_data["user_id"])
        ])   



from BE_Login import login_user

import customtkinter
import tkinter
from tkinter import messagebox

customtkinter.set_appearance_mode("light")
customtkinter.set_default_color_theme("blue")

login = customtkinter.CTk()

login.title("MPC Enrollment System")
login.geometry("1000x500")
login.configure(fg_color="#402D5A")

# Login Frame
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

# Welcome Text
welcomeText = customtkinter.CTkLabel(
    master=LoginFrame,
    text="Welcome MPCian!",
    font=("Arial", 30, "bold"),
    text_color="#252525"
)

welcomeText.place(
    relx=0.5,
    rely=0.18,
    anchor=tkinter.CENTER
)

# School Email
schoolMail = customtkinter.CTkEntry(
    master=LoginFrame,
    placeholder_text="Enter your school email",
    font=("Arial", 14),
    height=45,
    corner_radius=8,
    border_color="#D6B52B"
)

schoolMail.place(
    relx=0.5,
    rely=0.38,
    relwidth=0.75,
    relheight=0.12,
    anchor=tkinter.CENTER
)

# Password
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
    relx=0.5,
    rely=0.55,
    relwidth=0.75,
    relheight=0.12,
    anchor=tkinter.CENTER
)

# Sign In Button
SignInButton = create_styled_button(
    master=LoginFrame,
    text="SIGN IN",
    font=("Arial", 15, "bold"),
    height=45,
    corner_radius=8,
    fg_color="#E5BD20",
    hover_color="#CDA719",
    text_color="#252525",
    command= handle_login
)

SignInButton.place(
    relx=0.5,
    rely=0.75,
    relwidth=0.75,
    relheight=0.12,
    anchor=tkinter.CENTER
)




login.mainloop()
