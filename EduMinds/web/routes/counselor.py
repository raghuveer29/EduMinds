"""Counselor blueprint — view requests, accept/reject, chat with students."""
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for, flash

import database_manager
from core import risk_engine
from web.routes.auth import login_required

counselor_bp = Blueprint("counselor", __name__)


def _me():
    return session.get("username")


@counselor_bp.route("/dashboard")
@login_required(role="Counselor")
def dashboard():
    pending = database_manager.get_pending_requests()
    mine = database_manager.get_counselor_requests(_me())
    
    from controllers import appointment_service
    from datetime import datetime
    all_appts = appointment_service.get_provider_dashboard_appointments(_me())
    booked = [a for a in all_appts if a.get('status') == 'booked']
    today_str = datetime.now().strftime("%Y-%m-%d")
    today_appts = []
    
    for a in booked:
        try:
            st = datetime.strptime(a['start_time'], "%H:%M")
            et = datetime.strptime(a['end_time'], "%H:%M")
            a['display_start_time'] = st.strftime("%I:%M %p")
            a['display_end_time'] = et.strftime("%I:%M %p")
        except ValueError:
            a['display_start_time'] = a['start_time']
            a['display_end_time'] = a['end_time']
            
        if a.get('appointment_date') == today_str:
            today_appts.append(a)
            
    # Calculate unique active assigned students from accepted requests
    assigned_students = set(r.get('student_username') for r in mine if r.get('student_username'))
    assigned_count = len(assigned_students)
    
    return render_template(
        "counselor/dashboard.html",
        pending=pending,
        mine=mine,
        booked=booked,
        today_appts=today_appts,
        today_count=len(today_appts),
        assigned_count=assigned_count
    )


@counselor_bp.route("/request/<int:request_id>/accept", methods=["POST"])
@login_required(role="Counselor")
def accept(request_id):
    counselor_username = _me()
    database_manager.accept_request(request_id, counselor_username)
    
    req = database_manager.get_request_by_id(request_id)
    if req and req.get("student_username"):
        from controllers.chat_service import get_or_create_conversation
        res = get_or_create_conversation(
            student_username=req["student_username"], 
            provider_username=counselor_username, 
            provider_type="Counselor", 
            requesting_username=counselor_username
        )
        
        # Send notification to student
        from controllers.notification_service import create_notification
        
        # Use the conversation redirect URL if available, else fallback
        chat_url = f"/chat/redirect/{res.get('conversation_id')}" if res and res.get('success') else "/student/counselors"

        create_notification(
            recipient_username=req["student_username"],
            title="Counselor Request Accepted",
            message=f"{counselor_username} accepted your counseling request.",
            notification_type="request_accepted",
            sender_username=counselor_username,
            reference_id=request_id,
            action_url=chat_url
        )
        
    return jsonify({"ok": True})


@counselor_bp.route("/request/<int:request_id>/reject", methods=["POST"])
@login_required(role="Counselor")
def reject(request_id):
    req = database_manager.get_request_by_id(request_id)
    database_manager.reject_request(request_id)
    
    if req and req.get("student_username"):
        from controllers.notification_service import create_notification
        create_notification(
            recipient_username=req["student_username"],
            title="Counselor Request Rejected",
            message=f"{session['username']} could not accept your request at this time.",
            notification_type="request_rejected",
            sender_username=session['username'],
            reference_id=request_id,
            action_url="/student/counselors"
        )
        
    return jsonify({"ok": True})


@counselor_bp.route("/chat", defaults={"request_id": 0})
@counselor_bp.route("/chat/<int:request_id>")
@login_required(role="Counselor")
def chat(request_id=0):
    username = _me()
    from db.appointment_repository import get_appointments_for_provider
    appts = get_appointments_for_provider(username)
    accepted = [a for a in appts if a.get('status') == 'accepted']
    if accepted:
        return redirect(f"/chat/session/{accepted[0]['id']}")
    return redirect("/appointments/manage")


@counselor_bp.route("/chat/<int:request_id>/send", methods=["POST"])
@login_required(role="Counselor")
def chat_send(request_id):
    payload = request.get_json(silent=True) or {}
    msg = (payload.get("message") or "").strip()
    if not msg:
        return jsonify({"error": "empty"}), 400
    database_manager.send_human_chat(request_id, _me(), msg)
    return jsonify({"ok": True})


# ── FIX: polling endpoint so counselor chat stays in sync with student ──
@counselor_bp.route("/chat/<int:request_id>/messages", methods=["GET"])
@login_required(role="Counselor")
def chat_messages(request_id):
    """Returns messages for a request, optionally filtered by ?since=<timestamp>."""
    since = request.args.get("since")
    history = database_manager.get_human_chat(request_id, limit=200)
    if since:
        history = [m for m in history if m["timestamp"] > since]
    return jsonify({"messages": history})


@counselor_bp.route("/student/<username>/risk")
@login_required(role="Counselor")
def student_risk(username):
    return jsonify(risk_engine.compute_risk_score(username))


# ───────────────── PROFILE ─────────────────
@counselor_bp.route("/profile", methods=["GET", "POST"])
@login_required(role="Counselor")
def profile():
    username = _me()
    if request.method == "POST":
        database_manager.update_profile(
            username,
            name=request.form.get("name", "").strip(),
            skill=request.form.get("skill", "Counselor").strip(),
            mood=int(request.form.get("mood", 5) or 5),
            bio=request.form.get("bio", "").strip(),
            email=request.form.get("email", "").strip(),
            department=request.form.get("department", "").strip(),
            year=request.form.get("year_of_study", "").strip(),
        )
        flash("Profile updated.", "success")
        return redirect(url_for("counselor.profile"))
    return render_template("counselor/profile.html", profile=database_manager.get_profile(username))
