from flask import Blueprint, render_template, redirect, url_for, request, session, flash
import database_manager
from web.routes.auth import login_required

emergency_bp = Blueprint("emergency", __name__)

@emergency_bp.route("/login", methods=["GET", "POST"])
def login():
    if "username" in session and session.get("role") == "EmergencyCounselor":
        return redirect(url_for("emergency.dashboard"))
        
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        
        if not username or not password:
            flash("Please enter your username and password.", "error")
            return render_template("login.html", hide_register=True, role_title="Emergency Responder")
            
        res = database_manager.verify_user(username, password)
        role = res[0] if isinstance(res, tuple) else res
        if role:
            session["username"] = username
            session["role"] = role
            profile = database_manager.get_profile(username) or {}
            session["full_name"] = profile.get("name") or profile.get("full_name") or username
            
            if role == "EmergencyCounselor":
                return redirect(url_for("emergency.dashboard"))
            else:
                return redirect(url_for("index"))
                
        flash("Invalid username or password.", "error")
        
    return render_template("login.html", hide_register=True, role_title="Emergency Responder")

@emergency_bp.route("/dashboard")
@login_required(role="EmergencyCounselor")
def dashboard():
    conn = database_manager.get_connection()
    c = conn.cursor()
    
    # Waiting sessions: Unassigned emergency conversations
    c.execute("""
        SELECT id, student_username, is_anonymous, anonymous_id, created_at
        FROM conversations 
        WHERE provider_type = 'Emergency' 
          AND provider_username = 'SYSTEM_EMERGENCY'
          AND emergency_responder_username IS NULL
          AND session_ended != 1
        ORDER BY created_at DESC
    """)
    waiting_sessions = [dict(row) for row in c.fetchall()]
    
    # Active sessions: Assigned to this responder
    c.execute("""
        SELECT id, student_username, is_anonymous, anonymous_id, created_at
        FROM conversations 
        WHERE provider_type = 'Emergency' 
          AND provider_username = 'SYSTEM_EMERGENCY'
          AND emergency_responder_username = ?
          AND session_ended != 1
        ORDER BY created_at DESC
    """, (session["username"],))
    active_sessions = [dict(row) for row in c.fetchall()]
    
    # Lightweight count of saved historical sessions handled by this responder
    c.execute("""
        SELECT COUNT(*) as cnt
        FROM conversations
        WHERE (provider_type = 'Emergency' OR provider_username = 'SYSTEM_EMERGENCY')
          AND emergency_responder_username = ?
          AND save_preference = 'saved'
          AND session_ended = 1
    """, (session["username"],))
    row = c.fetchone()
    history_count = row['cnt'] if row else 0
    
    conn.close()
    
    return render_template("emergency/dashboard.html", waiting=waiting_sessions, active=active_sessions, history_count=history_count)

@emergency_bp.route("/history")
@login_required(role="EmergencyCounselor")
def history():
    from controllers.chat_service import get_counselor_emergency_history
    responder_username = session["username"]
    raw_history = get_counselor_emergency_history(responder_username)
    
    # Group by date for responder
    grouped_map = {}
    for item in raw_history:
        d = item["date"]
        if d not in grouped_map:
            grouped_map[d] = []
        grouped_map[d].append(item)
        
    grouped_history = [{"date": d, "sessions": sessions} for d, sessions in grouped_map.items()]
    return render_template("emergency/history.html", grouped_history=grouped_history)

@emergency_bp.route("/accept/<int:conversation_id>", methods=["POST"])
@login_required(role="EmergencyCounselor")
def accept_session(conversation_id):
    import logging
    from controllers.chat_service import accept_emergency_session

    result = accept_emergency_session(conversation_id, session["username"])
    if result.get("success"):
        if result.get("message_id") and result.get("student_username"):
            try:
                from sockets.chat_events import socketio
                socketio.emit(
                    "new_message",
                    {
                        "id": result["message_id"],
                        "conversation_id": conversation_id,
                        "sender_username": "SYSTEM_EMERGENCY",
                        "sender_name": "Emergency System",
                        "content": result["content"],
                        "message_type": "system",
                        "status": "delivered",
                    },
                    room=result["student_username"],
                )
            except Exception as e:
                logging.getLogger(__name__).warning(
                    "Failed to emit acceptance notification for conversation %s: %s",
                    conversation_id,
                    e,
                )
        flash("Emergency session accepted.", "success")
    else:
        flash(result.get("error") or "Session is no longer available or not an emergency session.", "error")

    return redirect(url_for("emergency.dashboard"))

@emergency_bp.route("/chat/<int:conversation_id>")
@login_required(role="EmergencyCounselor")
def responder_chat(conversation_id):
    """Emergency Counselor opens an accepted emergency session."""
    from db import chat_repository as repo
    from controllers.chat_service import is_authorized, get_messages
    responder_username = session["username"]

    conv = repo.get_conversation_by_id(conversation_id)
    if not conv or not is_authorized(conv, responder_username):
        flash("Unable to access this emergency session.", "error")
        return redirect(url_for("emergency.dashboard"))

    if conv.get("provider_type") != "Emergency":
        flash("This is not an emergency session.", "error")
        return redirect(url_for("emergency.dashboard"))

    history_res = get_messages(conversation_id, responder_username, limit=200)
    if not history_res.get("success"):
        flash("Unable to access this emergency session.", "error")
        return redirect(url_for("emergency.dashboard"))

    return render_template(
        "emergency/responder_chat.html",
        conversation=conv,
        messages=history_res.get("messages", []),
    )
