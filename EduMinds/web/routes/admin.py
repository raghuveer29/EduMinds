"""Admin blueprint — users, resources, system stats."""
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash

import database_manager
from web.routes.auth import login_required, validate_csrf_token

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/dashboard")
@login_required(role="Admin")
def dashboard():
    # Use get_dashboard_counts for reliable role-insensitive counts
    conn = database_manager.get_connection()
    total_users, students, counselors, ai_chats = database_manager.get_dashboard_counts(conn)
    conn.close()

    # Extended stats (mood_logs, sessions, avg_mood, risk buckets)
    stats = database_manager.get_admin_stats()
    # Inject the four headline counts so template variables match
    stats["total_users"]      = total_users
    stats["total_students"]   = students
    stats["total_counselors"] = counselors
    stats["total_chats"]      = ai_chats

    resources = database_manager.get_all_resources()
    return render_template("admin/dashboard.html", stats=stats, resources=resources)

@admin_bp.route("/users")
@login_required(role="Admin")
def users():
    users_list = database_manager.get_all_users(include_system=False)
    return render_template("admin/users.html", users=users_list)


from db.admin_academic_analytics_service import get_student_performance_overview
from db.admin_topic_analytics_service import get_topic_performance_overview
from db.admin_learning_activity_service import get_learning_activity_overview
from db.admin_student_analysis_service import get_all_students_for_select, get_student_analysis
from flask import request

@admin_bp.route("/analytics")
@login_required(role="Admin")
def analytics():
    overview = get_student_performance_overview()
    topic_performance = get_topic_performance_overview()
    learning_activity = get_learning_activity_overview()
    
    # Sprint 8.4.2 - Academic Intervention Backend
    from db.admin_intervention_service import get_academic_intervention_overview
    intervention = get_academic_intervention_overview()
    
    # Sprint 8.2.5 - Individual Student Analysis
    students = get_all_students_for_select()
    selected_student_username = request.args.get('student')
    student_analysis = None
    
    if selected_student_username:
        student_analysis = get_student_analysis(selected_student_username)
        
    return render_template(
        "admin/analytics.html", 
        overview=overview, 
        topic_performance=topic_performance, 
        learning_activity=learning_activity,
        students=students,
        student_analysis=student_analysis,
        selected_student=selected_student_username,
        intervention=intervention
    )


@admin_bp.route("/export/analytics/pdf")
@login_required(role="Admin")
def export_analytics_pdf():
    from services.pdf.admin_analytics_pdf import generate_full_analytics_pdf
    from flask import send_file
    
    pdf_buffer = generate_full_analytics_pdf()
    filename = "eduminds_academic_analytics_report.pdf"
    
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename
    )


@admin_bp.route("/export/student/pdf")
@login_required(role="Admin")
def export_student_pdf():
    from services.pdf.admin_analytics_pdf import generate_student_analytics_pdf
    from flask import send_file
    
    username = request.args.get("student")
    if not username:
        flash("No student selected.", "error")
        return redirect(url_for("admin.analytics"))
        
    # Validate the student exists and is a student
    import database_manager
    conn = database_manager.get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM users WHERE username = ? AND LOWER(role) = 'student'", (username,))
    if not c.fetchone():
        conn.close()
        flash("Invalid student selected.", "error")
        return redirect(url_for("admin.analytics"))
    conn.close()
    
    pdf_buffer = generate_student_analytics_pdf(username)
    filename = f"eduminds_student_{username}_report.pdf"
    
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename
    )


@admin_bp.route("/export/analytics/csv")
@login_required(role="Admin")
def export_analytics_csv():
    import csv, io
    from flask import Response
    
    topic_performance = get_topic_performance_overview()
    topics = topic_performance.get("topics", [])
    
    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(["Topic", "Average Mastery", "Student Count", "Classification"])
    
    for t in topics:
        class_str = "Strong" if t["average_mastery"] >= 70 else ("Needs Attention" if t["average_mastery"] < 50 else "Developing")
        cw.writerow([t["display_name"], f"{t['average_mastery']}%", t["student_count"], class_str])
        
    output = si.getvalue()
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=eduminds_academic_analytics.csv"}
    )


@admin_bp.route("/export/student/csv")
@login_required(role="Admin")
def export_student_csv():
    import csv, io
    from flask import Response
    
    username = request.args.get("student")
    if not username:
        flash("No student selected.", "error")
        return redirect(url_for("admin.analytics"))
        
    import database_manager
    conn = database_manager.get_connection()
    c = conn.cursor()
    c.execute("SELECT full_name FROM users WHERE username = ? AND LOWER(role) = 'student'", (username,))
    row = c.fetchone()
    if not row:
        conn.close()
        flash("Invalid student selected.", "error")
        return redirect(url_for("admin.analytics"))
    full_name = row["full_name"] or username
    conn.close()
    
    student_analysis = get_student_analysis(username)
    recent = student_analysis.get("recent_activity", [])
    
    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(["Student Name", "Username", "Topic", "Mastery", "Practice Result", "Difficulty", "Date"])
    
    for r in recent:
        # Get mastery for this topic
        mastery = "0%"
        for t in student_analysis.get("topics", []):
            if t["display_name"] == r["topic"]:
                mastery = f"{t['average_mastery']}%"
                break
                
        cw.writerow([full_name, username, r["topic"], mastery, r["result"], r["difficulty"], r["date"]])
        
    output = si.getvalue()
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=eduminds_student_{username}_analytics.csv"}
    )
@admin_bp.route("/user/<username>/approve", methods=["POST"])
@login_required(role="Admin")
def approve_user(username):
    if not validate_csrf_token():
        return jsonify({"ok": False, "error": "Invalid CSRF token"}), 400
    ok = database_manager.approve_user(username)
    if ok:
        flash(f"User '{username}' approved successfully.", "success")
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Unable to approve user."}), 400


@admin_bp.route("/user/<username>/reject", methods=["POST"])
@login_required(role="Admin")
def reject_user(username):
    if not validate_csrf_token():
        return jsonify({"ok": False, "error": "Invalid CSRF token"}), 400
    ok = database_manager.reject_user(username)
    if ok:
        flash(f"User '{username}' rejected.", "success")
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Unable to reject user."}), 400


def _check_admin_user_mutation(username):
    """Validate CSRF token and block mutations targeting protected system accounts."""
    if not validate_csrf_token():
        return jsonify({"ok": False, "error": "Invalid CSRF token"}), 400
    user_status = database_manager.get_user_approval_status(username)
    if username == "SYSTEM_EMERGENCY" or (user_status and user_status.get("role") == "system/emergency"):
        return jsonify({"ok": False, "error": "Protected system account cannot be modified or deleted."}), 403
    if not user_status:
        return jsonify({"ok": False, "error": "User not found."}), 404
    return None


@admin_bp.route("/user/<username>/toggle", methods=["POST"])
@login_required(role="Admin")
def toggle_user(username):
    err_resp = _check_admin_user_mutation(username)
    if err_resp:
        return err_resp
    ok = database_manager.toggle_user_active(username)
    if ok:
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Unable to update user status."}), 400


@admin_bp.route("/user/<username>/delete", methods=["POST"])
@login_required(role="Admin")
def delete_user(username):
    err_resp = _check_admin_user_mutation(username)
    if err_resp:
        return err_resp
    ok = database_manager.delete_user(username)
    if ok:
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Unable to delete user."}), 400


@admin_bp.route("/resource/add", methods=["POST"])
@login_required(role="Admin")
def add_resource():
    title = request.form.get("title", "").strip()
    link = request.form.get("link", "").strip()
    category = request.form.get("category", "General").strip()
    description = request.form.get("description", "").strip()
    if title and link:
        database_manager.add_resource(title, link, category, description, added_by="admin")
        flash("Resource added.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/resource/<int:resource_id>/delete", methods=["POST"])
@login_required(role="Admin")
def delete_resource(resource_id):
    database_manager.delete_resource(resource_id)
    return jsonify({"ok": True})


@admin_bp.route("/appointments")
@login_required(role="Admin")
def appointments():
    from flask import request
    # Retrieve query parameters for filtering and search
    provider_type = request.args.get("provider_type", "all")
    status = request.args.get("status", "all")
    date_range = request.args.get("date_range", "all")
    search = request.args.get("search", "").strip()

    filters = {
        "provider_type": provider_type,
        "status": status,
        "date_range": date_range,
        "search": search
    }

    # Fetch appointments using repo
    from db import appointment_repository as appt_repo
    appointments_list = appt_repo.get_all_appointments(filters)

    # Calculate summary metrics (always based on ALL records, unfiltered!)
    all_unfiltered = appt_repo.get_all_appointments()
    total_appts = len(all_unfiltered)
    pending_count = sum(1 for a in all_unfiltered if a["status"] in ["pending", "booked"])
    confirmed_count = sum(1 for a in all_unfiltered if a["status"] == "accepted")
    completed_count = sum(1 for a in all_unfiltered if a["status"] == "completed")
    cancelled_count = sum(1 for a in all_unfiltered if a["status"] in ["cancelled", "rejected"])

    summary = {
        "total": total_appts,
        "pending": pending_count,
        "confirmed": confirmed_count,
        "completed": completed_count,
        "cancelled": cancelled_count
    }

    from flask import session
    return render_template(
        "admin/appointments.html", 
        appointments=appointments_list, 
        summary=summary, 
        filters=filters
    )


@admin_bp.route("/appointments/<int:appointment_id>/status", methods=["POST"])
@login_required(role="Admin")
def update_appointment_status(appointment_id):
    from flask import session
    data = request.form if request.form else (request.json if request.json else {})
    status = data.get("status")
    meeting_link = data.get("meeting_link", "")
    internal_notes = data.get("internal_notes", "")

    if not status:
        return jsonify({"success": False, "error": "Missing status"}), 400

    from controllers import appointment_service
    res = appointment_service.update_status(
        appointment_id=appointment_id,
        status=status,
        requesting_username=session["username"],
        role="Admin",
        meeting_link=meeting_link,
        internal_notes=internal_notes
    )
    return jsonify(res)


@admin_bp.route("/live_sessions")
@login_required(role="Admin")
def live_sessions():
    from db import live_session_repository as ls_repo

    status_filter   = request.args.get("status", "all")
    mentor_filter   = request.args.get("mentor", "all")
    date_range      = request.args.get("date_range", "all")
    search          = request.args.get("search", "").strip()

    filters = {
        "status":     status_filter,
        "mentor":     mentor_filter,
        "date_range": date_range,
        "search":     search,
    }

    sessions_list = ls_repo.get_all_live_sessions(filters)
    all_sessions  = ls_repo.get_all_live_sessions()   # unfiltered for KPIs

    summary = {
        "total":     len(all_sessions),
        "scheduled": sum(1 for s in all_sessions if s["status"] == "scheduled"),
        "active":    sum(1 for s in all_sessions if s["status"] == "active"),
        "completed": sum(1 for s in all_sessions if s["status"] == "completed"),
    }

    mentor_list = ls_repo.get_all_mentor_usernames()   # for filter dropdown

    return render_template(
        "admin/live_sessions.html",
        sessions=sessions_list,
        summary=summary,
        filters=filters,
        mentor_list=mentor_list,
    )


@admin_bp.route("/live_sessions/<int:session_id>/end", methods=["POST"])
@login_required(role="Admin")
def end_live_session(session_id):
    """
    Admin-initiated session end.
    Uses the same update_live_session_status path the mentor room uses.
    Does NOT delete any records.
    """
    from db import live_session_repository as ls_repo

    session_data = ls_repo.get_live_session_by_id(session_id)
    if not session_data:
        return jsonify({"success": False, "error": "Session not found."}), 404

    if session_data["status"] == "completed":
        return jsonify({"success": False, "error": "Session is already completed."}), 400

    ok = ls_repo.update_live_session_status(session_data["meeting_id"], "completed")
    if not ok:
        return jsonify({"success": False, "error": "Failed to update session status."}), 500

    # Best-effort: notify participants via Socket.IO if the session is active in memory
    try:
        from sockets.live_session_events import live_session_presence
        from sockets import socketio
        meeting_id = session_data["meeting_id"]
        if meeting_id in live_session_presence:
            room_name = f"session_{meeting_id}"
            socketio.emit("session_ended", {
                "message": "This session has been ended by the administrator."
            }, room=room_name)
    except Exception:
        pass  # Notification is best-effort; DB update already succeeded

    return jsonify({"success": True})

