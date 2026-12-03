"""Mentor blueprint — view requests, accept/reject, chat with students."""
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for, flash

import database_manager
from web.routes.auth import login_required

mentor_bp = Blueprint("mentor", __name__)


def _me():
    return session.get("username")


@mentor_bp.route("/dashboard")
@login_required(role="Mentor")
def dashboard():
    pending = database_manager.get_pending_mentor_requests(_me())
    mine = database_manager.get_mentor_accepted_requests(_me())
    
    from controllers import appointment_service
    from datetime import datetime
    all_appts = appointment_service.get_provider_dashboard_appointments(_me())
    booked = [a for a in all_appts if a['status'] == 'booked']
    for a in booked:
        try:
            st = datetime.strptime(a['start_time'], "%H:%M")
            et = datetime.strptime(a['end_time'], "%H:%M")
            a['display_start_time'] = st.strftime("%I:%M %p")
            a['display_end_time'] = et.strftime("%I:%M %p")
        except ValueError:
            a['display_start_time'] = a['start_time']
            a['display_end_time'] = a['end_time']
            
    live_sessions = database_manager.get_mentor_sessions(_me())
    return render_template("mentor/dashboard.html", pending=pending, mine=mine, booked=booked, live_sessions=live_sessions, all_appts=all_appts)


@mentor_bp.route("/request/<int:request_id>/accept", methods=["POST"])
@login_required(role="Mentor")
def accept(request_id):
    mentor_username = _me()
    database_manager.accept_mentor_request(request_id)
    
    req = database_manager.get_mentor_request_by_id(request_id)
    if req and req.get("student_username"):
        student_user = req["student_username"]
        # Find matching pending appointment
        from db.appointment_repository import get_appointments_for_provider, update_appointment_status
        appts = get_appointments_for_provider(mentor_username)
        target_appt = next(
            (a for a in appts if a.get("student_username") == student_user and (a.get("provider_type") or "").strip().lower() == "mentor" and a.get("status") in ("pending", "booked")),
            None
        )
        
        appt_id = None
        if target_appt:
            appt_id = target_appt["id"]
            update_appointment_status(appt_id, "accepted")
        else:
            # Check for existing accepted appt
            accepted_appt = next(
                (a for a in appts if a.get("student_username") == student_user and (a.get("provider_type") or "").strip().lower() == "mentor" and a.get("status") == "accepted"),
                None
            )
            if accepted_appt:
                appt_id = accepted_appt["id"]

        from controllers.chat_service import get_or_create_conversation
        res = get_or_create_conversation(
            student_username=student_user, 
            provider_username=mentor_username, 
            provider_type="Mentor", 
            requesting_username=mentor_username,
            appointment_id=appt_id
        )
        
        # Send notification to student
        from controllers.notification_service import create_notification
        chat_url = f"/chat/session/{appt_id}" if appt_id else (f"/chat/redirect/{res.get('conversation_id')}" if res and res.get('success') else "/student/mentors")

        create_notification(
            recipient_username=student_user,
            title="Mentoring Request Accepted",
            message=f"{mentor_username} accepted your mentoring request.",
            notification_type="request_accepted",
            sender_username=mentor_username,
            reference_id=request_id,
            action_url=chat_url
        )
        
    return jsonify({"ok": True})


@mentor_bp.route("/request/<int:request_id>/reject", methods=["POST"])
@login_required(role="Mentor")
def reject(request_id):
    mentor_username = _me()
    req = database_manager.get_mentor_request_by_id(request_id)
    database_manager.reject_mentor_request(request_id)
    
    if req and req.get("student_username"):
        student_user = req["student_username"]
        from db.appointment_repository import get_appointments_for_provider, update_appointment_status
        appts = get_appointments_for_provider(mentor_username)
        target_appt = next(
            (a for a in appts if a.get("student_username") == student_user and (a.get("provider_type") or "").strip().lower() == "mentor" and a.get("status") in ("pending", "booked")),
            None
        )
        if target_appt:
            update_appointment_status(target_appt["id"], "rejected")

        from controllers.notification_service import create_notification
        create_notification(
            recipient_username=student_user,
            title="Mentoring Request Rejected",
            message=f"{session['username']} could not accept your request at this time.",
            notification_type="request_rejected",
            sender_username=session['username'],
            reference_id=request_id,
            action_url="/student/mentors"
        )
        
    return jsonify({"ok": True})


@mentor_bp.route("/chat", defaults={"request_id": 0})
@mentor_bp.route("/chat/<int:request_id>")
@login_required(role="Mentor")
def chat(request_id=0):
    mentor_username = _me()
    from db.appointment_repository import get_appointments_for_provider
    appts = get_appointments_for_provider(mentor_username)
    # Only show accepted mentor appointments
    accepted = [
        a for a in appts
        if (a.get('provider_type') or '').strip().lower() == 'mentor'
        and a.get('status') == 'accepted'
    ]
    if accepted:
        return redirect(f"/chat/session/{accepted[0]['id']}")
    return redirect("/appointments/manage")


@mentor_bp.route("/chat/<int:request_id>/send", methods=["POST"])
@login_required(role="Mentor")
def chat_send(request_id):
    payload = request.get_json(silent=True) or {}
    msg = (payload.get("message") or "").strip()
    if not msg:
        return jsonify({"error": "empty"}), 400
    database_manager.send_human_chat(request_id, _me(), msg)
    return jsonify({"ok": True})


@mentor_bp.route("/chat/<int:request_id>/messages", methods=["GET"])
@login_required(role="Mentor")
def chat_messages(request_id):
    since = request.args.get("since")
    history = database_manager.get_human_chat(request_id, limit=200)
    if since:
        history = [m for m in history if m["timestamp"] > since]
    return jsonify({"messages": history})


# ───────────────── PROFILE ─────────────────
@mentor_bp.route("/profile", methods=["GET", "POST"])
@login_required(role="Mentor")
def profile():
    username = _me()
    if request.method == "POST":
        database_manager.update_profile(
            username,
            name=request.form.get("name", "").strip(),
            skill=request.form.get("skill", "Mentor").strip(),
            mood=int(request.form.get("mood", 5) or 5),
            bio=request.form.get("bio", "").strip(),
            email=request.form.get("email", "").strip(),
            department=request.form.get("department", "").strip(),
            year=request.form.get("year_of_study", "").strip(),
        )
        flash("Profile updated.", "success")
        return redirect(url_for("mentor.profile"))
    return render_template("mentor/profile.html", profile=database_manager.get_profile(username))


# ── Sprint 7: Live Mentor Session Routes ────────────────────────────────────
import uuid

@mentor_bp.route("/live_session/create", methods=["GET", "POST"])
@login_required(role="Mentor")
def live_session_create():
    username = _me()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        topic = request.form.get("topic", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "General").strip()
        session_date = request.form.get("session_date", "").strip()
        start_time = request.form.get("start_time", "").strip()
        duration = request.form.get("duration", "").strip()
        
        invited_students = request.form.getlist("students")
        limit_val = request.form.get("participant_limit", "5")
        try:
            participant_limit = int(limit_val)
        except ValueError:
            participant_limit = 5

        if not title or not topic or not session_date or not start_time:
            flash("Please fill in all required fields.", "error")
            students = [u for u in database_manager.get_all_users() if u["role"] == "Student" and u["is_active"]]
            return render_template("mentor/live_session_create.html", students=students)

        # Create session
        meeting_id = uuid.uuid4().hex
        session_id = database_manager.create_live_session(
            meeting_id=meeting_id,
            mentor_username=username,
            title=title,
            topic=topic,
            description=description,
            academic_category=category,
            session_date=session_date,
            start_time=start_time,
            end_time_or_duration=duration,
            participant_limit=participant_limit
        )

        if session_id:
            # Invite selected students
            from controllers.notification_service import create_notification
            for student in invited_students:
                database_manager.add_session_participant(session_id, student)
                # Send notification
                create_notification(
                    recipient_username=student,
                    title="Live Mentoring Invitation",
                    message=f"Mentor {username} invited you to join the live session: '{title}' on {session_date} at {start_time}.",
                    notification_type="live_session_invite",
                    sender_username=username,
                    reference_id=session_id,
                    action_url=url_for("student.live_sessions_list", _external=False)
                )
            
            flash("Live mentoring session created and invitations sent!", "success")
            return redirect(url_for("mentor.dashboard"))
        else:
            flash("Failed to create live session. Please try again.", "error")
            
    students = [u for u in database_manager.get_all_users() if u["role"] == "Student" and u["is_active"]]
    return render_template("mentor/live_session_create.html", students=students)


@mentor_bp.route("/live_session/room/<meeting_id>")
@login_required(role="Mentor")
def live_session_room(meeting_id):
    username = _me()
    session_data = database_manager.get_live_session_by_meeting_id(meeting_id)
    if not session_data:
        flash("Live mentoring session not found.", "error")
        return redirect(url_for("mentor.dashboard"))

    if session_data["mentor_username"] != username:
        flash("You are not authorized to host this session.", "error")
        return redirect(url_for("mentor.dashboard"))

    if session_data["status"] == "completed":
        flash("This live mentoring session has already ended.", "warning")
        return redirect(url_for("mentor.dashboard"))

    # Update session status to active if it was scheduled
    if session_data["status"] == "scheduled":
        database_manager.update_live_session_status(meeting_id, "active")
        session_data["status"] = "active"

    messages = database_manager.get_live_session_messages(session_data["id"])
    return render_template(
        "live_session_room.html",
        session_data=session_data,
        is_host=True,
        username=username,
        messages=messages
    )


@mentor_bp.route("/live_session/room/<meeting_id>/end", methods=["POST"])
@login_required(role="Mentor")
def live_session_end(meeting_id):
    username = _me()
    session_data = database_manager.get_live_session_by_meeting_id(meeting_id)
    if not session_data or session_data["mentor_username"] != username:
        flash("Unauthorized action.", "error")
        return redirect(url_for("mentor.dashboard"))

    database_manager.update_live_session_status(meeting_id, "completed")
    
    # Broadcast session end via Socket.IO
    from sockets import socketio
    socketio.emit("session_ended", {"meeting_id": meeting_id}, room=f"session_{meeting_id}")
    
    flash("Live mentoring session ended successfully.", "success")
    return redirect(url_for("mentor.dashboard"))
