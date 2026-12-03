"""
EduMinds AI – Modern Login Screen
Enhanced with improved design, better UX, and modern styling.
"""
import customtkinter as ctk
from tkinter import messagebox
import database_manager
from ui.ui_theme import *


class LoginScreen(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("EduMinds AI — Login")
        self.geometry("1000x680")
        self.resizable(False, False)
        self.configure(fg_color=BG_MAIN)
        self._build_ui()
        self._center_window()

    def _center_window(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ── Left branding panel with modern design ──────────────────────────
        left = ctk.CTkFrame(self, fg_color=NAVY, corner_radius=0, width=420)
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_propagate(False)

        # Decorative elements
        top_accent = ctk.CTkFrame(left, fg_color=ACCENT, height=4)
        top_accent.pack(fill="x")
        top_accent.pack_propagate(False)

        brand = ctk.CTkFrame(left, fg_color="transparent")
        brand.place(relx=0.5, rely=0.5, anchor="center")

        # Logo with modern styling
        logo_frame = ctk.CTkFrame(brand, fg_color=ACCENT, corner_radius=16, width=80, height=80)
        logo_frame.pack(pady=(0, 20))
        logo_frame.pack_propagate(False)
        ctk.CTkLabel(
            logo_frame, text="🎓", font=("Segoe UI Emoji", 48), text_color=WHITE
        ).place(relx=0.5, rely=0.5, anchor="center")

        # Title
        ctk.CTkLabel(
            brand, text="EduMinds AI",
            font=("Segoe UI", 32, "bold"), text_color=WHITE
        ).pack()
        
        ctk.CTkLabel(
            brand, text="Academic & Mental Wellness",
            font=("Segoe UI", 13), text_color=ACCENT_LIGHT
        ).pack()
        
        ctk.CTkLabel(
            brand, text="Empowering Students Worldwide",
            font=("Segoe UI", 11), text_color=TEXT_LIGHT
        ).pack(pady=(2, 24))

        # Features list with modern styling
        features_frame = ctk.CTkFrame(brand, fg_color="transparent")
        features_frame.pack(fill="x", pady=(0, 24))
        
        features = [
            ("✨", "AI Counseling Support"),
            ("📚", "Smart Academic Mentoring"),
            ("💪", "Wellness & Mood Tracking"),
            ("🎯", "Study Resources Hub"),
            ("👥", "Human Counselor Connect"),
        ]
        
        for icon, feat in features:
            feat_row = ctk.CTkFrame(features_frame, fg_color="transparent")
            feat_row.pack(fill="x", pady=4)
            ctk.CTkLabel(
                feat_row, text=icon, font=("Segoe UI Emoji", 14), text_color=ACCENT_LIGHT
            ).pack(side="left", padx=(0, 10))
            ctk.CTkLabel(
                feat_row, text=feat, font=("Segoe UI", 12), text_color="#D0D8E0"
            ).pack(side="left")

        # Roles badge with modern design
        role_frame = ctk.CTkFrame(brand, fg_color=BLUE_DARK, corner_radius=12)
        role_frame.pack(fill="x", pady=(20, 0))
        ctk.CTkLabel(
            role_frame, text="Roles: 🎓 Student  |  🧠 Counselor  |  ⚙️ Admin",
            font=("Segoe UI", 11), text_color=ACCENT_LIGHT
        ).pack(pady=10)

        # ── Right form panel ─────────────────────────────────────────────────
        right = ctk.CTkFrame(self, fg_color=WHITE, corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")

        self.form_container = ctk.CTkFrame(right, fg_color="transparent", width=360)
        self.form_container.place(relx=0.5, rely=0.5, anchor="center")

        self._show_login()

    def _show_login(self):
        for w in self.form_container.winfo_children():
            w.destroy()

        # Header
        ctk.CTkLabel(
            self.form_container, text="Welcome Back 👋",
            font=("Segoe UI", 28, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", pady=(0, 6))
        
        ctk.CTkLabel(
            self.form_container, text="Sign in to your account to continue",
            font=("Segoe UI", 12), text_color=TEXT_GRAY
        ).pack(anchor="w", pady=(0, 28))

        # Username field
        ctk.CTkLabel(
            self.form_container, text="Username",
            font=("Segoe UI", 12, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w")
        self.uname = make_entry(self.form_container, "Enter your username", width=340, height=44)
        self.uname.pack(pady=(6, 14))

        # Password field
        ctk.CTkLabel(
            self.form_container, text="Password",
            font=("Segoe UI", 12, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w")
        self.passwd = make_entry(self.form_container, "Enter your password", width=340, height=44, show="*")
        self.passwd.pack(pady=(6, 24))
        self.passwd.bind("<Return>", lambda e: self._login())

        # Sign in button
        ActionButton(
            self.form_container, "SIGN IN", self._login,
            color=NAVY, width=340, height=48, icon="🔐"
        ).pack(pady=(0, 16))

        # Status label
        self.status_lbl = ctk.CTkLabel(
            self.form_container, text="",
            font=("Segoe UI", 11), text_color=DANGER
        )
        self.status_lbl.pack()

        # Register link
        register_frame = ctk.CTkFrame(self.form_container, fg_color="transparent")
        register_frame.pack(pady=(20, 0))
        
        ctk.CTkLabel(
            register_frame, text="Don't have an account?",
            font=("Segoe UI", 11), text_color=TEXT_GRAY
        ).pack()
        
        ctk.CTkButton(
            register_frame, text="Create Account →",
            fg_color="transparent", text_color=ACCENT,
            hover_color=BG_SECONDARY, font=("Segoe UI", 12, "bold"),
            command=self._show_register
        ).pack()

        # Demo credentials
        demo_frame = ctk.CTkFrame(self.form_container, fg_color=BG_SECONDARY, corner_radius=8)
        demo_frame.pack(pady=(20, 0), fill="x")
        
        ctk.CTkLabel(
            demo_frame, text="Demo Credentials",
            font=("Segoe UI", 10, "bold"), text_color=TEXT_MID
        ).pack(anchor="w", padx=10, pady=(8, 4))
        
        demo_text = "Login to access your EduMinds Dashboard"
        ctk.CTkLabel(
            demo_frame, text=demo_text,
            font=("Segoe UI", 9), text_color=TEXT_GRAY, justify="left"
        ).pack(anchor="w", padx=10, pady=(0, 8))

    def _show_register(self):
        for w in self.form_container.winfo_children():
            w.destroy()

        # Header
        ctk.CTkLabel(
            self.form_container, text="Create Account",
            font=("Segoe UI", 28, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", pady=(0, 6))
        
        ctk.CTkLabel(
            self.form_container, text="Join EduMinds AI today",
            font=("Segoe UI", 12), text_color=TEXT_GRAY
        ).pack(anchor="w", pady=(0, 20))

        # Form fields
        fields = [
            ("Full Name", "Your full name", False),
            ("Username", "Choose a username", False),
            ("Password", "Min 6 characters", True),
            ("Confirm Password", "Repeat password", True),
        ]
        self.reg = {}
        
        for label, ph, is_pass in fields:
            ctk.CTkLabel(
                self.form_container, text=label,
                font=("Segoe UI", 11, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w")
            e = make_entry(self.form_container, ph, width=340, height=40, show="*" if is_pass else "")
            e.pack(pady=(4, 10))
            self.reg[label] = e

        # Create button
        ActionButton(
            self.form_container, "CREATE ACCOUNT", self._do_register,
            color=SUCCESS, width=340, height=48, icon="✨"
        ).pack(pady=(10, 12))

        # Status label
        self.reg_status = ctk.CTkLabel(
            self.form_container, text="",
            font=("Segoe UI", 11), text_color=DANGER
        )
        self.reg_status.pack()

        # Back button
        ctk.CTkButton(
            self.form_container, text="← Back to Sign In",
            fg_color="transparent", text_color=ACCENT,
            hover_color=BG_SECONDARY, font=("Segoe UI", 11),
            command=self._show_login
        ).pack(pady=(12, 0))

    def _login(self):
        u = self.uname.get().strip()
        p = self.passwd.get()
        if not u or not p:
            self.status_lbl.configure(text="⚠️  Please fill in all fields.")
            return
        role = database_manager.verify_user(u, p)
        if role:
            self._open_dashboard(u, role)
        else:
            self.status_lbl.configure(text="⚠️  Invalid credentials. Try again.")
            self.passwd.delete(0, "end")

    def _do_register(self):
        name = self.reg["Full Name"].get().strip()
        uname = self.reg["Username"].get().strip()
        pwd = self.reg["Password"].get()
        cpwd = self.reg["Confirm Password"].get()

        if not all([name, uname, pwd, cpwd]):
            self.reg_status.configure(text="⚠️  All fields are required.")
            return
        if len(uname) < 3:
            self.reg_status.configure(text="⚠️  Username must be ≥ 3 characters.")
            return
        if len(pwd) < 6:
            self.reg_status.configure(text="⚠️  Password must be ≥ 6 characters.")
            return
        if pwd != cpwd:
            self.reg_status.configure(text="⚠️  Passwords do not match.")
            return

        if database_manager.register_user(uname, pwd, "Student", name):
            messagebox.showinfo("Account Created! 🎉", f"Welcome, {name}!\nYou can now sign in.")
            self._show_login()
        else:
            self.reg_status.configure(text="⚠️  Username already taken.")

    def _open_dashboard(self, username, role):
        self.withdraw()
        if role == "Student":
            from ui.student_dashboard import StudentDashboard
            app = StudentDashboard(username=username)
        elif role == "Counselor":
            from ui.counselor_dashboard import CounselorDashboard
            app = CounselorDashboard(username=username)
        else:
            from ui.admin_dashboard import AdminDashboard
            app = AdminDashboard(username=username)
        app.mainloop()
        self.destroy()
