"""
EduMinds AI – Counselor Dashboard
Real-time chat with students (polling), mood overview, risk view, request management.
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


class CounselorDashboard(ctk.CTk):
    def __init__(self, username="counselor1"):
        super().__init__()
        self.username = username
        self.profile  = database_manager.get_profile(username) or {}
        self.active_chat_request = None
        self._poll_job = None

        display_name = self.profile.get("name", username)
        self.title(f"EduMinds AI  —  {display_name} (Counselor)")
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
        self._start_refresh()

    def _center_window(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    def _start_refresh(self):
        if self._poll_job:
            self.after_cancel(self._poll_job)
        self._poll_job = self.after(8000, self._auto_refresh)

    def _auto_refresh(self):
        try:
            if hasattr(self, 'pending_count_lbl'):
                count = len(database_manager.get_pending_requests())
                self.pending_count_lbl.configure(text=str(count))
            if self.active_chat_request and hasattr(self, 'human_chat_scroll'):
                self._refresh_chat_messages()
        except Exception:
            pass
        self._start_refresh()

    def _refresh_chat_messages(self):
        if not self.active_chat_request:
            return
        messages = database_manager.get_human_chat(self.active_chat_request["id"])
        current_count = getattr(self, '_last_msg_count', 0)
        if len(messages) > current_count:
            new_msgs = messages[current_count:]
            for msg in new_msgs:
                is_counselor = (msg["sender"] == self.username)
                if not is_counselor:  # Only add new messages from student
                    self._add_chat_msg(msg["message"], False,
                                        msg["sender"])
            self._last_msg_count = len(messages)

    # ══════════════════ LAYOUT ══════════════════

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=SIDEBAR_W, fg_color=NAVY, corner_radius=0)
        self.sidebar.grid(row=0, column=0, rowspan=3, sticky="nsew")
        self.sidebar.grid_propagate(False)

        logo = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo.pack(pady=(28,6), padx=20)
        ctk.CTkLabel(logo, text="🧠", font=("Segoe UI Emoji",38)).pack()
        ctk.CTkLabel(logo, text="EduMinds AI", font=("Segoe UI", 17, "bold"), text_color=WHITE).pack()
        ctk.CTkLabel(logo, text="Counselor Portal", font=("Segoe UI", 11), text_color="#607A9C").pack()

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BLUE_DARK).pack(fill="x", padx=20, pady=14)

        self.nav_btns = {}
        nav_items = [
            ("🏠","Dashboard",       self.show_dashboard),
            ("📋","Pending Requests",self.show_requests),
            ("💬","Active Chats",    self.show_active_chats),
            ("📊","Student Moods",   self.show_mood_overview),
            ("👤","My Profile",      self.show_profile),
        ]
        for icon, label, cmd in nav_items:
            btn = NavButton(self.sidebar, icon, label,
                            command=lambda l=label, c=cmd: self._nav(l,c))
            btn.pack(fill="x", padx=14, pady=2)
            self.nav_btns[label] = btn

        ctk.CTkFrame(self.sidebar, fg_color="transparent").pack(expand=True)
        ctk.CTkButton(self.sidebar, text="  🚪  Logout",
                      fg_color="transparent", text_color="#607A9C",
                      hover_color="#1A2C42", anchor="w",
                      font=("Segoe UI", 12), height=40,
                      command=self._logout).pack(fill="x", padx=14, pady=(0,16))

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
                                           font=("Segoe UI", 17, "bold"), text_color=TEXT_DARK)
        self.page_title_lbl.place(relx=0.02, rely=0.5, anchor="w")

        info = ctk.CTkFrame(self.topbar, fg_color="transparent")
        info.place(relx=0.98, rely=0.5, anchor="e")
        name = self.profile.get("name", self.username)
        ctk.CTkLabel(info, text=f"🧠 {name}", font=("Segoe UI", 13, "bold"),
                     text_color=TEXT_DARK).pack(side="left", padx=(0,8))
        ctk.CTkLabel(info, text="Counselor", font=("Segoe UI", 11),
                     text_color=ACCENT2).pack(side="left", padx=(0,8))

        pending = len(database_manager.get_pending_requests())
        self.pending_count_lbl = ctk.CTkLabel(info, text=str(pending),
                                               font=("Segoe UI", 11, "bold"), text_color=WHITE,
                                               fg_color=DANGER, corner_radius=12, width=24, height=24)
        if pending > 0:
            self.pending_count_lbl.pack(side="left", padx=(0,16))

    def _build_content(self):
        self.content = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

    def _set_title(self, t):
        self.page_title_lbl.configure(text=t)

    def _clear(self):
        self.active_chat_request = None
        for w in self.content.winfo_children():
            w.destroy()

    # ══════════════════ DASHBOARD ══════════════════

    def show_dashboard(self):
        self._nav("Dashboard", lambda: None)
        self._set_title("Counselor Dashboard")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        name = self.profile.get("name", self.username)
        ctk.CTkLabel(scroll, text=f"Welcome, {name}! 🧠",
                     font=("Segoe UI", 22, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22,2))
        ctk.CTkLabel(scroll, text="Here's your counseling activity overview.",
                     font=("Segoe UI", 13), text_color=TEXT_GRAY).pack(anchor="w", padx=28, pady=(0,18))

        pending = len(database_manager.get_pending_requests())
        active  = len(database_manager.get_counselor_requests(self.username))
        stats_row = ctk.CTkFrame(scroll, fg_color="transparent")
        stats_row.pack(fill="x", padx=24, pady=(0,20))
        for i in range(3):
            stats_row.grid_columnconfigure(i, weight=1)
        StatCard(stats_row, "📋", pending, "Pending Requests", DANGER).grid(row=0, column=0, padx=6, sticky="nsew")
        StatCard(stats_row, "💬", active,  "Active Sessions",  ACCENT2).grid(row=0, column=1, padx=6, sticky="nsew")
        StatCard(stats_row, "✅", active,  "Completed Today",  SUCCESS).grid(row=0, column=2, padx=6, sticky="nsew")

        ctk.CTkLabel(scroll, text="Pending Student Requests",
                     font=("Segoe UI", 16, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(8,10))

        requests = database_manager.get_pending_requests()
        if not requests:
            empty = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=14,
                                 border_width=1, border_color=BORDER)
            empty.pack(fill="x", padx=24)
            ctk.CTkLabel(empty, text="No pending requests at the moment. 🎉",
                         font=("Segoe UI", 14), text_color=TEXT_GRAY).pack(pady=30)
        else:
            for req in requests[:5]:
                self._request_row(scroll, req)

    def _request_row(self, parent, req):
        anon    = req.get("is_anonymous",0)
        student = "Anonymous 🎭" if anon else (req.get("full_name") or req.get("student_username",""))
        reason  = req.get("reason","") or "Not specified"

        row = ctk.CTkFrame(parent, fg_color=WHITE, corner_radius=14,
                           border_width=1, border_color=BORDER)
        row.pack(fill="x", padx=24, pady=4)

        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, padx=14, pady=12)
        ctk.CTkLabel(info, text=f"🎓 {student}", font=("Segoe UI", 13, "bold"),
                     text_color=TEXT_DARK).pack(anchor="w")
        r_text = f"Reason: {reason[:80]}…" if len(reason)>80 else f"Reason: {reason}"
        ctk.CTkLabel(info, text=r_text, font=("Segoe UI", 11),
                     text_color=TEXT_GRAY).pack(anchor="w")
        ctk.CTkLabel(info, text=f"⏰ {req.get('created_at','')[:16]}",
                     font=("Segoe UI", 10), text_color=TEXT_GRAY).pack(anchor="w")

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right", padx=14)
        ctk.CTkButton(btns, text="✅ Accept", width=90, height=34,
                      fg_color=SUCCESS, hover_color="#2F855A",
                      font=("Segoe UI", 12, "bold"), corner_radius=10,
                      command=lambda r=req: self._accept(r)).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="❌ Reject", width=90, height=34,
                      fg_color=DANGER, hover_color="#C53030",
                      font=("Segoe UI", 12, "bold"), corner_radius=10,
                      command=lambda r=req: self._reject(r)).pack(side="left", padx=4)

    def _accept(self, req):
        database_manager.accept_request(req["id"], self.username)
        messagebox.showinfo("Accepted ✅","Request accepted!\nGo to 'Active Chats' to begin.")
        self.show_dashboard()

    def _reject(self, req):
        if messagebox.askyesno("Reject Request","Reject this student request?"):
            database_manager.reject_request(req["id"])
            self.show_dashboard()

    # ══════════════════ PENDING REQUESTS ══════════════════

    def show_requests(self):
        self._nav("Pending Requests", lambda: None)
        self._set_title("Pending Student Requests")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        requests = database_manager.get_pending_requests()
        ctk.CTkLabel(scroll, text="Pending Requests",
                     font=("Segoe UI", 20, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22,4))
        ctk.CTkLabel(scroll, text=f"{len(requests)} student(s) waiting for support",
                     font=("Segoe UI", 13), text_color=TEXT_GRAY).pack(anchor="w", padx=28, pady=(0,16))

        if not requests:
            empty = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=14,
                                 border_width=1, border_color=BORDER)
            empty.pack(fill="x", padx=24)
            ctk.CTkLabel(empty, text="No pending requests. 🎉",
                         font=("Segoe UI", 14), text_color=TEXT_GRAY).pack(pady=40)
        else:
            for req in requests:
                self._request_row(scroll, req)

    # ══════════════════ ACTIVE CHATS (Real-time polling) ══════════════════

    def show_active_chats(self):
        self._nav("Active Chats", lambda: None)
        self._set_title("Active Chat Sessions")
        self._clear()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=0)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        sessions_panel = ctk.CTkFrame(main, fg_color=WHITE, corner_radius=14,
                                       border_width=1, border_color=BORDER, width=260)
        sessions_panel.grid(row=0, column=0, sticky="nsew", padx=(0,10))
        sessions_panel.grid_propagate(False)

        ctk.CTkLabel(sessions_panel, text="Active Sessions",
                     font=("Segoe UI", 13, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=14, pady=(14,8))
        Divider(sessions_panel).pack(fill="x", padx=10)

        sessions = database_manager.get_counselor_requests(self.username)

        sessions_scroll = ctk.CTkScrollableFrame(sessions_panel, fg_color="transparent")
        sessions_scroll.pack(fill="both", expand=True, padx=8, pady=8)

        if not sessions:
            ctk.CTkLabel(sessions_scroll, text="No active sessions.\nAccept requests first.",
                         font=("Segoe UI", 12), text_color=TEXT_GRAY).pack(pady=20)
        else:
            for req in sessions:
                anon = req.get("is_anonymous",0)
                name = "Anonymous 🎭" if anon else (req.get("full_name") or req.get("student_username",""))
                ctk.CTkButton(sessions_scroll, text=f"🎓 {name}",
                              fg_color=BG_MAIN, border_width=1, border_color=BORDER,
                              text_color=TEXT_DARK, font=("Segoe UI", 12),
                              anchor="w", height=44, corner_radius=10,
                              command=lambda r=req: self._open_chat(r, main)).pack(fill="x", pady=3)

        self.chat_area = ctk.CTkFrame(main, fg_color=WHITE, corner_radius=14,
                                       border_width=1, border_color=BORDER)
        self.chat_area.grid(row=0, column=1, sticky="nsew")

        ctk.CTkLabel(self.chat_area, text="Select a session to start chatting",
                     font=("Segoe UI", 14), text_color=TEXT_GRAY).place(relx=0.5, rely=0.5, anchor="center")

    def _open_chat(self, req, parent):
        for w in self.chat_area.winfo_children():
            w.destroy()
        self.chat_area.grid_columnconfigure(0, weight=1)
        self.chat_area.grid_rowconfigure(1, weight=1)
        self.active_chat_request = req
        self._last_msg_count = 0

        anon = req.get("is_anonymous",0)
        student_name = "Anonymous 🎭" if anon else (req.get("full_name") or req.get("student_username",""))

        # Header
        header = ctk.CTkFrame(self.chat_area, fg_color=NAVY, height=52, corner_radius=12)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=f"💬 {student_name}",
                     font=("Segoe UI", 14, "bold"), text_color=WHITE).pack(side="left", padx=14, pady=10)
        self.connect_lbl = ctk.CTkLabel(header, text="🟢 Connected",
                                         font=("Segoe UI", 11), text_color="#90EE90")
        self.connect_lbl.pack(side="right", padx=14)

        # Messages
        self.human_chat_scroll = ctk.CTkScrollableFrame(self.chat_area, fg_color="#F7FAFC", corner_radius=0)
        self.human_chat_scroll.pack(fill="both", expand=True)
        self.human_chat_scroll.grid_columnconfigure(0, weight=1)

        messages = database_manager.get_human_chat(req["id"])
        for msg in messages:
            is_counselor = (msg["sender"] == self.username)
            self._add_chat_msg(msg["message"], is_counselor,
                                "You" if is_counselor else student_name,
                                msg.get("timestamp","")[:16])
        self._last_msg_count = len(messages)

        # Status row
        status_bar = ctk.CTkFrame(self.chat_area, fg_color="transparent", height=24)
        status_bar.pack(fill="x", padx=12)
        self.typing_lbl = ctk.CTkLabel(status_bar, text="",
                                        font=("Helvetica",10,"italic"), text_color=TEXT_GRAY)
        self.typing_lbl.pack(anchor="w")

        # Input
        input_bar = ctk.CTkFrame(self.chat_area, fg_color=WHITE, height=60,
                                  border_width=1, border_color=BORDER)
        input_bar.pack(fill="x")
        input_bar.pack_propagate(False)
        input_bar.grid_columnconfigure(0, weight=1)

        self.human_entry = ctk.CTkEntry(input_bar, placeholder_text="Type your message…",
                                         font=("Segoe UI", 13), corner_radius=10,
                                         border_width=0, fg_color="transparent", height=44)
        self.human_entry.grid(row=0, column=0, padx=14, pady=8, sticky="ew")
        self.human_entry.bind("<Return>", lambda e: self._send_human(req["id"]))

        ctk.CTkButton(input_bar, text="Send", width=80, height=40,
                      fg_color=ACCENT2, hover_color="#2C9A92",
                      font=("Segoe UI", 13, "bold"), corner_radius=10,
                      command=lambda: self._send_human(req["id"])).grid(row=0, column=1, padx=(0,14), pady=8)

        # Start polling for this chat
        self._start_chat_poll(req["id"], student_name)

    def _start_chat_poll(self, request_id, student_name):
        """Poll for new messages every 2 seconds."""
        def poll():
            try:
                if not self.active_chat_request or self.active_chat_request.get("id") != request_id:
                    return
                messages = database_manager.get_human_chat(request_id)
                current = getattr(self, '_last_msg_count', 0)
                if len(messages) > current:
                    new = messages[current:]
                    for msg in new:
                        if msg["sender"] != self.username:
                            self.after(0, lambda m=msg: self._add_chat_msg(
                                m["message"], False, student_name, m.get("timestamp","")[:16]))
                    self._last_msg_count = len(messages)
            except Exception:
                pass
            # Schedule next poll
            if self.active_chat_request and self.active_chat_request.get("id") == request_id:
                self.after(2000, lambda: self._start_chat_poll(request_id, student_name))

        self.after(2000, poll)

    def _add_chat_msg(self, text, is_counselor, sender="", timestamp=""):
        frame = self.human_chat_scroll
        color = ACCENT2 if is_counselor else "#EBF4FF"
        tc    = WHITE   if is_counselor else TEXT_DARK
        side  = "e"     if is_counselor else "w"

        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack(fill="x", pady=3)

        if sender:
            name_row = ctk.CTkFrame(row, fg_color="transparent")
            name_row.pack(anchor=side, padx=12)
            ctk.CTkLabel(name_row, text=sender,
                         font=("Segoe UI", 10, "bold"),
                         text_color=ACCENT2 if is_counselor else TEXT_GRAY).pack(side="left")
            if timestamp:
                ctk.CTkLabel(name_row, text=f"  {timestamp}",
                             font=("Segoe UI", 9), text_color=TEXT_GRAY).pack(side="left")

        bubble = ctk.CTkFrame(row, fg_color=color, corner_radius=14)
        bubble.pack(anchor=side, padx=12)
        ctk.CTkLabel(bubble, text=text, font=("Segoe UI", 13),
                     text_color=tc, wraplength=380, justify="left").pack(padx=14, pady=10)
        # Scroll to bottom after widget renders
        self.after(50, lambda: frame._parent_canvas.yview_moveto(1.0))

    def _send_human(self, request_id):
        text = self.human_entry.get().strip()
        if not text:
            return
        self.human_entry.delete(0,"end")
        database_manager.send_human_chat(request_id, self.username, text)
        self._add_chat_msg(text, is_counselor=True, sender="You")
        self._last_msg_count = getattr(self, '_last_msg_count', 0) + 1

    # ══════════════════ MOOD OVERVIEW ══════════════════

    def show_mood_overview(self):
        self._nav("Student Moods", lambda: None)
        self._set_title("Student Mood Overview")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="Student Mood Overview",
                     font=("Segoe UI", 20, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22,4))
        ctk.CTkLabel(scroll, text="Mood data from your active student sessions.",
                     font=("Segoe UI", 13), text_color=TEXT_GRAY).pack(anchor="w", padx=28, pady=(0,16))

        sessions = database_manager.get_counselor_requests(self.username)
        if not sessions:
            ctk.CTkLabel(scroll, text="No active sessions. Accept requests to see mood data.",
                         font=("Segoe UI", 14), text_color=TEXT_GRAY).pack(pady=40)
            return

        for req in sessions:
            anon    = req.get("is_anonymous",0)
            student = req.get("student_username","")
            name    = "Anonymous 🎭" if anon else (req.get("full_name") or student)

            card = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=14,
                                 border_width=1, border_color=BORDER)
            card.pack(fill="x", padx=24, pady=8)

            # Header: name + risk badge on same row
            hdr = ctk.CTkFrame(card, fg_color="transparent")
            hdr.pack(fill="x", padx=16, pady=(14,4))
            ctk.CTkLabel(hdr, text=f"🎓 {name}", font=("Segoe UI", 13, "bold"),
                         text_color=TEXT_DARK).pack(side="left")
            if not anon and RISK_AVAILABLE:
                risk = risk_engine.compute_risk_score(student)
                r_col = {"HIGH": DANGER, "MEDIUM": WARNING, "LOW": SUCCESS}.get(risk["level"], TEXT_GRAY)
                ctk.CTkLabel(hdr, text=risk["badge"],
                             font=("Segoe UI", 10, "bold"), text_color=WHITE,
                             fg_color=r_col, corner_radius=6,
                             width=90, height=24).pack(side="left", padx=10)

            if not anon:
                mood_history = database_manager.get_mood_history(student, 7)
                if mood_history:
                    row = ctk.CTkFrame(card, fg_color="transparent")
                    row.pack(fill="x", padx=16, pady=(0,8))
                    for entry in mood_history[-5:]:
                        m = entry["mood"]
                        c = SUCCESS if m>=7 else (WARNING if m>=4 else DANGER)
                        chip = ctk.CTkFrame(row, fg_color=c, corner_radius=10, width=46, height=46)
                        chip.pack(side="left", padx=4)
                        chip.pack_propagate(False)
                        ctk.CTkLabel(chip, text=str(m), font=("Segoe UI", 14, "bold"),
                                     text_color=WHITE).place(relx=0.5, rely=0.5, anchor="center")
                    moods = [e["mood"] for e in mood_history]
                    avg = sum(moods)/len(moods)
                    ctk.CTkLabel(card, text=f"7-day average: {avg:.1f}/10",
                                 font=("Segoe UI", 11), text_color=TEXT_GRAY).pack(anchor="w", padx=16, pady=(4,4))
                else:
                    ctk.CTkLabel(card, text="No mood data logged.",
                                 font=("Segoe UI", 12), text_color=TEXT_GRAY).pack(anchor="w", padx=16, pady=(0,8))
                if RISK_AVAILABLE:
                    ctk.CTkLabel(card, text=risk["advice"],
                                 font=("Helvetica",11,"italic"), text_color=TEXT_GRAY,
                                 wraplength=680, justify="left").pack(anchor="w", padx=16, pady=(0,14))
            else:
                ctk.CTkLabel(card, text="Mood data hidden (anonymous mode).",
                             font=("Segoe UI", 12), text_color=TEXT_GRAY).pack(anchor="w", padx=16, pady=(0,14))

    # ══════════════════ PROFILE ══════════════════

    def show_profile(self):
        self._nav("My Profile", lambda: None)
        self._set_title("My Profile")
        self._clear()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="Counselor Profile",
                     font=("Segoe UI", 20, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=28, pady=(22,4))

        form = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=14,
                            border_width=1, border_color=BORDER)
        form.pack(fill="x", padx=24, pady=(0,20))

        p = self.profile
        fields = [("Full Name", p.get("name","")), ("Email", p.get("email","")),
                  ("Specialization", p.get("skill","")), ("Bio", p.get("bio",""))]
        self.pf_entries = {}
        for label, val in fields:
            ctk.CTkLabel(form, text=label, font=("Segoe UI", 12, "bold"),
                         text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(16,2))
            e = make_entry(form, f"Enter {label}", width=400)
            e.insert(0, val)
            e.pack(anchor="w", padx=20)
            self.pf_entries[label] = e

        ActionButton(form, "Save Profile", self._save_profile, color=SUCCESS,
                     icon="✅", width=180, height=42).pack(padx=20, pady=(16,20))

    def _save_profile(self):
        name = self.pf_entries["Full Name"].get().strip()
        email= self.pf_entries["Email"].get().strip()
        spec = self.pf_entries["Specialization"].get().strip()
        bio  = self.pf_entries["Bio"].get().strip()
        database_manager.update_profile(self.username, name, spec, 5, bio, email)
        messagebox.showinfo("Saved! ✅","Profile updated successfully.")

    def _logout(self):
        if messagebox.askyesno("Logout","Are you sure you want to logout?"):
            if self._poll_job:
                self.after_cancel(self._poll_job)
            from ui.login_screen import LoginScreen
            self.withdraw()
            app = LoginScreen()
            app.mainloop()
            self.destroy()
