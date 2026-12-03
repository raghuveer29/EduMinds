"""Authentication routes for EduMinds AI."""

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
)

import hmac
import database_manager
from services.email_service import send_otp_email


def validate_csrf_token() -> bool:
    """Validates form csrf_token against session csrf_token using constant-time comparison."""
    submitted = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not submitted or not expected:
        return False
    return hmac.compare_digest(submitted, expected)



auth_bp = Blueprint("auth", __name__)


# ============================================================
# LOGIN REQUIRED DECORATOR
# ============================================================

def login_required(role=None):
    """Authentication and optional role-based access guard."""

    from functools import wraps

    def decorator(fn):

        @wraps(fn)
        def wrapper(*args, **kwargs):

            # User is not logged in
            if "username" not in session:
                return redirect(url_for("auth.login"))

            # User is logged in but has the wrong role
            if role and session.get("role") != role:
                from flask import request as _req
                # For API/AJAX/fetch requests, return JSON 403 instead of flashing and redirecting.
                _is_ajax = (
                    _req.path.startswith('/api/')
                    or _req.headers.get('X-Requested-With') == 'XMLHttpRequest'
                    or 'application/json' in _req.headers.get('Accept', '')
                )
                if _is_ajax:
                    from flask import jsonify
                    return jsonify({"success": False, "error": "Unauthorized"}), 403
                flash(
                    "You don't have access to that page.",
                    "error"
                )
                return redirect(url_for("index"))

            # Verify account remains active and approved in DB
            username = session.get("username")
            if username:
                user_status = database_manager.get_user_approval_status(username)
                status_str = (user_status.get("approval_status") or "").strip().lower() if user_status else ""
                if not user_status or not user_status.get("is_active") or status_str != "approved":
                    session.clear()
                    from flask import request as _req
                    _is_ajax = (
                        _req.path.startswith('/api/')
                        or _req.headers.get('X-Requested-With') == 'XMLHttpRequest'
                        or 'application/json' in _req.headers.get('Accept', '')
                    )
                    if _is_ajax:
                        from flask import jsonify
                        return jsonify({"success": False, "error": "Account not active or approved."}), 403
                    flash("Your account status has changed or is no longer active. Please log in again.", "error")
                    return redirect(url_for("auth.login"))

            return fn(*args, **kwargs)

        return wrapper

    return decorator


# ============================================================
# LOGIN
# ============================================================

@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        if not validate_csrf_token():
            flash("Invalid or missing security token. Please refresh the page and try again.", "error")
            return render_template("login.html")

        username = request.form.get("username", "").strip()

        password = request.form.get("password", "")

        # ----------------------------------------------------
        # Basic validation
        # ----------------------------------------------------

        if not username or not password:
            flash(
                "Please enter your username and password.",
                "error"
            )
            return render_template("login.html")

        client_ip = request.remote_addr or ""

        # ----------------------------------------------------
        # Stage 3 — Temporary lockout check (BEFORE verification)
        # ----------------------------------------------------

        if database_manager.check_login_lockout(username, client_ip):
            flash(
                "Too many failed login attempts. Please try again in 15 minutes.",
                "error"
            )
            return render_template("login.html")

        # ----------------------------------------------------
        # Verify credentials using existing database system
        # ----------------------------------------------------

        res = database_manager.verify_user(
            username,
            password
        )

        role = res[0] if isinstance(res, tuple) else res
        status = res[1] if isinstance(res, tuple) and len(res) > 1 else ("SUCCESS" if role else "INVALID")

        if role:

            # ------------------------------------------------
            # Successful login: Clear failed attempts for username + IP
            # ------------------------------------------------
            database_manager.clear_failed_login_attempts(username, client_ip)
            database_manager.record_login_attempt(username, client_ip, success=True)

            # ------------------------------------------------
            # Store authentication information
            # ------------------------------------------------

            session["username"] = username
            session["role"] = role

            # ------------------------------------------------
            # Load existing profile information
            # ------------------------------------------------

            profile = (
                database_manager.get_profile(username)
                or {}
            )

            session["full_name"] = (
                profile.get("name")
                or profile.get("full_name")
                or username
            )

            # ------------------------------------------------
            # app.py handles role-based routing
            # ------------------------------------------------

            return redirect(url_for("index"))

        # ----------------------------------------------------
        # Invalid credentials / status blocked: Record failed attempt
        # ----------------------------------------------------

        database_manager.record_login_attempt(username, client_ip, success=False)

        if database_manager.check_login_lockout(username, client_ip):
            flash(
                "Too many failed login attempts. Please try again in 15 minutes.",
                "error"
            )
        elif status == "PENDING":
            flash(
                "Your account is pending administrator approval (reviews typically take up to 12 hours). Please try again after approval.",
                "error"
            )
        elif status == "REJECTED":
            flash(
                "Your application for a provider account was not approved by an administrator. Please contact support.",
                "error"
            )
        elif status == "DISABLED":
            flash(
                "Your account has been deactivated. Please contact an administrator.",
                "error"
            )
        else:
            flash(
                "Invalid username or password.",
                "error"
            )

    return render_template("login.html")


# ============================================================
# REGISTRATION
# ============================================================

@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    # --------------------------------------------------------
    # Public registration roles
    #
    # Admin is intentionally excluded.
    # Admin can only log in using the existing admin account.
    # --------------------------------------------------------

    ALLOWED_PUBLIC_ROLES = {
        "Student",
        "Counselor",
        "Mentor",
    }

    if request.method == "POST":

        if not validate_csrf_token():
            flash("Invalid or missing security token. Please refresh the page and try again.", "error")
            return render_template("register.html")

        username = request.form.get(

            "username",
            ""
        ).strip()

        password = request.form.get(
            "password",
            ""
        )

        full_name = request.form.get(
            "full_name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip()

        role_raw = request.form.get(
            "role",
            "Student"
        ).strip()
        role_map = {
            "counselor": "Counselor",
            "mentor": "Mentor",
            "student": "Student",
        }
        role = role_map.get(role_raw.lower(), role_raw.capitalize())

        # ----------------------------------------------------
        # Required fields
        # ----------------------------------------------------

        if not full_name:
            flash(
                "Full name is required.",
                "error"
            )
            return render_template("register.html")

        if not email:
            flash(
                "Email address is required.",
                "error"
            )
            return render_template("register.html")

        if not username:
            flash(
                "Username is required.",
                "error"
            )
            return render_template("register.html")

        if not password:
            flash(
                "Password is required.",
                "error"
            )
            return render_template("register.html")

        # ----------------------------------------------------
        # Password validation
        # ----------------------------------------------------

        if len(password) < 6:
            flash(
                "Password must contain at least 6 characters.",
                "error"
            )
            return render_template("register.html")

        # ----------------------------------------------------
        # Role security
        # ----------------------------------------------------

        if role not in ALLOWED_PUBLIC_ROLES:
            flash(
                "That role cannot be registered publicly. "
                "Please contact an administrator.",
                "error"
            )
            return render_template("register.html")

        # ----------------------------------------------------
        # Prevent Admin username registration
        # ----------------------------------------------------

        if username.lower() == "admin":
            flash(
                "That username is reserved.",
                "error"
            )
            return render_template("register.html")

        # ----------------------------------------------------
        # Create account
        # ----------------------------------------------------

        success = database_manager.register_user(
            username,
            password,
            role,
            full_name,
            email,
        )

        if success:

            if role in ("Counselor", "Mentor"):
                session.clear()
                flash(
                    "Registration submitted! Your account is pending administrator approval (reviews typically take up to 12 hours). You can log in once approved.",
                    "success"
                )
                return redirect(url_for("auth.login"))

            # Log newly registered Student in immediately.
            session["username"] = username
            session["role"] = role
            session["full_name"] = full_name

            flash(
                "Registration successful. "
                "Please complete your profile setup.",
                "success"
            )

            return redirect(
                url_for("auth.profile_setup")
            )

        # ----------------------------------------------------
        # Registration failed
        # ----------------------------------------------------

        flash(
            "That username is already taken.",
            "error"
        )

    return render_template("register.html")


# ============================================================
# PROFILE SETUP
# ============================================================

@auth_bp.route(
    "/profile-setup",
    methods=["GET", "POST"]
)
@login_required()
def profile_setup():

    username = session.get("username")
    role = session.get(
        "role",
        "Student"
    )

    # --------------------------------------------------------
    # Admin should never use Profile Setup
    # --------------------------------------------------------

    if role == "Admin":
        return redirect(url_for("index"))

    # ========================================================
    # SAVE PROFILE SETUP
    # ========================================================

    if request.method == "POST":

        if not validate_csrf_token():
            flash("Invalid or missing security token. Please refresh the page and try again.", "error")
            return render_template(
                "profile_setup.html",
                role=role,
                profile=request.form,
            )

        name = request.form.get(

            "name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip()

        department = request.form.get(
            "department",
            ""
        ).strip()

        year_of_study = request.form.get(
            "year_of_study",
            ""
        ).strip()

        skill = request.form.get(
            "skill",
            ""
        ).strip()

        bio = request.form.get(
            "bio",
            ""
        ).strip()

        # ----------------------------------------------------
        # Required fields
        # ----------------------------------------------------

        if not name or not email:

            flash(
                "Please enter your name and email.",
                "error"
            )

            return render_template(
                "profile_setup.html",
                role=role,
                profile=request.form,
            )

        # ----------------------------------------------------
        # Save using existing profile system
        # ----------------------------------------------------

        database_manager.update_profile(
            username,
            name=name,
            skill=skill or role,
            mood=5,
            bio=bio,
            email=email,
            department=department,
            year=year_of_study,
        )

        # Keep session name synchronized
        session["full_name"] = name

        flash(
            "Profile setup completed successfully!",
            "success"
        )

        # ----------------------------------------------------
        # Send user to the correct dashboard
        # ----------------------------------------------------

        if role == "Counselor":
            return redirect(
                url_for("counselor.dashboard")
            )

        if role == "Mentor":
            return redirect(
                url_for("mentor.dashboard")
            )

        # Student
        return redirect(
            url_for("student.dashboard")
        )

    # ========================================================
    # SHOW PROFILE SETUP PAGE
    # ========================================================

    profile = (
        database_manager.get_profile(username)
        or {}
    )

    return render_template(
        "profile_setup.html",
        role=role,
        profile=profile,
    )


# ============================================================
# LOGOUT
# ============================================================

@auth_bp.route("/logout")
def logout():

    session.clear()

    return redirect(
        url_for("auth.login")
    )


# ============================================================
# STAGE 2 — FORGOT PASSWORD (OTP)
# ============================================================

@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":
        if not validate_csrf_token():
            flash("Invalid or missing security token. Please refresh the page and try again.", "error")
            return render_template("forgot_password.html")

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()

        status, result = database_manager.verify_user_for_reset(username, email)

        if status != "OK":
            flash(result, "error")
            return render_template("forgot_password.html")

        # Account & email verified matching and active
        user = result
        uname = user["username"]
        uemail = user["email"]

        status_otp, otp_code, reset_session_token = database_manager.create_password_reset_otp(uname, uemail)

        if status_otp == "COOLDOWN":
            flash("Please wait at least 60 seconds before requesting another OTP.", "error")
            return render_template("forgot_password.html")

        # Send OTP via email_service (or dev console fallback)
        send_otp_email(uemail, otp_code)

        # Store reset session identifiers in session for verification phase
        session["reset_session_token"] = reset_session_token
        session["reset_email"] = uemail
        session["reset_username"] = uname

        flash("Account verified. A 6-digit OTP verification code has been sent.", "info")
        return redirect(url_for("auth.verify_otp"))

    return render_template("forgot_password.html")


# ============================================================
# STAGE 2 — VERIFY OTP
# ============================================================

@auth_bp.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():

    email = session.get("reset_email", "")
    reset_session_token = session.get("reset_session_token")

    if request.method == "POST":
        if not validate_csrf_token():
            flash("Invalid or missing security token. Please refresh the page and try again.", "error")
            return render_template("verify_otp.html", email=email)

        submitted_otp = request.form.get("otp", "").strip()

        if not reset_session_token:
            flash("Session expired. Please request a new password reset OTP.", "error")
            return redirect(url_for("auth.forgot_password"))

        status, msg_or_user = database_manager.verify_password_reset_otp(reset_session_token, submitted_otp)

        if status == "SUCCESS":
            session["otp_verified_token"] = reset_session_token
            flash("OTP verified successfully. Please enter your new password.", "success")
            return redirect(url_for("auth.reset_password", token=reset_session_token))

        flash(msg_or_user, "error")
        return render_template("verify_otp.html", email=email)

    return render_template("verify_otp.html", email=email)


# ============================================================
# STAGE 2 — RESEND OTP
# ============================================================

@auth_bp.route("/resend-otp", methods=["POST"])
def resend_otp():

    if not validate_csrf_token():
        flash("Invalid or missing security token. Please refresh the page and try again.", "error")
        return redirect(url_for("auth.verify_otp"))

    username = session.get("reset_username", "")
    email = session.get("reset_email", "")

    if username and email:
        status, result = database_manager.verify_user_for_reset(username, email)
        if status == "OK":
            status_otp, otp_code, reset_session_token = database_manager.create_password_reset_otp(username, email)

            if status_otp == "COOLDOWN":
                flash("Please wait at least 60 seconds before requesting another OTP.", "error")
                return redirect(url_for("auth.verify_otp"))

            send_otp_email(email, otp_code)
            session["reset_session_token"] = reset_session_token
            flash("A new 6-digit OTP verification code has been sent to your email.", "info")
            return redirect(url_for("auth.verify_otp"))

    flash("Session expired or invalid. Please start the password reset process again.", "error")
    return redirect(url_for("auth.forgot_password"))


# ============================================================
# STAGE 2 — RESET PASSWORD
# ============================================================

@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):

    if request.method == "POST":
        if not validate_csrf_token():
            flash("Invalid or missing security token. Please refresh the page and try again.", "error")
            return render_template("reset_password.html", invalid=False, token=token)

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not password:
            flash("Please enter a new password.", "error")
            return render_template("reset_password.html", invalid=False, token=token)

        if password != confirm_password:
            flash("Passwords do not match. Please try again.", "error")
            return render_template("reset_password.html", invalid=False, token=token)

        if len(password) < 6:
            flash("Password must contain at least 6 characters.", "error")
            return render_template("reset_password.html", invalid=False, token=token)

        # Attempt reset using OTP session token first
        success = database_manager.reset_password_with_otp_session(token, password)

        # Fallback to Stage 1 reset token if Stage 1 link was used
        if not success:
            success = database_manager.reset_user_password(token, password)

        if success:
            session.pop("reset_session_token", None)
            session.pop("reset_email", None)
            session.pop("otp_verified_token", None)
            flash("Your password has been reset successfully. Please log in with your new password.", "success")
            return redirect(url_for("auth.login"))

        flash("This password reset link or OTP session is invalid or has expired. Please request a new one.", "error")
        return render_template("reset_password.html", invalid=True, token=token)

    return render_template("reset_password.html", invalid=False, token=token)
