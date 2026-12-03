"""About EduMinds AI & Role-Based User Guide routes."""

from flask import Blueprint, flash, redirect, render_template, session, url_for
import database_manager

guide_bp = Blueprint("guide", __name__)

_ROLE_GUIDE_TEMPLATES = {
    "Student": "guide/_student.html",
    "Counselor": "guide/_counselor.html",
    "EmergencyCounselor": "guide/_emergency.html",
    "Mentor": "guide/_mentor.html",
    "Admin": "guide/_admin.html",
}

_ROLE_DASHBOARD_ENDPOINTS = {
    "Student": "student.dashboard",
    "Counselor": "counselor.dashboard",
    "EmergencyCounselor": "emergency.dashboard",
    "Mentor": "mentor.dashboard",
    "Admin": "admin.dashboard",
}

_ROLE_LABELS = {
    "Student": "Student",
    "Counselor": "Counselor",
    "EmergencyCounselor": "Emergency Counselor",
    "Mentor": "Mentor",
    "Admin": "Admin",
}


@guide_bp.route("/guide")
@guide_bp.route("/about")
def user_guide():
    """
    Render the About & User Guide page.

    - Unauthenticated visitors receive only the public About EduMinds section
      and general privacy/safety overview.
    - Authenticated users have their active role resolved strictly from the
      server-side session and verified against the database; URL parameters or
      client-side role values are completely ignored.
    """
    username = session.get("username")
    is_authenticated = False
    active_role = None
    role_guide_template = None
    role_label = None
    back_url = url_for("auth.login")
    back_label = "Return to Login"

    if username:
        user_status = database_manager.get_user_approval_status(username)
        status_str = (
            (user_status.get("approval_status") or "").strip().lower()
            if user_status
            else ""
        )
        if not user_status or not user_status.get("is_active") or status_str != "approved":
            session.clear()
            flash(
                "Your account status has changed or is no longer active. Please log in again.",
                "error",
            )
            return redirect(url_for("auth.login"))

        db_role = user_status.get("role")
        if db_role in _ROLE_GUIDE_TEMPLATES:
            is_authenticated = True
            active_role = db_role
            role_guide_template = _ROLE_GUIDE_TEMPLATES[db_role]
            role_label = _ROLE_LABELS[db_role]
            session["role"] = db_role
            back_url = url_for(_ROLE_DASHBOARD_ENDPOINTS[db_role])
            back_label = "Back to Dashboard"

    return render_template(
        "guide.html",
        is_authenticated=is_authenticated,
        active_role=active_role,
        role_label=role_label,
        role_guide_template=role_guide_template,
        back_url=back_url,
        back_label=back_label,
    )
