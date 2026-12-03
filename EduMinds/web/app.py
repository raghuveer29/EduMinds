import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# SimpleWebSocketWSGI monkey patch removed for testing



"""
EduMinds AI – Flask Web Frontend
Wraps the existing CustomTkinter app's Python backend (ai_engine, risk_engine,
database_manager, camera_emotion, semantic_retriever) with a modern web UI.

Run from the project root (the folder that contains main.py and ai_engine.py):
    python -m web.app

Then open http://127.0.0.1:5000

The Tkinter desktop app remains fully functional — `python main.py` still works.
"""
import os
import sys
import secrets
from datetime import timedelta
from flask import Flask, redirect, url_for, session

# Ensure the parent EduMinds folder (with ai_engine.py, database_manager.py, ...)
# is on sys.path so we can `import database_manager` etc. unchanged.
PARENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

import database_manager  # noqa: E402  (existing backend module — UNCHANGED)


def get_csrf_token():
    """Generates or retrieves a 32-byte CSPRNG token stored in Flask session."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def create_app():
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    secret = os.environ.get("EDUMINDS_SECRET")
    if not secret:
        raise ValueError("EDUMINDS_SECRET environment variable is missing. Cannot start application securely.")
    app.config["SECRET_KEY"] = secret
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB upload cap

    # Stage 4 — Session Hardening Configuration
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = (
        os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

    # Initialise DB (idempotent — uses existing SQLite at eduminds.db)
    database_manager.init_db()

    # Register CSRF token helper in Jinja globals (Stage 5)
    app.jinja_env.globals["csrf_token"] = get_csrf_token

    # Register topic & relative time normalizer Jinja filters for presentation layer
    from ai.topic_normalizer import normalize_topic_name
    from ai.time_normalizer import format_relative_time
    app.jinja_env.filters["format_topic"] = normalize_topic_name
    app.jinja_env.globals["normalize_topic_name"] = normalize_topic_name
    app.jinja_env.filters["relative_time"] = format_relative_time
    app.jinja_env.filters["humanize_time"] = format_relative_time
    app.jinja_env.globals["format_relative_time"] = format_relative_time

    from db.user_repository import is_emergency_responder
    app.jinja_env.globals["is_emergency_responder"] = is_emergency_responder

    # Register blueprints
    from web.routes.auth import auth_bp
    from web.routes.student import student_bp
    from web.routes.counselor import counselor_bp
    from web.routes.mentor import mentor_bp
    from web.routes.admin import admin_bp
    from web.routes.appointments import appointments_bp
    from web.routes.chat import chat_bp
    from web.routes.notifications import notifications_bp
    from web.routes.emergency import emergency_bp
    from web.routes.guide import guide_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp, url_prefix="/student")
    app.register_blueprint(counselor_bp, url_prefix="/counselor")
    app.register_blueprint(mentor_bp, url_prefix="/mentor")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(emergency_bp, url_prefix="/emergency")
    app.register_blueprint(appointments_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(guide_bp)
    
    from sockets import init_sockets
    init_sockets(app)

    # Camera Emotion API (optional — requires OpenCV / camera_emotion module)
    try:
        from ai.vision.emotion_api import emotion_api_bp
        app.register_blueprint(emotion_api_bp)  # serves /api/emotion
    except Exception as e:
        print(f"[App] emotion_api not loaded: {e} (camera features disabled)")

    # ── NEW: AI Learning + Counselor + Roadmap API (no conflict with existing routes)
    from web.routes.ai_api import ai_api_bp
    app.register_blueprint(ai_api_bp)

    # ── Sprint 4.0: AI Mentor API
    from web.routes.mentor_ai import mentor_ai_bp
    app.register_blueprint(mentor_ai_bp)

    @app.after_request
    def add_security_headers(response):
        """
        Prevent browser Back/Forward Cache from displaying protected pages
        after logout (AUTH-06 fix).
        """
        if "text/html" in response.headers.get("Content-Type", ""):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    @app.route("/")
    def index():
        if "username" in session:
            username = session["username"]
            user_status = database_manager.get_user_approval_status(username)
            status_str = (user_status.get("approval_status") or "").strip().lower() if user_status else ""
            if not user_status or not user_status.get("is_active") or status_str != "approved":
                session.clear()
                return redirect(url_for("auth.login"))

            role = session.get("role", "Student")
            if role == "Admin":
                return redirect(url_for("admin.dashboard"))
            if role == "Counselor":
                return redirect(url_for("counselor.dashboard"))
            if role == "Mentor":
                return redirect(url_for("mentor.dashboard"))
            if role == "EmergencyCounselor":
                return redirect(url_for("emergency.dashboard"))
            return redirect(url_for("student.dashboard"))
        return redirect(url_for("auth.login"))

    return app


app = create_app()

if __name__ == "__main__":
    from sockets import socketio
    socketio.run(app, host="127.0.0.1", port=5000, debug=True, use_reloader=False, allow_unsafe_werkzeug=True)
