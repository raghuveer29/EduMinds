"""
EduMinds AI – Enhanced Modern UI Theme & Reusable Widgets
Upgraded with modern design patterns, animations, and improved visual hierarchy
"""
import customtkinter as ctk
from tkinter import messagebox
import tkinter as tk

# ════════════════════ THEME SETUP ════════════════════
ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

# ════════════════════ MODERN COLOR PALETTE ════════════════════
# Primary Colors
NAVY_DARK    = "#0A1428"
NAVY         = "#0F1B2D"
BLUE_DARK    = "#1E3A5F"
BLUE_MID     = "#2E5090"

# Accent Colors
ACCENT       = "#4A90D9"
ACCENT_LIGHT = "#6BA3E5"
ACCENT2      = "#38B2AC"
ACCENT2_LIGHT= "#5BBFB8"
ACCENT3      = "#7C3AED"
ACCENT3_LIGHT= "#9D5AFF"

# Background & Surface
BG_MAIN      = "#F8FAFB"
BG_SECONDARY = "#F0F4F8"
WHITE        = "#FFFFFF"
CARD_BG      = "#FFFFFF"
OVERLAY_BG   = "rgba(0, 0, 0, 0.5)"

# Borders & Dividers
BORDER       = "#E2E8F0"
BORDER_LIGHT = "#F0F4F8"
BORDER_DARK  = "#CBD5E0"

# Text Colors
TEXT_DARK    = "#1A202C"
TEXT_MID     = "#4A5568"
TEXT_GRAY    = "#718096"
TEXT_LIGHT   = "#A0AEC0"

# Status Colors
SUCCESS      = "#38A169"
SUCCESS_LIGHT= "#48BB78"
WARNING      = "#D69E2E"
WARNING_LIGHT= "#ED8936"
DANGER       = "#E53E3E"
DANGER_LIGHT = "#F56565"
INFO         = "#3182CE"

# Semantic Colors
PURPLE       = "#553C9A"
TEAL         = "#2C7A7B"
CYAN         = "#0891B2"

# Layout
SIDEBAR_W    = 260
TOPBAR_H     = 64

# ════════════════════ ROLE COLORS ════════════════════
ROLE_COLORS = {
    "Student":   ACCENT,
    "Counselor": ACCENT2,
    "Admin":     ACCENT3,
}

ROLE_ICONS = {
    "Student":   "🎓",
    "Counselor": "🧠",
    "Admin":     "⚙️",
}

def role_color(role):
    return ROLE_COLORS.get(role, ACCENT)

# ════════════════════ SHADOW & ELEVATION ════════════════════
SHADOW_SM    = {"border_width": 1, "border_color": BORDER}
SHADOW_MD    = {"border_width": 1, "border_color": BORDER}
SHADOW_LG    = {"border_width": 2, "border_color": BORDER_LIGHT}

# ════════════════════ REUSABLE WIDGETS ════════════════════

class ModernCard(ctk.CTkFrame):
    """Modern card with elevation and hover effect"""
    def __init__(self, parent, **kwargs):
        super().__init__(
            parent,
            fg_color=WHITE,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
            **kwargs
        )

class StatCard(ctk.CTkFrame):
    """Enhanced dashboard stat card with gradient-like effect"""
    def __init__(self, parent, icon, value, label, color=ACCENT, subtitle="", **kwargs):
        super().__init__(parent, fg_color=WHITE, corner_radius=14, **kwargs)
        self.configure(border_width=1, border_color=BORDER)

        # Icon container with color background
        icon_frame = ctk.CTkFrame(
            self, fg_color=color, corner_radius=12, width=56, height=56
        )
        icon_frame.pack(pady=(16, 12), padx=18, anchor="w")
        icon_frame.pack_propagate(False)
        
        ctk.CTkLabel(
            icon_frame, text=icon, font=("Segoe UI Emoji", 24), text_color=WHITE
        ).place(relx=0.5, rely=0.5, anchor="center")

        # Value with better typography
        ctk.CTkLabel(
            self, text=str(value), font=("Segoe UI", 28, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", padx=18, pady=(2, 2))
        
        # Label
        ctk.CTkLabel(
            self, text=label, font=("Segoe UI", 12, "bold"), text_color=TEXT_MID
        ).pack(anchor="w", padx=18)
        
        # Subtitle if provided
        if subtitle:
            ctk.CTkLabel(
                self, text=subtitle, font=("Segoe UI", 10), text_color=TEXT_GRAY
            ).pack(anchor="w", padx=18, pady=(2, 14))
        else:
            ctk.CTkLabel(self, text="").pack(pady=(0, 8))


class SectionHeader(ctk.CTkLabel):
    """Modern section title with better hierarchy"""
    def __init__(self, parent, text, **kwargs):
        super().__init__(
            parent, text=text, font=("Segoe UI", 18, "bold"),
            text_color=TEXT_DARK, **kwargs
        )


class SectionSubtitle(ctk.CTkLabel):
    """Subtitle for sections"""
    def __init__(self, parent, text, **kwargs):
        super().__init__(
            parent, text=text, font=("Segoe UI", 12),
            text_color=TEXT_GRAY, **kwargs
        )


class Divider(ctk.CTkFrame):
    """Modern thin divider"""
    def __init__(self, parent, **kwargs):
        super().__init__(parent, height=1, fg_color=BORDER, **kwargs)


class ChatBubble(ctk.CTkFrame):
    """Modern chat bubble with better styling"""
    def __init__(self, parent, message, is_user=True, sender_name="", timestamp="", **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)

        bubble_color = ACCENT if is_user else BG_SECONDARY
        text_color = WHITE if is_user else TEXT_DARK
        anchor_side = "e" if is_user else "w"

        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.pack(fill="x", padx=8, pady=4)

        if not is_user and sender_name:
            ctk.CTkLabel(
                outer, text=sender_name, font=("Segoe UI", 10, "bold"),
                text_color=ACCENT2
            ).pack(anchor="w", padx=4)

        bubble = ctk.CTkFrame(outer, fg_color=bubble_color, corner_radius=16)
        bubble.pack(anchor=anchor_side, padx=4)

        ctk.CTkLabel(
            bubble, text=message, font=("Segoe UI", 13),
            text_color=text_color, wraplength=380, justify="left"
        ).pack(padx=14, pady=10)

        if timestamp:
            ts_frame = ctk.CTkFrame(outer, fg_color="transparent")
            ts_frame.pack(anchor=anchor_side, padx=4)
            ctk.CTkLabel(
                ts_frame, text=timestamp, font=("Segoe UI", 9),
                text_color=TEXT_GRAY
            ).pack()


class NavButton(ctk.CTkButton):
    """Modern sidebar navigation button with smooth hover"""
    def __init__(self, parent, icon, label, command, accent=WHITE, **kwargs):
        super().__init__(
            parent,
            text=f"  {icon}  {label}",
            fg_color="transparent",
            text_color=TEXT_LIGHT,
            hover_color=BLUE_DARK,
            anchor="w",
            font=("Segoe UI", 13),
            height=48,
            corner_radius=12,
            command=command,
            **kwargs
        )

    def set_active(self, active=True):
        if active:
            self.configure(
                fg_color=BLUE_MID,
                text_color=WHITE,
                border_width=0
            )
        else:
            self.configure(
                fg_color="transparent",
                text_color=TEXT_LIGHT,
                border_width=0
            )


class ScrollableContent(ctk.CTkScrollableFrame):
    """Standard scrollable content area"""
    def __init__(self, parent, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)


class ActionButton(ctk.CTkButton):
    """Modern action button with smooth transitions"""
    def __init__(
        self, parent, text, command, color=ACCENT, icon="",
        width=140, height=44, **kwargs
    ):
        full_text = f"{icon}  {text}" if icon else text
        super().__init__(
            parent,
            text=full_text,
            command=command,
            fg_color=color,
            hover_color=_darken(color),
            font=("Segoe UI", 13, "bold"),
            width=width,
            height=height,
            corner_radius=10,
            border_width=0,
            **kwargs
        )


class SecondaryButton(ctk.CTkButton):
    """Secondary button with outline style"""
    def __init__(
        self, parent, text, command, color=ACCENT, icon="",
        width=140, height=44, **kwargs
    ):
        full_text = f"{icon}  {text}" if icon else text
        super().__init__(
            parent,
            text=full_text,
            command=command,
            fg_color="transparent",
            text_color=color,
            hover_color=BG_SECONDARY,
            font=("Segoe UI", 13, "bold"),
            width=width,
            height=height,
            corner_radius=10,
            border_width=2,
            border_color=color,
            **kwargs
        )


class StatusBadge(ctk.CTkFrame):
    """Status badge for displaying states"""
    def __init__(self, parent, text, status="info", **kwargs):
        color_map = {
            "success": SUCCESS,
            "warning": WARNING,
            "danger": DANGER,
            "info": INFO,
            "neutral": TEXT_GRAY,
        }
        bg_color = color_map.get(status, INFO)

        super().__init__(
            parent, fg_color=bg_color, corner_radius=8, **kwargs
        )

        self._label = ctk.CTkLabel(
            self, text=text, font=("Segoe UI", 11, "bold"),
            text_color=WHITE
        )
        self._label.pack(padx=10, pady=4)

    def set_text(self, text: str):
        """Update the badge text after creation."""
        self._label.configure(text=text)


class ProgressIndicator(ctk.CTkFrame):
    """Modern progress indicator"""
    def __init__(self, parent, value=0, max_value=100, **kwargs):
        super().__init__(parent, fg_color=BORDER, corner_radius=8, height=6, **kwargs)
        self.pack_propagate(False)
        
        progress_width = int((value / max_value) * 100) if max_value > 0 else 0
        
        self.progress_bar = ctk.CTkFrame(
            self, fg_color=ACCENT, corner_radius=8, height=6
        )
        self.progress_bar.pack(side="left", fill="y")
        
        if progress_width > 0:
            self.progress_bar.configure(width=progress_width)


def _darken(hex_color):
    """Return slightly darker hex color"""
    darken_map = {
        ACCENT: "#3A7BC8",
        ACCENT2: "#2C9A92",
        ACCENT3: "#6D28D9",
        SUCCESS: "#2F855A",
        WARNING: "#C05621",
        DANGER: "#C53030",
        NAVY: "#080F1A",
        INFO: "#2C5AA0",
    }
    return darken_map.get(hex_color, BLUE_DARK)


def make_entry(parent, placeholder, width=320, height=44, show=""):
    """Modern entry field"""
    return ctk.CTkEntry(
        parent,
        placeholder_text=placeholder,
        width=width,
        height=height,
        font=("Segoe UI", 13),
        show=show,
        corner_radius=10,
        fg_color=WHITE,
        border_color=BORDER,
        border_width=1,
    )


def make_label(parent, text, size=13, bold=False, color=TEXT_DARK):
    """Create a styled label"""
    weight = "bold" if bold else "normal"
    return ctk.CTkLabel(
        parent, text=text, font=("Segoe UI", size, weight), text_color=color
    )


def confirm_dialog(title, message):
    """Confirmation dialog"""
    return messagebox.askyesno(title, message)


def info_dialog(title, message):
    """Information dialog"""
    messagebox.showinfo(title, message)


def error_dialog(title, message):
    """Error dialog"""
    messagebox.showerror(title, message)


def success_dialog(title, message):
    """Success dialog"""
    messagebox.showinfo(title, message)


# ════════════════════ UTILITY FUNCTIONS ════════════════════

def create_gradient_frame(parent, color1, color2, **kwargs):
    """Create a frame with gradient effect (simulated)"""
    frame = ctk.CTkFrame(parent, fg_color=color1, **kwargs)
    return frame


def animate_value_change(label, start_val, end_val, duration=500, steps=20):
    """Animate value change in a label"""
    increment = (end_val - start_val) / steps
    current = start_val
    step_duration = duration // steps

    def update():
        nonlocal current
        current += increment
        if (increment > 0 and current >= end_val) or (increment < 0 and current <= end_val):
            label.configure(text=str(int(end_val)))
        else:
            label.configure(text=str(int(current)))
            label.after(step_duration, update)

    update()
