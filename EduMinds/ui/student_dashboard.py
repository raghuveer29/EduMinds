"""
EduMinds AI – Enhanced Modern Student Dashboard
Upgraded with modern design, better visual hierarchy, and improved UX
"""
import customtkinter as ctk
import threading
import webbrowser
import datetime
from tkinter import messagebox
from controllers.student_controller import StudentController

from ui.ui_theme import *


def _darken(color, factor=0.8):
    """
    Darken a hex color for hover effect
    """
    color = color.lstrip('#')
    r = int(color[0:2], 16)
    g = int(color[2:4], 16)
    b = int(color[4:6], 16)

    r = int(r * factor)
    g = int(g * factor)
    b = int(b * factor)

    return f'#{r:02x}{g:02x}{b:02x}'

GEMINI_API_KEY = ""
OPENAI_API_KEY = ""


class StudentDashboard(ctk.CTk):
    def __init__(self, username="student1"):
        super().__init__()
        self.username = username
        self.controller = StudentController(self.username)
        self.profile = self.controller.get_profile(username) or {}
        self.save_chat_history = True
        self.anonymous_mode = False
        self.camera_on = False
        self.camera_stop = {"stop": False}
        self.camera_thread = None
        self.ai_chat_history = []
        self.mentor_chat_history = []
        self.active_btn = None
        self.human_request_id = None
        self._poll_job = None

        display_name = self.profile.get("name", username)
        self.title(f"EduMinds AI  —  {display_name}")
        self.geometry("1400x850")
        self.minsize(1200, 700)
        self.configure(fg_color=BG_MAIN)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_sidebar()
        self._build_topbar()
        self._build_content_area()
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

        # Logo section with modern styling
        logo = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo.pack(pady=(24, 8), padx=16)
        
        logo_icon = ctk.CTkFrame(logo, fg_color=ACCENT, corner_radius=10, width=48, height=48)
        logo_icon.pack(pady=(0, 8))
        logo_icon.pack_propagate(False)
        ctk.CTkLabel(logo_icon, text="🎓", font=("Segoe UI Emoji", 28), text_color=WHITE).place(relx=0.5, rely=0.5, anchor="center")
        
        ctk.CTkLabel(logo, text="EduMinds AI", font=("Segoe UI", 18, "bold"), text_color=WHITE).pack()
        ctk.CTkLabel(logo, text="Student Portal", font=("Segoe UI", 10), text_color=TEXT_LIGHT).pack()

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BLUE_DARK).pack(fill="x", padx=16, pady=14)

        # Navigation buttons
        self.nav_btns = {}
        nav_items = [
            ("🏠", "Dashboard", self.show_dashboard),
            ("💬", "AI Counselor", self.show_ai_counselor),
            ("🎯", "AI Mentor", self.show_ai_mentor),
            ("📊", "Wellness", self.show_wellness),
            ("📚", "Study Hub", self.show_study_hub),
            ("🔍", "Find Mentor", self.show_mentors),
            ("👤", "My Profile", self.show_profile),
        ]
        for icon, label, cmd in nav_items:
            btn = NavButton(self.sidebar, icon, label, command=lambda l=label, c=cmd: self._nav(l, c))
            btn.pack(fill="x", padx=12, pady=3)
            self.nav_btns[label] = btn

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BLUE_DARK).pack(fill="x", padx=16, pady=12)

        # Emergency button
        ctk.CTkButton(
            self.sidebar, text="  🆘  Talk to Counselor",
            fg_color=DANGER, hover_color=DANGER_LIGHT,
            font=("Segoe UI", 12, "bold"), height=44, corner_radius=10,
            command=self._talk_now
        ).pack(fill="x", padx=12, pady=4)

        # Logout button
        ctk.CTkButton(
            self.sidebar, text="  🚪  Logout",
            fg_color="transparent", hover_color=BLUE_DARK,
            text_color=TEXT_LIGHT, font=("Segoe UI", 12), height=40, corner_radius=10,
            command=self._logout
        ).pack(fill="x", padx=12, pady=(4, 16))

    def _nav(self, label, cmd):
        for btn in self.nav_btns.values():
            btn.set_active(False)
        self.nav_btns[label].set_active(True)
        cmd()

    def _build_topbar(self):
        self.topbar = ctk.CTkFrame(
            self, height=TOPBAR_H, fg_color=WHITE,
            corner_radius=0, border_width=1, border_color=BORDER
        )
        self.topbar.grid(row=0, column=1, sticky="ew")
        self.topbar.grid_propagate(False)

        self.page_title_lbl = ctk.CTkLabel(
            self.topbar, text="Dashboard",
            font=("Segoe UI", 19, "bold"), text_color=TEXT_DARK
        )
        self.page_title_lbl.place(relx=0.02, rely=0.5, anchor="w")

        # User info
        info = ctk.CTkFrame(self.topbar, fg_color="transparent")
        info.place(relx=0.98, rely=0.5, anchor="e")
        name = self.profile.get("name", self.username)
        ctk.CTkLabel(info, text=f"🎓 {name}", font=("Segoe UI", 12, "bold"), text_color=TEXT_DARK).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(info, text="Student", font=("Segoe UI", 11), text_color=ACCENT).pack(side="left", padx=(0, 16))

    def _build_content_area(self):
        self.content = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

    def _set_title(self, title):
        self.page_title_lbl.configure(text=title)

    def _clear_content(self):
        if self._poll_job:
            self.after_cancel(self._poll_job)
            self._poll_job = None
        for w in self.content.winfo_children():
            w.destroy()

    # ══════════════════ DASHBOARD ══════════════════

    def show_dashboard(self):
        self._nav("Dashboard", lambda: None)
        self._set_title("Dashboard")
        self._clear_content()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        name = self.profile.get("name", self.username)
        hour = datetime.datetime.now().hour
        greeting = "Good morning" if hour < 12 else ("Good afternoon" if hour < 17 else "Good evening")

        # Header
        ctk.CTkLabel(
            scroll, text=f"{greeting}, {name}! 👋",
            font=("Segoe UI", 24, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", padx=28, pady=(24, 2))
        
        ctk.CTkLabel(
            scroll, text="Here's your wellness and study summary.",
            font=("Segoe UI", 13), text_color=TEXT_GRAY
        ).pack(anchor="w", padx=28, pady=(0, 20))

        # Stats
        stats = self.controller.get_user_stats(self.username)
        mood_h = self.controller.get_mood_history(self.username, 1)
        last_mood = mood_h[-1]["mood"] if mood_h else 5

        stats_row = ctk.CTkFrame(scroll, fg_color="transparent")
        stats_row.pack(fill="x", padx=24, pady=(0, 24))
        for col in range(4):
            stats_row.grid_columnconfigure(col, weight=1)

        card_data = [
            ("💬", stats["ai_chats"], "AI Chats", ACCENT, "Total conversations"),
            ("📊", stats["mood_logs"], "Mood Logs", ACCENT2, "Total entries"),
            ("😊", f"{last_mood}/10", "Last Mood", SUCCESS if last_mood >= 6 else (WARNING if last_mood >= 4 else DANGER), "Latest score"),
            ("⭐", f"{stats['avg_mood']}/10", "Avg Mood", ACCENT3, "Overall average"),
        ]
        for i, (icon, val, label, color, subtitle) in enumerate(card_data):
            StatCard(stats_row, icon, val, label, color, subtitle).grid(row=0, column=i, padx=6, sticky="nsew")

        # AI Insight Card
        SectionHeader(scroll, "AI Mood Insight").pack(anchor="w", padx=28, pady=(16, 8))
        insight_card = ModernCard(scroll)
        insight_card.pack(fill="x", padx=24, pady=(0, 20))
        mood_logs = self.controller.get_mood_history(self.username, 7)
        insight_text = self.controller.analyze_mood_trend(mood_logs)
        ctk.CTkLabel(
            insight_card, text=insight_text, font=("Segoe UI", 13),
            text_color=TEXT_DARK, wraplength=700, justify="left"
        ).pack(anchor="w", padx=20, pady=16)

        # Quick Actions
        SectionHeader(scroll, "Quick Actions").pack(anchor="w", padx=28, pady=(16, 8))
        actions_row = ctk.CTkFrame(scroll, fg_color="transparent")
        actions_row.pack(fill="x", padx=24, pady=(0, 24))
        quick_actions = [
            ("💬 AI Counselor", self.show_ai_counselor, ACCENT),
            ("🎯 AI Mentor", self.show_ai_mentor, ACCENT2),
            ("📊 Log Mood", self.show_wellness, WARNING),
            ("📚 Study Hub", self.show_study_hub, ACCENT3),
        ]
        for i, (label, cmd, color) in enumerate(quick_actions):
            ctk.CTkButton(
                actions_row, text=label, fg_color=color,
                hover_color=_darken(color),
                font=("Segoe UI", 13, "bold"), height=54, corner_radius=12,
                command=lambda c=cmd: self._nav_action(c)
            ).grid(row=0, column=i, padx=6, sticky="ew")
            actions_row.grid_columnconfigure(i, weight=1)

        # Mood Chart
        SectionHeader(scroll, "Recent Mood (7 Days)").pack(anchor="w", padx=28, pady=(16, 8))
        mood_card = ModernCard(scroll)
        mood_card.pack(fill="x", padx=24, pady=(0, 24))
        self._draw_mood_mini(mood_card)

    def _nav_action(self, cmd):
        for btn in self.nav_btns.values():
            btn.set_active(False)
        cmd()

    def _draw_mood_mini(self, parent):
        history = self.controller.get_mood_history(self.username, 7)
        if not history:
            ctk.CTkLabel(
                parent, text="No mood data yet. Log your first mood in Wellness!",
                font=("Segoe UI", 13), text_color=TEXT_GRAY
            ).pack(pady=24)
            return
        try:
            import tkinter as tk
            canvas = tk.Canvas(parent, height=100, bg=WHITE, bd=0, highlightthickness=0)
            canvas.pack(fill="x", padx=20, pady=16)
            canvas.update_idletasks()
            w = canvas.winfo_width() or 600
            h = 80
            n = len(history)
            xs = [int(30 + i * (w - 60) / max(n - 1, 1)) for i in range(n)]
            ys = [int(h - (e["mood"] / 10) * (h - 10)) for e in history]
            for i in range(len(xs) - 1):
                canvas.create_line(xs[i], ys[i], xs[i + 1], ys[i + 1], fill=ACCENT, width=2)
            for x, y, e in zip(xs, ys, history):
                canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=ACCENT, outline=WHITE, width=2)
                canvas.create_text(x, y - 14, text=str(e["mood"]), fill=TEXT_MID, font=("Segoe UI", 9))
        except Exception:
            ctk.CTkLabel(parent, text="Chart unavailable", text_color=TEXT_GRAY).pack(pady=20)

    # ══════════════════ AI COUNSELOR ══════════════════

    def show_ai_counselor(self):
        self._nav("AI Counselor", lambda: None)
        self._set_title("AI Counselor — Mental Health Support")
        self._clear_content()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        # Options bar
        opts = ModernCard(main)
        opts.configure(height=56)
        opts.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        opts.grid_propagate(False)

        self.anon_var = ctk.BooleanVar(value=self.anonymous_mode)
        self.nosave_var = ctk.BooleanVar(value=not self.save_chat_history)

        ctk.CTkLabel(opts, text="Privacy:", font=("Segoe UI", 12, "bold"), text_color=TEXT_MID).pack(side="left", padx=16)
        ctk.CTkCheckBox(opts, text="Anonymous Mode", variable=self.anon_var, font=("Segoe UI", 12), text_color=TEXT_MID, command=self._toggle_anon).pack(side="left", padx=8)
        ctk.CTkCheckBox(opts, text="Don't Save Chat", variable=self.nosave_var, font=("Segoe UI", 12), text_color=TEXT_MID, command=self._toggle_save).pack(side="left", padx=8)

        self.emotion_badge = StatusBadge(opts, "🔍 Emotion: —", "info")
        self.emotion_badge.pack(side="left", padx=12)

        self.camera_btn = ctk.CTkButton(
            opts, text="📷 Camera OFF", width=110, height=32,
            fg_color=TEXT_MID, hover_color=TEXT_DARK,
            font=("Segoe UI", 12), corner_radius=8,
            command=self.toggle_camera
        )
        self.camera_btn.pack(side="left", padx=8)

        ctk.CTkButton(
            opts, text="🗑 Clear", width=90, height=36,
            fg_color=DANGER, hover_color=DANGER_LIGHT,
            font=("Segoe UI", 11), corner_radius=8,
            command=self._clear_counselor_chat
        ).pack(side="right", padx=16)

        # Chat area
        chat_row = ctk.CTkFrame(main, fg_color="transparent")
        chat_row.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        chat_row.grid_columnconfigure(0, weight=1)
        chat_row.grid_rowconfigure(0, weight=1)

        self.counsel_chat_frame = ctk.CTkScrollableFrame(
            chat_row, fg_color=WHITE,
            corner_radius=14,
            border_width=1, border_color=BORDER
        )
        self.counsel_chat_frame.grid(row=0, column=0, sticky="nsew")
        self.counsel_chat_frame.grid_columnconfigure(0, weight=1)
        self._append_hc_system("Waiting for counselor to accept your request...")

        self._add_counsel_bubble(
            "Hello! I'm your AI mental health counselor. 💙\n\n"
            "This is a safe, confidential space. I use emotion detection to understand how you're feeling "
            "and tailor my responses accordingly.\n\n"
            "What's on your mind today?",
            is_user=False, sender="AI Counselor"
        )

        if self.save_chat_history:
            for msg in self.controller.get_ai_chat_history(self.username, "counselor"):
                self._add_counsel_bubble(
                    msg["message"], is_user=(msg["role"] == "user"),
                    sender="AI Counselor" if msg["role"] != "user" else ""
                )

        # Input bar
        input_bar = ModernCard(main)
        input_bar.configure(height=64)
        input_bar.grid(row=2, column=0, sticky="ew")
        input_bar.grid_propagate(False)
        input_bar.grid_columnconfigure(0, weight=1)

        self.counsel_entry = ctk.CTkEntry(
            input_bar, placeholder_text="Share what's on your mind…",
            font=("Segoe UI", 13), corner_radius=10,
            border_width=0, fg_color="transparent", height=44
        )
        self.counsel_entry.grid(row=0, column=0, padx=(14, 6), pady=10, sticky="ew")
        self.counsel_entry.bind("<Return>", lambda e: self._send_counsel())

        ctk.CTkButton(
            input_bar, text="Send 💬", width=100, height=42,
            fg_color=ACCENT, hover_color=_darken(ACCENT),
            font=("Segoe UI", 13, "bold"), corner_radius=10,
            command=self._send_counsel
        ).grid(row=0, column=1, padx=(0, 14), pady=10)

    def _add_counsel_bubble(self, text, is_user=True, sender="", emotion_label=""):
        frame = self.counsel_chat_frame
        color = ACCENT if is_user else BG_SECONDARY
        tc = WHITE if is_user else TEXT_DARK
        side = "e" if is_user else "w"

        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack(fill="x", pady=4)

        if not is_user and sender:
            name_row = ctk.CTkFrame(row, fg_color="transparent")
            name_row.pack(anchor="w", padx=12)
            ctk.CTkLabel(name_row, text=sender, font=("Segoe UI", 10, "bold"), text_color=ACCENT2).pack(side="left")

        bubble = ctk.CTkFrame(row, fg_color=color, corner_radius=16)
        bubble.pack(anchor=side, padx=12)
        ctk.CTkLabel(bubble, text=text, font=("Segoe UI", 13), text_color=tc, wraplength=430, justify="left").pack(padx=14, pady=10)
        frame._parent_canvas.yview_moveto(1.0)

    def _append_ai_system_message(self, text):
        try:
            frame = ctk.CTkFrame(self.counsel_chat_frame, fg_color="transparent")
            frame.pack(fill="x", pady=6)
            ctk.CTkLabel(
                frame, text=f"— {text} —",
                font=("Segoe UI", 11, "italic"), text_color=TEXT_GRAY
            ).pack()
            self.counsel_chat_frame._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _send_counsel(self):
        text = self.counsel_entry.get().strip()
        if not text:
            return
        self.counsel_entry.delete(0, "end")

        self._add_counsel_bubble(text, is_user=True)
        if self.save_chat_history:
            self.controller.save_ai_chat(self.username, "user", text, "counselor", True)
        self.ai_chat_history.append({"role": "user", "message": text})

        typing = ctk.CTkFrame(self.counsel_chat_frame, fg_color="transparent")
        typing.pack(fill="x", pady=3)
        ctk.CTkLabel(typing, text="AI Counselor is listening…", font=("Segoe UI", 11, "italic"), text_color=TEXT_GRAY).pack(anchor="w", padx=12)
        self.counsel_chat_frame._parent_canvas.yview_moveto(1.0)

        def respond():
            emotion = "neutral"

            if self.camera_on:
                try:
                    from ai.vision.camera_emotion import get_current_emotion
                    emotion = get_current_emotion()
                except:
                    emotion = "neutral"
            
            self.after(0, lambda e=emotion: self._append_ai_system_message(f"Detected Emotion: {e.capitalize()}"))

            reply = ai_engine.get_counselor_response(text, emotion)
            
            self.ai_chat_history.append({"role": "assistant", "message": reply})
            if self.save_chat_history:
                self.controller.save_ai_chat(self.username, "assistant", reply, "counselor", True)
            
            EMOTION_EMOJIS = {"sadness": "😢", "anxiety": "😰", "anger": "😤", "joy": "😊", "fear": "😨", "disgust": "😒", "surprise": "😲", "neutral": "😐", "crisis": "🆘"}
            badge_text = f"{EMOTION_EMOJIS.get(emotion, '🔍')} {emotion.capitalize()}"
            self.after(0, lambda: (
                typing.destroy(),
                self.emotion_badge.set_text(badge_text),
                self._add_counsel_bubble(reply, is_user=False, sender="AI Counselor", emotion_label=emotion),
                self._check_human_suggestion(emotion)
            ))

        threading.Thread(target=respond, daemon=True).start()

    def _check_human_suggestion(self, emotion):
        if emotion in ("sadness", "anxiety", "crisis", "fear") and len(self.ai_chat_history) > 4:
            self._add_counsel_bubble(
                "💙 I notice this has been weighing on you. Would you like to talk with a human counselor? "
                "Click '🆘 Talk to Counselor' in the sidebar for real-time support.",
                is_user=False, sender="AI Counselor"
            )

    def _toggle_anon(self):
        self.anonymous_mode = self.anon_var.get()

    def _toggle_save(self):
        self.save_chat_history = not self.nosave_var.get()

    def toggle_camera(self):
        self.camera_on = not self.camera_on

        if self.camera_on:
            self.camera_btn.configure(text="📷 Camera ON")

            if self.camera_thread and self.camera_thread.is_alive():
                return  # already running

            self.camera_stop["stop"] = False

            from ai.vision.camera_emotion import start_camera_preview
            import threading

            self.camera_thread = threading.Thread(
                target=start_camera_preview,
                args=(self.camera_stop,),
                daemon=True
            )
            self.camera_thread.start()

        else:
            self.camera_btn.configure(text="📷 Camera OFF")
            self.camera_stop["stop"] = True

    def _clear_counselor_chat(self):
        if messagebox.askyesno("Clear Chat", "Clear all AI counselor chat history?"):
            self.controller.clear_ai_chat_history(self.username, "counselor")
            self.ai_chat_history = []
            self.show_ai_counselor()

    # ══════════════════ AI MENTOR ══════════════════

    def show_ai_mentor(self):
        self._nav("AI Mentor", lambda: None)
        self._set_title("AI Academic Mentor")
        self._clear_content()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(0, weight=1)

        self.mentor_chat_frame = ctk.CTkScrollableFrame(
            main, fg_color=WHITE,
            corner_radius=14,
            border_width=1, border_color=BORDER
        )
        self.mentor_chat_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        self.mentor_chat_frame.grid_columnconfigure(0, weight=1)

        self._add_mentor_bubble(
            "Hello! 🎓 I'm your AI Academic Mentor.\n\n"
            "I use RAG (Retrieval-Augmented Generation) — I search my knowledge base first, "
            "then generate a tailored response.\n\n"
            "Ask me anything — Python, DSA, Math, Web Dev, ML, Databases, and more!",
            is_user=False
        )

        for msg in self.controller.get_ai_chat_history(self.username, "mentor"):
            self._add_mentor_bubble(msg["message"], is_user=(msg["role"] == "user"))

        # Suggestions
        suggestions = ["Explain recursion", "Sort algorithms", "What is a linked list?", "Python OOP basics", "How to learn ML?"]
        sug_frame = ctk.CTkFrame(main, fg_color="transparent")
        sug_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkLabel(sug_frame, text="Quick asks:", font=("Segoe UI", 11), text_color=TEXT_GRAY).pack(side="left", padx=4)
        for s in suggestions:
            ctk.CTkButton(
                sug_frame, text=s, width=130, height=30, fg_color=BG_MAIN,
                border_width=1, border_color=BORDER,
                text_color=TEXT_MID, font=("Segoe UI", 11), corner_radius=14,
                hover_color=BORDER,
                command=lambda t=s: self._quick_mentor(t)
            ).pack(side="left", padx=3)

        self.rag_status = ctk.CTkLabel(main, text="", font=("Segoe UI", 10, "italic"), text_color=ACCENT2)
        self.rag_status.grid(row=2, column=0, sticky="w", padx=8, pady=(0, 4))

        input_bar = ModernCard(main)
        input_bar.configure(height=64)
        input_bar.grid(row=3, column=0, sticky="ew")
        input_bar.grid_propagate(False)
        input_bar.grid_columnconfigure(0, weight=1)

        self.mentor_entry = ctk.CTkEntry(
            input_bar, placeholder_text="Ask your academic question…",
            font=("Segoe UI", 13), corner_radius=10,
            border_width=0, fg_color="transparent", height=44
        )
        self.mentor_entry.grid(row=0, column=0, padx=(14, 6), pady=10, sticky="ew")
        self.mentor_entry.bind("<Return>", lambda e: self._send_mentor())

        ctk.CTkButton(
            input_bar, text="Ask 🎯", width=100, height=42,
            fg_color=ACCENT2, hover_color=_darken(ACCENT2),
            font=("Segoe UI", 13, "bold"), corner_radius=10,
            command=self._send_mentor
        ).grid(row=0, column=1, padx=(0, 14), pady=10)

    def _add_mentor_bubble(self, text, is_user=True):
        frame = self.mentor_chat_frame
        color = ACCENT2 if is_user else BG_SECONDARY
        tc = WHITE if is_user else TEXT_DARK
        side = "e" if is_user else "w"
        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack(fill="x", pady=4)
        if not is_user:
            ctk.CTkLabel(row, text="AI Mentor", font=("Segoe UI", 10, "bold"), text_color=ACCENT2).pack(anchor="w", padx=12)
        bubble = ctk.CTkFrame(row, fg_color=color, corner_radius=16)
        bubble.pack(anchor=side, padx=12)
        ctk.CTkLabel(bubble, text=text, font=("Segoe UI", 13), text_color=tc, wraplength=460, justify="left").pack(padx=14, pady=10)
        frame._parent_canvas.yview_moveto(1.0)

    def _send_mentor(self):
        text = self.mentor_entry.get().strip()
        if not text:
            return
        self.mentor_entry.delete(0, "end")
        self._quick_mentor(text)

    def _quick_mentor(self, text):
        self._add_mentor_bubble(text, is_user=True)
        self.controller.save_ai_chat(self.username, "user", text, "mentor", True)
        self.mentor_chat_history.append({"role": "user", "message": text})

        typing = ctk.CTkFrame(self.mentor_chat_frame, fg_color="transparent")
        typing.pack(fill="x", pady=3)
        ctk.CTkLabel(typing, text="AI Mentor is searching knowledge base…", font=("Segoe UI", 11, "italic"), text_color=TEXT_GRAY).pack(anchor="w", padx=12)
        self.mentor_chat_frame._parent_canvas.yview_moveto(1.0)

        def respond():
            rag_hit = ai_engine.rag_retrieve(text, domain="mentor")
            reply = ai_engine.get_mentor_response(text, self.mentor_chat_history, GEMINI_API_KEY, OPENAI_API_KEY)
            self.mentor_chat_history.append({"role": "assistant", "message": reply})
            self.controller.save_ai_chat(self.username, "assistant", reply, "mentor", True)
            rag_msg = "✅ RAG: Found relevant entry in knowledge base" if rag_hit else "🔍 RAG: Generating from AI model"
            self.after(0, lambda: (
                typing.destroy(),
                self.rag_status.configure(text=rag_msg) if hasattr(self, 'rag_status') else None,
                self._add_mentor_bubble(reply, is_user=False)
            ))

        threading.Thread(target=respond, daemon=True).start()

    # ══════════════════ WELLNESS ══════════════════

    def show_wellness(self):
        self._nav("Wellness", lambda: None)
        self._set_title("Wellness Tracker")
        self._clear_content()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        SectionHeader(scroll, "How are you feeling today?").pack(anchor="w", padx=28, pady=(22, 4))
        SectionSubtitle(scroll, "Track your mood regularly. AI analyzes your emotional patterns using NLP.").pack(anchor="w", padx=28, pady=(0, 20))

        logger = ModernCard(scroll)
        logger.pack(fill="x", padx=24, pady=(0, 20))

        ctk.CTkLabel(logger, text="Mood Score (1 = very low, 10 = excellent)", font=("Segoe UI", 13, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(18, 6))

        self.mood_slider = ctk.CTkSlider(logger, from_=1, to=10, number_of_steps=9, fg_color=BORDER, progress_color=ACCENT, button_color=ACCENT, width=400)
        self.mood_slider.set(5)
        self.mood_slider.pack(padx=20, pady=8)

        self.mood_val_lbl = ctk.CTkLabel(logger, text="5 — Moderate", font=("Segoe UI", 14, "bold"), text_color=WARNING)
        self.mood_val_lbl.pack(pady=4)
        self.mood_slider.configure(command=self._update_mood_display)

        ctk.CTkLabel(logger, text="Add a note (AI will detect your emotion from text):", font=("Segoe UI", 12), text_color=TEXT_MID).pack(anchor="w", padx=20, pady=(10, 4))
        self.mood_note = ctk.CTkTextbox(logger, height=60, font=("Segoe UI", 12), corner_radius=10, border_width=1, border_color=BORDER)
        self.mood_note.pack(fill="x", padx=20, pady=(0, 6))

        self.detected_emotion_lbl = ctk.CTkLabel(logger, text="", font=("Segoe UI", 11, "italic"), text_color=ACCENT2)
        self.detected_emotion_lbl.pack(anchor="w", padx=20, pady=(0, 6))

        self.mood_note.bind("<KeyRelease>", self._live_emotion_detect)

        ActionButton(logger, "Log My Mood", self._log_mood, color=ACCENT, icon="📊", width=180, height=44).pack(padx=20, pady=(6, 18))

        # AI Trend Analysis
        SectionHeader(scroll, "AI Trend Analysis").pack(anchor="w", padx=28, pady=(16, 8))
        trend_card = ModernCard(scroll)
        trend_card.pack(fill="x", padx=24, pady=(0, 20))
        mood_logs = self.controller.get_mood_history(self.username, 14)
        insight = self.controller.analyze_mood_trend(mood_logs)
        ctk.CTkLabel(trend_card, text=insight, font=("Segoe UI", 13), text_color=TEXT_DARK, wraplength=700, justify="left").pack(anchor="w", padx=20, pady=16)

        SectionHeader(scroll, "Mood History").pack(anchor="w", padx=28, pady=(16, 8))
        hist_card = ModernCard(scroll)
        hist_card.pack(fill="x", padx=24, pady=(0, 20))
        self._draw_mood_chart(hist_card)

        history = self.controller.get_mood_history(self.username, 10)
        for entry in reversed(history):
            row = ModernCard(scroll)
            row.configure(height=56)
            row.pack(fill="x", padx=24, pady=3)
            row.pack_propagate(False)
            mood = entry["mood"]
            color = SUCCESS if mood >= 7 else (WARNING if mood >= 4 else DANGER)
            ctk.CTkLabel(row, text=f"  {mood}/10", font=("Segoe UI", 14, "bold"), text_color=color).pack(side="left", padx=12)
            em = entry.get("emotion_tag", "")
            if em:
                ctk.CTkLabel(row, text=f"[{em}]", font=("Segoe UI", 11), text_color=ACCENT2).pack(side="left", padx=4)
            ctk.CTkLabel(row, text=entry.get("note", "") or "No note", font=("Segoe UI", 12), text_color=TEXT_GRAY).pack(side="left", padx=8)
            ts = entry["timestamp"][:16] if entry.get("timestamp") else ""
            ctk.CTkLabel(row, text=ts, font=("Segoe UI", 11), text_color=TEXT_GRAY).pack(side="right", padx=12)

    def _live_emotion_detect(self, event=None):
        note = self.mood_note.get("1.0", "end").strip()
        if len(note) > 8:
            emotion, conf = ai_engine.detect_emotion(note)
            EMOTION_EMOJIS = {"sadness": "😢", "anxiety": "😰", "anger": "😤", "joy": "😊", "fear": "😨", "disgust": "😒", "surprise": "😲", "neutral": "😐"}
            badge = f"{EMOTION_EMOJIS.get(emotion, '🔍')} Detected: {emotion.capitalize()} ({conf:.0%})"
            self.detected_emotion_lbl.configure(text=badge)

    def _update_mood_display(self, val):
        v = int(float(val))
        if v >= 8:
            label, color = f"{v} — Excellent 😊", SUCCESS
        elif v >= 6:
            label, color = f"{v} — Good 🙂", ACCENT
        elif v >= 4:
            label, color = f"{v} — Moderate 😐", WARNING
        else:
            label, color = f"{v} — Low 😔", DANGER
        self.mood_val_lbl.configure(text=label, text_color=color)

    def _log_mood(self):
        mood = int(self.mood_slider.get())
        note = self.mood_note.get("1.0", "end").strip()
        emotion = ""
        if note:
            emotion, _ = ai_engine.detect_emotion(note)
        self.controller.log_mood(self.username, mood, note, emotion)
        messagebox.showinfo("Logged! 📊", f"Mood {mood}/10 saved.\nDetected emotion: {emotion or 'neutral'}")
        self.show_wellness()

    def _draw_mood_chart(self, parent):
        history = self.controller.get_mood_history(self.username, 10)
        if not history:
            ctk.CTkLabel(parent, text="No mood data yet. Log your first entry above!", font=("Segoe UI", 13), text_color=TEXT_GRAY).pack(pady=30)
            return
        try:
            import tkinter as tk
            canvas = tk.Canvas(parent, height=120, bg=WHITE, bd=0, highlightthickness=0)
            canvas.pack(fill="x", padx=20, pady=16)
            canvas.update_idletasks()
            w = canvas.winfo_width() or 600
            h, pad = 100, 20
            n = len(history)
            xs = [int(pad + i * (w - 2 * pad) / max(n - 1, 1)) for i in range(n)]
            ys = [int(h - (e["mood"] / 10) * (h - 20)) for e in history]
            poly = [xs[0], h] + [c for pair in zip(xs, ys) for c in pair] + [xs[-1], h]
            canvas.create_polygon(poly, fill="#EBF4FF", outline="")
            for i in range(len(xs) - 1):
                canvas.create_line(xs[i], ys[i], xs[i + 1], ys[i + 1], fill=ACCENT, width=2, smooth=True)
            for x, y, e in zip(xs, ys, history):
                c = SUCCESS if e["mood"] >= 7 else (WARNING if e["mood"] >= 4 else DANGER)
                canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=c, outline=WHITE, width=2)
                canvas.create_text(x, y - 14, text=str(e["mood"]), fill=TEXT_MID, font=("Segoe UI", 9))
        except Exception:
            ctk.CTkLabel(parent, text="Chart unavailable", text_color=TEXT_GRAY).pack(pady=20)

    # ══════════════════ STUDY HUB ══════════════════

    def show_study_hub(self):
        self._nav("Study Hub", lambda: None)
        self._set_title("Study Hub — Learning Resources")
        self._clear_content()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        filter_bar = ModernCard(main)
        filter_bar.configure(height=56)
        filter_bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        filter_bar.grid_propagate(False)

        ctk.CTkLabel(filter_bar, text="Filter:", font=("Segoe UI", 12, "bold"), text_color=TEXT_MID).pack(side="left", padx=14)

        for cat in ["All", "Python", "Java", "DSA", "Web", "Math", "AI", "Wellness"]:
            ctk.CTkButton(
                filter_bar, text=cat, width=70, height=36,
                fg_color=BG_MAIN, border_width=1, border_color=BORDER,
                text_color=TEXT_MID, font=("Segoe UI", 11),
                corner_radius=10, hover_color=BORDER,
                command=lambda c=cat: self._filter_resources(c)
            ).pack(side="left", padx=3)

        self.resource_scroll = ctk.CTkScrollableFrame(main, fg_color="transparent")
        self.resource_scroll.grid(row=1, column=0, sticky="nsew")
        self.resource_scroll.grid_columnconfigure((0, 1, 2), weight=1)
        self._load_resources("All")

    def _filter_resources(self, category):
        for w in self.resource_scroll.winfo_children():
            w.destroy()
        self._load_resources(category)

    def _load_resources(self, category):
        all_res = self.controller.get_resources()
        filtered = [r for r in all_res if category == "All" or r["category"] == category]
        CAT_ICONS = {"Python": "🐍", "Java": "☕", "DSA": "🌳", "Web": "🌐", "Math": "📐", "AI": "🤖", "Wellness": "💙", "General": "📚", "React": "⚛"}
        for i, res in enumerate(filtered):
            icon = CAT_ICONS.get(res["category"], "📖")
            card = ModernCard(self.resource_scroll)
            card.grid(row=i // 3, column=i % 3, padx=6, pady=6, sticky="nsew")
            ctk.CTkLabel(card, text=icon, font=("Segoe UI Emoji", 32)).pack(pady=(18, 4))
            ctk.CTkLabel(card, text=res["category"], font=("Segoe UI", 10), text_color=ACCENT, fg_color="#EBF4FF", corner_radius=10, width=60).pack(pady=2)
            ctk.CTkLabel(card, text=res["title"], font=("Segoe UI", 13, "bold"), text_color=TEXT_DARK, wraplength=180).pack(padx=14, pady=4)
            ctk.CTkLabel(card, text=res["description"], font=("Segoe UI", 11), text_color=TEXT_GRAY, wraplength=180).pack(padx=14, pady=(0, 8))
            ctk.CTkButton(
                card, text="Open Resource →", width=160, height=36,
                fg_color=ACCENT, hover_color=_darken(ACCENT),
                font=("Segoe UI", 12, "bold"), corner_radius=10,
                command=lambda url=res["link"]: webbrowser.open(url)
            ).pack(pady=(0, 18))
        if not filtered:
            ctk.CTkLabel(self.resource_scroll, text="No resources found.", font=("Segoe UI", 14), text_color=TEXT_GRAY).pack(pady=40)

    # ══════════════════ MENTORS ══════════════════

    def show_mentors(self):
        self._nav("Find Mentor", lambda: None)
        self._set_title("Find a Mentor")
        self._clear_content()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        search_frame = ModernCard(main)
        search_frame.configure(height=56)
        search_frame.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        search_frame.grid_propagate(False)
        search_frame.grid_columnconfigure(0, weight=1)

        self.mentor_search = ctk.CTkEntry(
            search_frame, placeholder_text="Search by skill (Python, DSA, Math…)",
            font=("Segoe UI", 13), corner_radius=10,
            border_width=0, fg_color="transparent", height=44
        )
        self.mentor_search.grid(row=0, column=0, padx=14, pady=6, sticky="ew")
        self.mentor_search.bind("<Return>", lambda e: self._search_mentors())

        ctk.CTkButton(
            search_frame, text="Search 🔍", width=110, height=40,
            fg_color=NAVY, font=("Segoe UI", 12, "bold"), corner_radius=10,
            command=self._search_mentors
        ).grid(row=0, column=1, padx=(0, 12), pady=6)

        self.mentor_scroll = ctk.CTkScrollableFrame(main, fg_color="transparent")
        self.mentor_scroll.grid(row=1, column=0, sticky="nsew")
        self.mentor_scroll.grid_columnconfigure((0, 1), weight=1)
        self._display_mentors(self.controller.get_mentors())

    def _search_mentors(self):
        q = self.mentor_search.get().strip()
        mentors = self.controller.get_mentors(q) if q else self.controller.get_mentors()
        for w in self.mentor_scroll.winfo_children():
            w.destroy()
        self._display_mentors(mentors)

    def _display_mentors(self, mentors):
        for w in self.mentor_scroll.winfo_children():
            w.destroy()
        for i, m in enumerate(mentors):
            col = i % 2
            row = i // 2
            card = ModernCard(self.mentor_scroll)
            card.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")
            ctk.CTkFrame(card, fg_color=NAVY, corner_radius=12, height=8).pack(fill="x")
            ctk.CTkLabel(card, text="👨‍🏫", font=("Segoe UI Emoji", 32)).pack(pady=(14, 4))
            ctk.CTkLabel(card, text=m["name"], font=("Segoe UI", 14, "bold"), text_color=TEXT_DARK).pack()
            ctk.CTkLabel(card, text=f"⭐ {m['rating']}  |  {m['sessions_done']} sessions", font=("Segoe UI", 11), text_color=WARNING).pack(pady=2)
            ctk.CTkLabel(card, text=m["expertise"], font=("Segoe UI", 11), text_color=ACCENT, wraplength=220).pack(padx=14)
            ctk.CTkLabel(card, text=m["bio"], font=("Segoe UI", 11), text_color=TEXT_GRAY, wraplength=220).pack(padx=14, pady=4)
            ctk.CTkLabel(card, text=f"📧 {m['contact']}", font=("Segoe UI", 11), text_color=TEXT_MID).pack(pady=(0, 4))
            ctk.CTkButton(
                card, text="Request Session", width=160, height=36,
                fg_color=ACCENT, hover_color=_darken(ACCENT),
                font=("Segoe UI", 12, "bold"), corner_radius=10,
                command=lambda name=m["name"]: messagebox.showinfo(
                    "Request Sent!", f"Your session request with {name} has been sent!\nYou'll be contacted via email soon."
                )
            ).pack(pady=(0, 16))

    # ══════════════════ PROFILE ══════════════════

    def show_profile(self):
        self._nav("My Profile", lambda: None)
        self._set_title("My Profile")
        self._clear_content()

        scroll = ScrollableContent(self.content)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        SectionHeader(scroll, "My Profile").pack(anchor="w", padx=28, pady=(22, 4))

        form = ModernCard(scroll)
        form.pack(fill="x", padx=24, pady=(0, 20))

        p = self.profile
        fields = [
            ("Full Name", p.get("name", "")),
            ("Email", p.get("email", "")),
            ("Department", p.get("department", "")),
            ("Year of Study", p.get("year_of_study", "")),
            ("Primary Skill", p.get("skill", "")),
        ]
        self.pf_entries = {}
        for label, val in fields:
            ctk.CTkLabel(form, text=label, font=("Segoe UI", 12, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(14, 2))
            e = make_entry(form, f"Enter {label}", width=400)
            e.insert(0, val)
            e.pack(anchor="w", padx=20)
            self.pf_entries[label] = e

        ctk.CTkLabel(form, text="Bio", font=("Segoe UI", 12, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(14, 2))
        self.bio_box = ctk.CTkTextbox(form, height=60, font=("Segoe UI", 12), corner_radius=10, border_width=1, border_color=BORDER)
        self.bio_box.pack(fill="x", padx=20, pady=(0, 4))
        self.bio_box.insert("1.0", p.get("bio", ""))

        ActionButton(form, "Save Profile", self._save_profile, color=SUCCESS, icon="💾", width=180, height=44).pack(padx=20, pady=(10, 18))

    def _save_profile(self):
        name = self.pf_entries["Full Name"].get().strip()
        email = self.pf_entries["Email"].get().strip()
        dept = self.pf_entries["Department"].get().strip()
        year = self.pf_entries["Year of Study"].get().strip()
        skill = self.pf_entries["Primary Skill"].get().strip()
        bio = self.bio_box.get("1.0", "end").strip()

        self.controller.update_profile(self.username, name, skill, bio=bio, email=email, department=dept, year=year)
        messagebox.showinfo("Success! ✅", "Your profile has been updated.")
        self.profile = self.controller.get_profile(self.username) or {}

    # ══════════════════ UTILITIES ══════════════════

    def _talk_now(self):
        status = self.controller.get_counselor_request_status(self.username)

        if status:
            self.human_request_id = status["id"]
            
        else:
            self.human_request_id = self.controller.create_counselor_request(self.username)

        self._show_human_chat()

    # ══════════════════ HUMAN COUNSELOR CHAT ══════════════════

    def _show_human_chat(self):
        """Full-screen human counselor chat page."""
        self._set_title("💬 Talk to Counselor")
        self._clear_content()

        main = ctk.CTkFrame(self.content, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        # Header card
        hdr = ModernCard(main)
        hdr.configure(height=56)
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        hdr.grid_propagate(False)

        self._hc_status_lbl = ctk.CTkLabel(
            hdr, text="⏳ Request sent — waiting for a counselor to accept…",
            font=("Segoe UI", 13), text_color=WARNING
        )
        self._hc_status_lbl.pack(side="left", padx=16)

        ctk.CTkButton(
            hdr, text="✖ Close", width=80, height=34,
            fg_color=DANGER, hover_color="#C53030",
            font=("Segoe UI", 11, "bold"), corner_radius=8,
            command=self.show_dashboard
        ).pack(side="right", padx=14)

        # Chat scroll area
        self._hc_scroll = ctk.CTkScrollableFrame(
            main, fg_color=WHITE, corner_radius=14,
            border_width=1, border_color=BORDER
        )
        self._hc_scroll.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        self._hc_scroll.grid_columnconfigure(0, weight=1)

        # Input bar (locked until accepted)
        self._hc_input_bar = ModernCard(main)
        self._hc_input_bar.configure(height=64)
        self._hc_input_bar.grid(row=2, column=0, sticky="ew")
        self._hc_input_bar.grid_propagate(False)
        self._hc_input_bar.grid_columnconfigure(0, weight=1)

        self._hc_entry = ctk.CTkEntry(
            self._hc_input_bar,
            placeholder_text="Waiting for counselor to accept before you can chat…",
            font=("Segoe UI", 13), corner_radius=10,
            border_width=0, fg_color="transparent", height=44,
            state="disabled"
        )
        self._hc_entry.grid(row=0, column=0, padx=(14, 6), pady=10, sticky="ew")
        self._hc_entry.bind("<Return>", lambda e: self._hc_send())

        self._hc_send_btn = ctk.CTkButton(
            self._hc_input_bar, text="Send 💬", width=100, height=42,
            fg_color=ACCENT2, hover_color="#2C9A92",
            text_color=WHITE,
            font=("Segoe UI", 13, "bold"), corner_radius=10,
            command=self._hc_send, state="disabled"
        )
        self._hc_send_btn.grid(row=0, column=1, padx=(0, 14), pady=10)
        # Extra bind ensures click always reaches _hc_send regardless of focus
        self._hc_send_btn.bind("<Button-1>", lambda e: self._hc_send())
        # Lift input bar above any overlapping widgets
        self._hc_input_bar.lift()

        self._hc_msg_count = 0
        self._hc_accepted = False
        self._hc_poll_job = None
        # Defer first poll so all widgets are registered in the Tk event loop
        self.after(100, self._hc_poll)

    def _hc_add_bubble(self, text, is_me, sender="", timestamp=""):
        color = ACCENT2 if is_me else BG_SECONDARY
        tc = WHITE if is_me else TEXT_DARK
        side = "e" if is_me else "w"

        row = ctk.CTkFrame(self._hc_scroll, fg_color="transparent")
        row.pack(fill="x", pady=3)

        if sender:
            name_row = ctk.CTkFrame(row, fg_color="transparent")
            name_row.pack(anchor=side, padx=12)
            ctk.CTkLabel(
                name_row, text=sender, font=("Segoe UI", 10, "bold"),
                text_color=ACCENT2 if is_me else TEXT_GRAY
            ).pack(side="left")
            if timestamp:
                ctk.CTkLabel(
                    name_row, text=f"  {timestamp}",
                    font=("Segoe UI", 9), text_color=TEXT_GRAY
                ).pack(side="left")

        bubble = ctk.CTkFrame(row, fg_color=color, corner_radius=14)
        bubble.pack(anchor=side, padx=12)
        ctk.CTkLabel(
            bubble, text=text, font=("Segoe UI", 13),
            text_color=tc, wraplength=420, justify="left"
        ).pack(padx=14, pady=10)
        self.after(100, lambda: self._hc_scroll._parent_canvas.yview_moveto(1.0))

    def _hc_send(self):
        print("SEND CLICKED")
        if not self.human_request_id or not self._hc_accepted:
            print("Blocked: not accepted")
            return
        text = self._hc_entry.get().strip()
        print("TEXT:", text)
        if not text:
            print("Empty message")
            return
        self.controller.send_human_chat(self.human_request_id, self.username, text)
        self._hc_add_bubble(text, is_me=True, sender="You")
        self._hc_entry.delete(0, "end")
        self._hc_msg_count += 1

    def _enable_chat_input(self):
        """Enable the chat entry and send button (called once after counselor accepts)."""
        try:
            if str(self._hc_entry.cget("state")) == "disabled":
                self._hc_entry.configure(
                    state="normal",
                    placeholder_text="Type your message...",
                    fg_color="transparent"
                )
                self._hc_send_btn.configure(state="normal")
        except Exception as e:
            print("UI Enable Error:", e)

    def _append_hc_system(self, text):
        """Show a centered system/info line inside the chat scroll."""
        try:
            frame = ctk.CTkFrame(self._hc_scroll, fg_color="transparent")
            frame.pack(fill="x", pady=6)
            ctk.CTkLabel(
                frame, text=f"— {text} —",
                font=("Segoe UI", 11, "italic"), text_color=TEXT_GRAY
            ).pack()
        except Exception:
            pass

    def _hc_poll(self):
        """Poll every 1.5s: sync request_id, check acceptance, fetch new messages."""

        # ── Status & request_id sync ──────────────────────────────────────────
        try:
            status = self.controller.get_counselor_request_status(self.username)

            if status:
                self.human_request_id = status["id"]

                if status["status"] == "accepted":
                    # Update status label every tick (safe — only changes text)
                    self._hc_status_lbl.configure(
                        text="🟢 Counselor connected — you can now chat!",
                        text_color=SUCCESS
                    )

                    # One-time: first acceptance — unlock input + load history
                    if not self._hc_accepted:
                        self._hc_accepted = True
                        self.after(0, self._enable_chat_input)
                        self._append_hc_system("Counselor joined the chat.")

                        # Load any messages sent before student opened the screen
                        prior = self.controller.get_human_chat(self.human_request_id)
                        for msg in prior:
                            is_me = (msg["sender"] == self.username)
                            self._hc_add_bubble(
                                msg["message"],
                                is_me=is_me,
                                sender="You" if is_me else "Counselor",
                                timestamp=msg.get("timestamp", "")[:16]
                            )
                        self._hc_msg_count = len(prior)

        except Exception as e:
            print(f"[HCPoll/status] {e}")

        # ── Message refresh: new messages only ───────────────────────────────
        try:
            if self._hc_accepted and self.human_request_id:
                messages = self.controller.get_human_chat(self.human_request_id)
                new_messages = messages[self._hc_msg_count:]
                for msg in new_messages:
                    is_me = (msg["sender"] == self.username)
                    self._hc_add_bubble(
                        msg["message"],
                        is_me=is_me,
                        sender="You" if is_me else "Counselor",
                        timestamp=msg.get("timestamp", "")[:16]
                    )
                self._hc_msg_count = len(messages)
        except Exception as e:
            print(f"[HCPoll/messages] {e}")

        # ── Reschedule while chat screen is visible ───────────────────────────
        try:
            if self._hc_scroll.winfo_exists():
                self._hc_poll_job = self.after(1500, self._hc_poll)
        except Exception:
            pass  # widget destroyed — stop polling


    def _logout(self):
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            self.destroy()
            from ui.login_screen import LoginScreen
            app = LoginScreen()
            app.mainloop()
