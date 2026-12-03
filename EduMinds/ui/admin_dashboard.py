"""
EduMinds AI – Admin Dashboard
Full system management: users, resources, analytics.
"""
import customtkinter as ctk
from tkinter import messagebox
import database_manager
from ui.ui_theme import *

try:
    from core import risk_engine
    RISK_AVAILABLE = True
except ImportError:
    RISK_AVAILABLE = False


class AdminDashboard(ctk.CTk):
    def __init__(self, username="admin"):
        super().__init__()
        self.username = username
        self.profile  = database_manager.get_profile(username) or {}

        self.title("EduMinds AI  —  Admin Panel")
        self.geometry("1280x780")
        self.minsize(1100, 680)
        self.configure(fg_color=BG_MAIN)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_sidebar()
        self._build_topbar()
        self._build_content()
        self.show_dashboard()
        self._center_window()

    def _center_window(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    # ══════════════════ LAYOUT ══════════════════

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=SIDEBAR_W, fg_color=NAVY, corner_radius=0)
        self.sidebar.grid(row=0, column=0, rowspan=3, sticky="nsew")
        self.sidebar.grid_propagate(False)

        logo = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo.pack(pady=(28, 6), padx=20)
        ctk.CTkLabel(logo, text="🛠", font=("Segoe UI Emoji", 38)).pack()
        ctk.CTkLabel(logo, text="EduMinds AI", font=("Georgia", 17, "bold"), text_color=WHITE).pack()
        ctk.CTkLabel(logo, text="Admin Panel", font=("Helvetica", 11), text_color="#607A9C").pack()

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BLUE_DARK).pack(fill="x", padx=20, pady=14)

        self.nav_btns = {}
        nav_items = [
            ("🏠", "Dashboard",    self.show_dashboard),
            ("👥", "Manage Users", self.show_users),
            ("📚", "Resources",    self.show_resources),
            ("📊", "Analytics",    self.show_analytics),
            ("➕", "Add User",     self.show_add_user),
        ]
        for icon, label, cmd in nav_items:
            btn = NavButton(self.sidebar, icon, label,
                            command=lambda l=label, c=cmd: self._nav(l, c))
            btn.pack(fill="x", padx=14, pady=2)
            self.nav_btns[label] = btn

        ctk.CTkFrame(self.sidebar, fg_color="transparent").pack(expand=True)
        ctk.CTkButton(self.sidebar, text="  🚪  Logout",
                      fg_color="transparent", text_color="#607A9C",
                      hover_color="#1A2C42", anchor="w",
                      font=("Helvetica", 12), height=40,
                      command=self._logout).pack(fill="x", padx=14, pady=(0, 16))

    def _nav(self, label, cmd):
        for btn in self.nav_btns.values():
            btn.set_active(False)
        self.nav_btns[label].set_active(True)
        cmd()

    def _build_topbar(self):
        self.topbar = ctk.CTkFrame(self, height=58, fg_color=WHITE,
                                   corner_radius=0, border_width=1, border_color=BORDER)
        self.topbar.grid(row=0, column=1, sticky="ew")
        self.topbar.grid_propagate(False)

        self.page_title_lbl = ctk.CTkLabel(self.topbar, text="Dashboard",
                                           font=("Georgia", 17, "bold"), text_color=TEXT_DARK)
        self.page_title_lbl.place(relx=0.02, rely=0.5, anchor="w")

        info = ctk.CTkFrame(self.topbar, fg_color="transparent")
        info.place(relx=0.98, rely=0.5, anchor="e")
        ctk.CTkLabel(info, text="🛠 Administrator", font=("Helvetica", 13, "bold"),
                     text_color=ACCENT3).pack(side="left", padx=(0, 16))

    def _build_content(self):
        self.content = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

    def _set_title(self, t):
        self.page_title_lbl.configure(text=t)

    def _clear(self):
        for w in self.content.winfo_children():
            w.destroy()

    # ══════════════════ DASHBOARD ══════════════════

    def show_dashboard(self):
        self._nav("Dashboard", lambda: None)
        self._set_title("Admin Dashboard")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="System Overview 🛠",
                     font=("Georgia", 22, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22, 2))
        ctk.CTkLabel(scroll, text="EduMinds AI — Admin Control Panel",
                     font=("Helvetica", 13), text_color=TEXT_GRAY).pack(anchor="w", padx=28, pady=(0, 18))

        # ── Fetch counts via get_dashboard_counts (handles role case mismatch) ──
        conn = database_manager.get_connection()
        total_users, students, counselors, ai_chats = database_manager.get_dashboard_counts(conn)
        conn.close()

        # Also pull extended stats (mood_logs, sessions, avg_mood)
        stats = database_manager.get_admin_stats()

        # ── Row 1: core user / chat counts (4 cards) ──
        stats_row = ctk.CTkFrame(scroll, fg_color="transparent")
        stats_row.pack(fill="x", padx=24, pady=(0, 20))
        for i in range(4):
            stats_row.grid_columnconfigure(i, weight=1)

        card_data = [
            ("👥", total_users,  "Total Users",   NAVY),
            ("🎓", students,     "Students",      ACCENT),
            ("🧠", counselors,   "Counselors",    ACCENT2),
            ("💬", ai_chats,     "AI Chats",      ACCENT3),
        ]
        for i, (icon, val, label, color) in enumerate(card_data):
            StatCard(stats_row, icon, val, label, color).grid(row=0, column=i, padx=6, sticky="nsew")

        # ── Row 2: activity stats (3 cards) ──
        stats_row2 = ctk.CTkFrame(scroll, fg_color="transparent")
        stats_row2.pack(fill="x", padx=24, pady=(0, 24))
        for i in range(3):
            stats_row2.grid_columnconfigure(i, weight=1)

        card_data2 = [
            ("📊", stats["mood_logs"],  "Mood Logs",          WARNING),
            ("🤝", stats["sessions"],   "Counselor Sessions",  SUCCESS),
            ("😊", f"{stats['avg_mood']}/10", "Avg Mood Score", TEAL),
        ]
        for i, (icon, val, label, color) in enumerate(card_data2):
            StatCard(stats_row2, icon, val, label, color).grid(row=0, column=i, padx=6, sticky="nsew")

        # Quick actions
        ctk.CTkLabel(scroll, text="Quick Actions",
                     font=("Georgia", 16, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(0, 10))
        actions = ctk.CTkFrame(scroll, fg_color="transparent")
        actions.pack(fill="x", padx=24, pady=(0, 20))
        for i in range(3):
            actions.grid_columnconfigure(i, weight=1)

        quick = [
            ("👥 Manage Users",   self.show_users,     ACCENT),
            ("📚 Add Resource",   self.show_resources,  ACCENT2),
            ("➕ Add User",       self.show_add_user,   SUCCESS),
        ]
        for i, (label, cmd, color) in enumerate(quick):
            ctk.CTkButton(actions, text=label, fg_color=color,
                          hover_color=_darken(color),
                          font=("Helvetica", 13, "bold"), height=50,
                          corner_radius=12, command=lambda l=label, c=cmd: self._nav(l.split(" ", 1)[1], c)).grid(
                row=0, column=i, padx=6, sticky="ew")

    # ══════════════════ MANAGE USERS ══════════════════

    def show_users(self):
        self._nav("Manage Users", lambda: None)
        self._set_title("Manage Users")
        self._clear()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        # Header
        header = ctk.CTkFrame(main, fg_color="transparent", height=40)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(header, text="All Users", font=("Georgia", 18, "bold"),
                     text_color=TEXT_DARK).pack(side="left")
        ActionButton(header, "Add New User", self.show_add_user, color=SUCCESS,
                     icon="➕", width=150, height=38).pack(side="right")

        # Table
        table_frame = ctk.CTkScrollableFrame(main, fg_color=WHITE, corner_radius=14,
                                              border_width=1, border_color=BORDER)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.grid_columnconfigure((0, 1, 2, 3, 4, 5), weight=1)

        # Header row
        headers = ["Username", "Full Name", "Role", "Email", "Risk", "Status", "Actions"]
        table_frame.grid_columnconfigure((0, 1, 2, 3, 4, 5, 6), weight=1)
        for i, h in enumerate(headers):
            ctk.CTkLabel(table_frame, text=h, font=("Helvetica", 12, "bold"),
                         text_color=TEXT_MID, fg_color=BG_MAIN,
                         corner_radius=0).grid(row=0, column=i, sticky="ew", padx=4, pady=8)

        Divider(table_frame).grid(row=1, column=0, columnspan=7, sticky="ew", padx=4)

        users = database_manager.get_all_users()
        for j, user in enumerate(users):
            row = j + 2
            role_color  = {"Student": ACCENT, "Counselor": ACCENT2, "Admin": ACCENT3}.get(user["role"], TEXT_GRAY)
            active_color = SUCCESS if user["is_active"] else DANGER
            active_text  = "Active" if user["is_active"] else "Inactive"

            for col, val in enumerate([
                user["username"], user["full_name"] or "—", "", user["email"] or "—", "", "", ""
            ]):
                if col == 2:
                    ctk.CTkLabel(table_frame, text=user["role"],
                                 font=("Helvetica", 11, "bold"), text_color=role_color,
                                 fg_color=f"#{_hex_lighten(role_color)}", corner_radius=10,
                                 width=80).grid(row=row, column=col, padx=4, pady=6)
                elif col == 4:
                    # Risk badge — students only
                    if user["role"] == "Student" and RISK_AVAILABLE:
                        risk = risk_engine.compute_risk_score(user["username"])
                        r_color = {
                            "HIGH":   DANGER,
                            "MEDIUM": WARNING,
                            "LOW":    SUCCESS,
                        }.get(risk["level"], TEXT_GRAY)
                        ctk.CTkLabel(table_frame, text=risk["badge"],
                                     font=("Helvetica", 10, "bold"), text_color=WHITE,
                                     fg_color=r_color, corner_radius=6,
                                     width=88).grid(row=row, column=col, padx=4, pady=6)
                    else:
                        ctk.CTkLabel(table_frame, text="—",
                                     font=("Helvetica", 11), text_color=TEXT_GRAY).grid(
                            row=row, column=col, padx=4, pady=6)
                elif col == 5:
                    ctk.CTkLabel(table_frame, text=active_text,
                                 font=("Helvetica", 11, "bold"), text_color=active_color).grid(
                        row=row, column=col, padx=4, pady=6)
                elif col == 6:
                    btn_frame = ctk.CTkFrame(table_frame, fg_color="transparent")
                    btn_frame.grid(row=row, column=col, padx=4, pady=4)
                    if user["role"] != "Admin":
                        ctk.CTkButton(btn_frame, text="Toggle", width=68, height=28,
                                      fg_color=WARNING, hover_color="#B7791F",
                                      font=("Helvetica", 10, "bold"), corner_radius=6,
                                      command=lambda u=user["username"]: self._toggle_user(u)).pack(side="left", padx=2)
                        ctk.CTkButton(btn_frame, text="Delete", width=60, height=28,
                                      fg_color=DANGER, hover_color="#C53030",
                                      font=("Helvetica", 10, "bold"), corner_radius=6,
                                      command=lambda u=user["username"]: self._delete_user(u)).pack(side="left", padx=2)
                    else:
                        ctk.CTkLabel(btn_frame, text="—", text_color=TEXT_GRAY,
                                     font=("Helvetica", 12)).pack()
                else:
                    ctk.CTkLabel(table_frame, text=str(val),
                                 font=("Helvetica", 12), text_color=TEXT_DARK).grid(
                        row=row, column=col, padx=4, pady=6)

    def _toggle_user(self, username):
        database_manager.toggle_user_active(username)
        self.show_users()

    def _delete_user(self, username):
        if messagebox.askyesno("Delete User", f"Permanently delete '{username}'? This cannot be undone."):
            database_manager.delete_user(username)
            self.show_users()

    # ══════════════════ RESOURCES ══════════════════

    def show_resources(self):
        self._nav("Resources", lambda: None)
        self._set_title("Manage Study Resources")
        self._clear()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        # Add resource form
        form_card = ctk.CTkFrame(main, fg_color=WHITE, corner_radius=14,
                                  border_width=1, border_color=BORDER)
        form_card.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        ctk.CTkLabel(form_card, text="Add New Resource", font=("Georgia", 15, "bold"),
                     text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(16, 10))

        form_row = ctk.CTkFrame(form_card, fg_color="transparent")
        form_row.pack(fill="x", padx=20, pady=(0, 16))
        form_row.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.res_title = make_entry(form_row, "Resource Title", width=200, height=38)
        self.res_title.grid(row=0, column=0, padx=4)

        self.res_link = make_entry(form_row, "URL / Link", width=200, height=38)
        self.res_link.grid(row=0, column=1, padx=4)

        self.res_cat = ctk.CTkComboBox(form_row,
            values=["Python", "Java", "DSA", "Web", "Math", "AI", "Wellness", "General", "React"],
            width=140, height=38, font=("Helvetica", 12))
        self.res_cat.set("Python")
        self.res_cat.grid(row=0, column=2, padx=4)

        self.res_desc = make_entry(form_row, "Short description", width=180, height=38)
        self.res_desc.grid(row=0, column=3, padx=4)

        ActionButton(form_card, "Add Resource", self._add_resource, color=SUCCESS,
                     icon="➕", width=160, height=38).pack(anchor="w", padx=20, pady=(0, 16))

        # Resources list
        res_scroll = ctk.CTkScrollableFrame(main, fg_color=WHITE, corner_radius=14,
                                             border_width=1, border_color=BORDER)
        res_scroll.grid(row=1, column=0, sticky="nsew")
        res_scroll.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)

        headers = ["Title", "Category", "Link", "Added By", "Action"]
        for i, h in enumerate(headers):
            ctk.CTkLabel(res_scroll, text=h, font=("Helvetica", 12, "bold"),
                         text_color=TEXT_MID, fg_color=BG_MAIN).grid(row=0, column=i, padx=6, pady=8, sticky="ew")
        Divider(res_scroll).grid(row=1, column=0, columnspan=5, sticky="ew", padx=4)

        resources = database_manager.get_all_resources()
        for j, res in enumerate(resources):
            r = j + 2
            ctk.CTkLabel(res_scroll, text=res["title"][:30], font=("Helvetica", 12),
                         text_color=TEXT_DARK).grid(row=r, column=0, padx=6, pady=6, sticky="w")
            ctk.CTkLabel(res_scroll, text=res["category"], font=("Helvetica", 11),
                         text_color=ACCENT).grid(row=r, column=1, padx=6)
            ctk.CTkLabel(res_scroll, text=res["link"][:30]+"…", font=("Helvetica", 11),
                         text_color=TEXT_GRAY).grid(row=r, column=2, padx=6)
            ctk.CTkLabel(res_scroll, text=res.get("added_by", "admin"), font=("Helvetica", 11),
                         text_color=TEXT_MID).grid(row=r, column=3, padx=6)
            ctk.CTkButton(res_scroll, text="Delete", width=70, height=28,
                          fg_color=DANGER, hover_color="#C53030",
                          font=("Helvetica", 10, "bold"), corner_radius=6,
                          command=lambda rid=res["id"]: self._delete_resource(rid)).grid(row=r, column=4, padx=6, pady=4)

    def _add_resource(self):
        title = self.res_title.get().strip()
        link  = self.res_link.get().strip()
        cat   = self.res_cat.get()
        desc  = self.res_desc.get().strip()
        if not title or not link:
            messagebox.showerror("Error", "Title and Link are required.")
            return
        database_manager.add_resource(title, link, cat, desc, self.username)
        messagebox.showinfo("Added ✅", f"Resource '{title}' added successfully!")
        self.show_resources()

    def _delete_resource(self, rid):
        if messagebox.askyesno("Delete", "Delete this resource?"):
            database_manager.delete_resource(rid)
            self.show_resources()

    # ══════════════════ ANALYTICS ══════════════════

    def show_analytics(self):
        self._nav("Analytics", lambda: None)
        self._set_title("System Analytics")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="System Analytics 📊",
                     font=("Georgia", 22, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22, 4))

        stats = database_manager.get_admin_stats()

        # Full stats grid
        grid = ctk.CTkFrame(scroll, fg_color="transparent")
        grid.pack(fill="x", padx=24, pady=(0, 24))
        for i in range(3):
            grid.grid_columnconfigure(i, weight=1)

        all_cards = [
            ("🎓", stats["students"],   "Students",        ACCENT),
            ("🧠", stats["counselors"], "Counselors",      ACCENT2),
            ("💬", stats["ai_chats"],   "AI Chats Total",  ACCENT3),
            ("📊", stats["mood_logs"],  "Mood Entries",    WARNING),
            ("🤝", stats["sessions"],   "Human Sessions",  SUCCESS),
            ("😊", f"{stats['avg_mood']}/10", "Platform Avg Mood", TEAL),
        ]
        for i, (icon, val, label, color) in enumerate(all_cards):
            StatCard(grid, icon, val, label, color).grid(row=i//3, column=i%3, padx=6, pady=6, sticky="nsew")

        # Mood distribution
        ctk.CTkLabel(scroll, text="Mood Distribution",
                     font=("Georgia", 16, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(8, 10))
        chart_card = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=14,
                                   border_width=1, border_color=BORDER)
        chart_card.pack(fill="x", padx=24, pady=(0, 20))
        self._draw_mood_bars(chart_card)

    def _draw_mood_bars(self, parent):
        import sqlite3
        conn = database_manager.get_connection()
        c = conn.cursor()
        c.execute("SELECT mood, COUNT(*) as cnt FROM mood_logs GROUP BY mood ORDER BY mood")
        rows = c.fetchall()
        conn.close()

        if not rows:
            ctk.CTkLabel(parent, text="No mood data yet.",
                         text_color=TEXT_GRAY).pack(pady=20)
            return

        mood_counts = {r["mood"]: r["cnt"] for r in rows}
        max_count = max(mood_counts.values()) or 1

        bar_frame = ctk.CTkFrame(parent, fg_color="transparent")
        bar_frame.pack(padx=24, pady=20)

        for mood in range(1, 11):
            count = mood_counts.get(mood, 0)
            col = ctk.CTkFrame(bar_frame, fg_color="transparent")
            col.pack(side="left", padx=6)

            bar_h = max(4, int((count / max_count) * 100))
            color = SUCCESS if mood >= 7 else (WARNING if mood >= 4 else DANGER)

            # Visual bar using a colored frame
            bar_bg = ctk.CTkFrame(col, fg_color=BG_MAIN, width=36, height=100, corner_radius=4)
            bar_bg.pack()
            bar_bg.pack_propagate(False)
            # Inner bar
            bar_fill = ctk.CTkFrame(bar_bg, fg_color=color, width=36, height=bar_h, corner_radius=4)
            bar_fill.pack(side="bottom", fill="x")
            bar_fill.pack_propagate(False)

            ctk.CTkLabel(col, text=str(count), font=("Helvetica", 10),
                         text_color=TEXT_MID).pack(pady=2)
            ctk.CTkLabel(col, text=str(mood), font=("Helvetica", 10, "bold"),
                         text_color=TEXT_DARK).pack()

    # ══════════════════ ADD USER ══════════════════

    def show_add_user(self):
        self._nav("Add User", lambda: None)
        self._set_title("Add New User")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="Add New User",
                     font=("Georgia", 20, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22, 4))

        form = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=14,
                            border_width=1, border_color=BORDER)
        form.pack(fill="x", padx=24, pady=(0, 20), ipadx=10)

        fields = [("Full Name", "", False), ("Username", "", False),
                  ("Email", "", False), ("Password", "", True)]
        self.add_entries = {}
        for label, ph, is_pass in fields:
            ctk.CTkLabel(form, text=label, font=("Helvetica", 12, "bold"),
                         text_color=TEXT_DARK).pack(anchor="w", padx=24, pady=(18, 2))
            e = make_entry(form, f"Enter {label}", width=360, show="*" if is_pass else "")
            e.pack(anchor="w", padx=24)
            self.add_entries[label] = e

        ctk.CTkLabel(form, text="Role", font=("Helvetica", 12, "bold"),
                     text_color=TEXT_DARK).pack(anchor="w", padx=24, pady=(18, 2))
        self.role_combo = ctk.CTkComboBox(form, values=["Student", "Counselor", "Admin"],
                                           width=360, height=42, font=("Helvetica", 13))
        self.role_combo.set("Student")
        self.role_combo.pack(anchor="w", padx=24)

        ActionButton(form, "Create User", self._create_user, color=SUCCESS,
                     icon="➕", width=180, height=44).pack(anchor="w", padx=24, pady=(20, 24))

    def _create_user(self):
        name  = self.add_entries["Full Name"].get().strip()
        uname = self.add_entries["Username"].get().strip()
        email = self.add_entries["Email"].get().strip()
        pwd   = self.add_entries["Password"].get()
        role  = self.role_combo.get()

        if not all([name, uname, pwd]):
            messagebox.showerror("Error", "Name, Username, and Password are required.")
            return
        if len(pwd) < 6:
            messagebox.showerror("Error", "Password must be at least 6 characters.")
            return

        if database_manager.register_user(uname, pwd, role, name, email):
            messagebox.showinfo("Created! ✅", f"User '{name}' ({role}) created successfully!")
            self.show_users()
        else:
            messagebox.showerror("Error", f"Username '{uname}' already exists.")

    def _logout(self):
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            from ui.login_screen import LoginScreen
            self.withdraw()
            app = LoginScreen()
            app.mainloop()
            self.destroy()


def _hex_lighten(hex_color):
    """Return light version color for badge backgrounds"""
    light_map = {
        ACCENT:  "EBF4FF",
        ACCENT2: "E6FFFA",
        ACCENT3: "FAF5FF",
    }
    return light_map.get(hex_color, "F0F4F8")
