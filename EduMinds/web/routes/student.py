"""Student blueprint — chat (counselor + mentor), mood logging, profile, mentors, resources.

Changes vs original
-------------------
* chat_send now reads an optional "emotion" key from the JSON payload.
  - If the frontend sends a camera-detected emotion, that value is used
    instead of the text-based emotion detection for counselor chats.
  - Falls back to ai_engine.detect_emotion(user_msg) when not supplied.
* Everything else is unchanged.
"""
import os
import tempfile
import logging
from datetime import datetime, timedelta
from flask import (
    Blueprint, render_template, request, jsonify, session, redirect, url_for, flash
)

import database_manager
import ai_engine
from core import risk_engine
import config
from web.routes.auth import login_required

logger = logging.getLogger(__name__)

student_bp = Blueprint("student", __name__)


def _current_user():
    return session.get("username")


def _compute_streak(mood_history):
    """Consecutive days (counting back from today) with at least one mood check-in.
    Purely a derived/presentational value — no schema changes, reads mood_logs already fetched.
    """
    if not mood_history:
        return 0
    dates = sorted({m["timestamp"][:10] for m in mood_history if m.get("timestamp")}, reverse=True)
    if not dates:
        return 0
    today = datetime.utcnow().date()
    streak = 0
    for i, d in enumerate(dates):
        expected = (today - timedelta(days=i)).isoformat()
        if d == expected:
            streak += 1
        else:
            break
    return streak


def _calculate_streak_from_dates(active_dates: set[str], today_ist) -> int:
    """Count consecutive active calendar days backwards from today_ist (or yesterday_ist)."""
    if not active_dates:
        return 0
    today_str = today_ist.isoformat()
    yesterday_date = today_ist - timedelta(days=1)
    yesterday_str = yesterday_date.isoformat()

    if today_str in active_dates:
        cursor = today_ist
    elif yesterday_str in active_dates:
        cursor = yesterday_date
    else:
        return 0

    streak = 0
    while cursor.isoformat() in active_dates:
        streak += 1
        cursor = cursor - timedelta(days=1)
    return streak


def _compute_learning_streak(username: str) -> int:
    """
    Read-only learning day streak in Asia/Kolkata using:
    1. daily_learning_topics (ai_tutor, ai_mentor)
    2. daily_quizzes (status='completed')
    3. study_plan_progress (status='Completed', UTC -> Asia/Kolkata)
    """
    if not username:
        return 0
    try:
        from datetime import timezone
        try:
            from zoneinfo import ZoneInfo
            ist_tz = ZoneInfo("Asia/Kolkata")
        except Exception:
            ist_tz = timezone(timedelta(hours=5, minutes=30))

        today_ist = datetime.now(ist_tz).date()
        today_str = today_ist.isoformat()

        from db.core import get_connection
        conn = get_connection()
        c = conn.cursor()

        active_dates: set[str] = set()

        # 1. AI Tutor & AI Mentor topics (already Asia/Kolkata YYYY-MM-DD)
        c.execute(
            """
            SELECT DISTINCT learning_date
            FROM daily_learning_topics
            WHERE username = ?
              AND source IN ('ai_tutor', 'ai_mentor')
              AND learning_date <= ?
            """,
            (username, today_str),
        )
        for row in c.fetchall():
            if row[0]:
                active_dates.add(str(row[0])[:10])

        # 2. Completed Daily Quizzes (already Asia/Kolkata YYYY-MM-DD)
        c.execute(
            """
            SELECT DISTINCT quiz_date
            FROM daily_quizzes
            WHERE username = ?
              AND status = 'completed'
              AND quiz_date <= ?
            """,
            (username, today_str),
        )
        for row in c.fetchall():
            if row[0]:
                active_dates.add(str(row[0])[:10])

        # 3. Completed Roadmap Tasks (UTC -> Asia/Kolkata)
        c.execute(
            """
            SELECT DISTINCT DATE(completed_at, '+5 hours', '+30 minutes')
            FROM study_plan_progress
            WHERE student_id = ?
              AND status = 'Completed'
              AND completed_at IS NOT NULL
            """,
            (username,),
        )
        for row in c.fetchall():
            d_str = str(row[0])[:10] if row[0] else ""
            if d_str and d_str <= today_str:
                active_dates.add(d_str)

        conn.close()
        return _calculate_streak_from_dates(active_dates, today_ist)
    except Exception as e:
        logger.error("Error computing learning streak for %s: %s", username, e)
        return 0


@student_bp.route("/dashboard")
@login_required(role="Student")
def dashboard():
    username = _current_user()
    profile = database_manager.get_profile(username) or {}
    mood_history = database_manager.get_mood_history(username, limit=14)
    stats = database_manager.get_user_stats(username) if hasattr(database_manager, "get_user_stats") else {}
    risk = risk_engine.compute_risk_score(username)
    streak = _compute_learning_streak(username)

    # Lazy import (mirrors ai_api.py) to avoid circular import at module load time
    try:
        from ai.learning_module import performance_tracker
        perf = performance_tracker.get_performance(username)
    except Exception:
        perf = {"success": False, "subjects": {}, "overall_avg": 0, "total_attempts": 0}

    # Lightweight XP model derived purely from existing activity counts — nothing stored.
    xp = (stats.get("mood_logs", 0) * 5) + (stats.get("ai_chats", 0) * 8) + (perf.get("total_attempts", 0) * 20)
    xp_level = xp // 250 + 1
    xp_into_level = xp % 250

    # Support status
    my_counselor_reqs = database_manager.get_student_requests_all(username) or {}
    active_counselor = None
    pending_counselor = None
    for c_username, req in my_counselor_reqs.items():
        if req.get("status") == "accepted":
            active_counselor = c_username
            break
        elif req.get("status") == "pending":
            pending_counselor = c_username

    my_mentor_reqs = database_manager.get_student_mentor_requests(username) or {}
    active_mentor = None
    pending_mentor = None
    for m_username, req in my_mentor_reqs.items():
        if req.get("status") == "accepted":
            active_mentor = m_username
            break
        elif req.get("status") == "pending":
            pending_mentor = m_username

    # Live Sessions
    invitations = database_manager.get_student_invited_sessions(username) or []
    live_session_info = None
    for s in invitations:
        if s.get('status') == 'active':
            live_session_info = {
                'state': 'LIVE_NOW',
                'title': s.get('title'),
                'mentor_name': s.get('mentor_name'),
                'meeting_id': s.get('meeting_id')
            }
            break
    if not live_session_info:
        for s in invitations:
            if s.get('status') == 'scheduled':
                part = database_manager.get_session_participant(s.get('id'), username)
                part_status = part.get('status') if part else 'invited'
                if part_status == 'invited':
                    live_session_info = {
                        'state': 'INVITATION_PENDING',
                        'title': s.get('title'),
                        'mentor_name': s.get('mentor_name'),
                        'meeting_id': s.get('meeting_id'),
                        'session_date': s.get('session_date'),
                        'start_time': s.get('start_time')
                    }
                    break
                else:
                    live_session_info = {
                        'state': 'UPCOMING',
                        'title': s.get('title'),
                        'mentor_name': s.get('mentor_name'),
                        'meeting_id': s.get('meeting_id'),
                        'session_date': s.get('session_date'),
                        'start_time': s.get('start_time')
                    }
                    break

    # Roadmap Progress
    goals = database_manager.get_student_goals(username) or []
    pending_goals = [g for g in goals if g.get("status") != "completed"]
    active_goal = pending_goals[0] if pending_goals else None

    try:
        from ai.counselor_module.chat_repository import get_latest_roadmap
        from ai.integration_engine.roadmap_generator import inject_completion_status

        roadmap_data = get_latest_roadmap(username)
        entries = roadmap_data.get("entries", []) if roadmap_data else []
        if entries:
            inject_completion_status(username, entries)

        academic_tasks = [
            t
            for day in entries
            for t in day.get("tasks", [])
            if t.get("type") not in ("wellness", "rest")
        ]
        total_academic = len(academic_tasks)
        completed_academic = sum(1 for t in academic_tasks if t.get("completed"))
        completion_percentage = round((completed_academic / total_academic) * 100) if total_academic > 0 else 0
        next_task = next((t for t in academic_tasks if not t.get("completed")), None)
        study_plan = roadmap_data
    except Exception:
        study_plan = None
        next_task = None
        completion_percentage = 0

    # Recent Notifications
    try:
        from controllers import notification_service
        notifs_result = notification_service.get_notifications(username)
        recent_notifications = notifs_result.get("notifications", [])[:3]
    except Exception:
        recent_notifications = []

    try:
        from controllers import appointment_service
        from datetime import datetime
        appts = appointment_service.get_student_dashboard_appointments(username)
        upcoming_appointments = [a for a in appts if a['status'] in ('booked', 'accepted', 'pending')]
        for a in upcoming_appointments:
            try:
                st = datetime.strptime(a['start_time'], "%H:%M")
                et = datetime.strptime(a['end_time'], "%H:%M")
                a['display_start_time'] = st.strftime("%I:%M %p")
                a['display_end_time'] = et.strftime("%I:%M %p")
            except ValueError:
                a['display_start_time'] = a['start_time']
                a['display_end_time'] = a['end_time']
    except Exception:
        upcoming_appointments = []

    return render_template(
        "student/dashboard.html",
        profile=profile,
        mood_history=mood_history,
        stats=stats,
        risk=risk,
        streak=streak,
        perf=perf,
        xp=xp,
        xp_level=xp_level,
        xp_into_level=xp_into_level,
        upcoming_appointments=upcoming_appointments,
        active_counselor=active_counselor,
        pending_counselor=pending_counselor,
        active_mentor=active_mentor,
        pending_mentor=pending_mentor,
        live_session_info=live_session_info,
        active_goal=active_goal,
        next_task=next_task,
        completion_percentage=completion_percentage,
        recent_notifications=recent_notifications,
    )


# ───────────────── CHAT (Counselor / Mentor) ─────────────────
@student_bp.route("/chat")
@student_bp.route("/chat/<chat_type>")
@login_required(role="Student")
def chat(chat_type="counselor"):
    if chat_type not in ("counselor", "mentor"):
        chat_type = "counselor"
    username = _current_user()
    history = database_manager.get_ai_chat_history(username, chat_type=chat_type, limit=50)
    return render_template("student/chat.html", chat_type=chat_type, history=history)


@student_bp.route("/chat/send", methods=["POST"])
@login_required(role="Student")
def chat_send():
    username = _current_user()

    payload = request.get_json(silent=True) or {}

    user_msg = (payload.get("message") or "").strip()
    chat_type = payload.get("chat_type", "counselor")
    save_history = bool(payload.get("save_history", True))

    camera_emotion = (payload.get("emotion") or "").strip() or None

    # ------------------------------------------------------------
    # Validate message
    # ------------------------------------------------------------
    if not user_msg:
        return jsonify({"error": "empty"}), 400

    # ------------------------------------------------------------
    # Save user's message
    # ------------------------------------------------------------
    if save_history:
        database_manager.save_ai_chat(
            username,
            "user",
            user_msg,
            chat_type=chat_type
        )

    # ============================================================
    # AI MENTOR
    # ============================================================
    if chat_type == "mentor":

        try:
            # ----------------------------------------------------
            # Make sure the student's learning profile exists
            # ----------------------------------------------------
            database_manager.ensure_learning_profile_exists(username)

            # ----------------------------------------------------
            # Get student's saved profile
            # ----------------------------------------------------
            student_profile = (
                database_manager.get_profile(username) or {}
            )

            # ----------------------------------------------------
            # Get student's academic memory
            # ----------------------------------------------------
            academic_memory = (
                database_manager.get_academic_memory(username) or {}
            )

            # ----------------------------------------------------
            # Get student's goals
            # ----------------------------------------------------
            goals = (
                database_manager.get_student_goals(username) or []
            )

            # Keep only goals that are not completed
            active_goals = [
                goal
                for goal in goals
                if goal.get("status") != "completed"
            ]

            # ----------------------------------------------------
            # Get latest study plan
            # ----------------------------------------------------
            latest_plan = (
                database_manager.get_latest_study_plan(username)
            )

            # ----------------------------------------------------
            # Get previous AI Mentor conversation
            # ----------------------------------------------------
            history = database_manager.get_ai_chat_history(
                username,
                chat_type="mentor",
                limit=10
            )

            # The user's message was saved above, so do not pass it twice to
            # the mentor engine, which appends the current turn itself.
            if (
                history
                and history[-1].get("role") == "user"
                and history[-1].get("message") == user_msg
            ):
                history = history[:-1]

            # ----------------------------------------------------
            # Build complete student context
            # ----------------------------------------------------
            mentor_context = {
                "student_profile": student_profile,
                "academic_memory": academic_memory,
                "active_goals": active_goals,
                "latest_study_plan": latest_plan or {}
            }

            # ----------------------------------------------------
            # Ask AI Mentor
            # ----------------------------------------------------
            ai_reply = ai_engine.get_mentor_response(
                user_msg,
                history=history,
                gemini_key=config.GEMINI_API_KEY,
                openai_key=config.OPENAI_API_KEY,
                student_context=mentor_context
            )

            emotion = camera_emotion or "neutral"

        except Exception as e:
            print(f"[AI Mentor] {e}")

            # ----------------------------------------------------
            # Fallback
            # ----------------------------------------------------
            try:
                ai_reply = ai_engine.get_mentor_response(
                    user_msg,
                    history=[],
                    gemini_key=config.GEMINI_API_KEY,
                    openai_key=config.OPENAI_API_KEY
                )
            except Exception as fallback_error:
                print(
                    f"[AI Mentor Fallback] "
                    f"{fallback_error}"
                )

                ai_reply = (
                    "I'm having trouble connecting to the AI Mentor "
                    "right now. Please try again in a moment."
                )

            emotion = camera_emotion or "neutral"

    # ============================================================
    # AI COUNSELOR
    # ============================================================
    else:

        # --------------------------------------------------------
        # Detect emotion
        # --------------------------------------------------------
        if camera_emotion:
            emotion = camera_emotion
        else:
            emotion = ai_engine.detect_emotion(user_msg)

        # --------------------------------------------------------
        # Generate counselor response
        # --------------------------------------------------------
        ai_reply = ai_engine.get_counselor_response(
            user_msg,
            emotion
        )

    # ============================================================
    # Crisis detection
    # ============================================================
    crisis = ai_engine.is_crisis(user_msg)

    # ============================================================
    # Save AI response
    # ============================================================
    if save_history:
        database_manager.save_ai_chat(
            username,
            "assistant",
            ai_reply,
            chat_type=chat_type
        )

    # ============================================================
    # Return response to frontend
    # ============================================================
    return jsonify({
        "reply": ai_reply,
        "emotion": emotion,
        "crisis": crisis
    })


@student_bp.route("/chat/clear", methods=["POST"])
@login_required(role="Student")
def chat_clear():
    chat_type = (request.get_json(silent=True) or {}).get("chat_type", "counselor")
    database_manager.clear_ai_chat_history(_current_user(), chat_type=chat_type)
    return jsonify({"ok": True})


# ───────────────── MOOD ─────────────────
@student_bp.route("/mood", methods=["POST"])
@login_required(role="Student")
def log_mood():
    payload = request.get_json(silent=True) or {}
    try:
        mood = int(payload.get("mood", 5))
    except (TypeError, ValueError):
        mood = 5
    mood = max(1, min(10, mood))
    note = (payload.get("note") or "").strip()
    emotion_tag = (payload.get("emotion_tag") or "").strip()
    database_manager.log_mood(_current_user(), mood, note=note, emotion_tag=emotion_tag)
    return jsonify({"ok": True})


# ───────────────── EMOTION FROM PHOTO (file upload — unchanged) ──────────
@student_bp.route("/emotion/upload", methods=["POST"])
@login_required(role="Student")
def emotion_upload():
    f = request.files.get("photo")
    if not f or not f.filename:
        return jsonify({"error": "no file"}), 400

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(f.filename)[1] or ".jpg")
    f.save(tmp.name)
    tmp.close()

    label = None
    try:
        from ai.vision import camera_emotion  # noqa: F401
        if hasattr(camera_emotion, "detect_from_image"):
            label = camera_emotion.detect_from_image(tmp.name)
        elif hasattr(camera_emotion, "get_current_emotion"):
            label = "neutral (web upload — live cam not available)"
    except Exception as exc:  # noqa: BLE001
        label = f"unavailable ({exc.__class__.__name__})"
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass

    return jsonify({"emotion": label or "neutral"})


# ───────────────── MENTORS / RESOURCES ─────────────────
# ───────────────── MENTORS / RESOURCES ─────────────────
@student_bp.route("/mentors")
@login_required(role="Student")
def mentors():
    username = _current_user()
    mentor_list = database_manager.get_all_mentors()
    my_requests = database_manager.get_student_mentor_requests(username)
    
    from db.appointment_repository import get_appointments_for_student
    from db.chat_repository import get_conversations_for_user
    
    appointments = get_appointments_for_student(username)
    conversations = get_conversations_for_user(username)
    
    # Map appointment_id -> conversation dict (for checking session_ended)
    conv_map = {}
    for conv in conversations:
        if conv.get('appointment_id'):
            conv_map[conv['appointment_id']] = conv
            
    mentor_states = {}
    active_appointments = {}
    
    for m in mentor_list:
        m_user = m['username']
        m_appts = [a for a in appointments if a.get('provider_username') == m_user and (a.get('provider_type') or '').strip().lower() == 'mentor']
        
        # 1. Check for active usable accepted appointment (status 'accepted' AND session not ended)
        usable_appt = None
        for a in m_appts:
            if a.get('status') == 'accepted':
                conv = conv_map.get(a['id'])
                if not conv or conv.get('session_ended') != 1:
                    usable_appt = a
                    break
                    
        if usable_appt:
            mentor_states[m_user] = {
                'state': 'open_chat',
                'appointment_id': usable_appt['id'],
                'appointment_date': usable_appt['appointment_date'],
            }
            active_appointments[m_user] = [usable_appt]
        else:
            # 2. Check for genuinely pending appointment (status 'pending' or legacy 'booked')
            has_pending_appt = any(a.get('status') in ('pending', 'booked') for a in m_appts)
            
            latest_appt = m_appts[0] if m_appts else None
            latest_is_closed = latest_appt and latest_appt.get('status') in ('completed', 'rejected', 'cancelled')
            req = my_requests.get(m_user)
            has_pending_req = req and req.get('status') == 'pending' and not latest_is_closed
            
            if has_pending_appt or has_pending_req:
                mentor_states[m_user] = {
                    'state': 'pending',
                    'appointment_id': None,
                    'appointment_date': None,
                }
            else:
                mentor_states[m_user] = {
                    'state': 'available',
                    'appointment_id': None,
                    'appointment_date': None,
                }

    return render_template(
        "student/mentors.html",
        mentors=mentor_list,
        my_requests=my_requests,
        active_appointments=active_appointments,
        mentor_states=mentor_states,
    )


@student_bp.route("/request_mentor", methods=["POST"])
@login_required(role="Student")
def request_mentor():
    username = _current_user()
    payload = request.get_json(silent=True) or request.form
    mentor_username = (payload.get("mentor_username") or "").strip()
    reason = (payload.get("reason") or "").strip()
    
    appointment_date = payload.get("appointment_date")
    start_time = payload.get("start_time")
    end_time = payload.get("end_time")
    
    # Mentors use persistent saved chat and normal identity by default
    save_preference = "saved"
    is_anonymous = 0
    
    if not mentor_username:
        return jsonify({"ok": False, "error": "Mentor username is required."})
        
    if appointment_date and start_time and end_time:
        from controllers import appointment_service
        # Book the slot transactionally
        book_res = appointment_service.book_appointment(
            username, mentor_username, "Mentor", appointment_date, start_time, end_time, save_preference, is_anonymous
        )
        if not book_res.get("success"):
            return jsonify({"ok": False, "error": book_res.get("error", "Slot no longer available.")})
            
        from db import appointment_repository
        appointment_id = book_res.get("appointment_id")
        if appointment_id:
            appointment_repository.update_appointment_status(appointment_id, "pending")
    
    # Also create the legacy mentor_request for compatibility
    result = database_manager.create_mentor_request(username, mentor_username, reason=reason)
    return jsonify({
        "ok": True,
        "request_id": result["id"],
        "status": result["status"],
        "created": result.get("created", True)
    })


@student_bp.route("/mentor_human_chat/<mentor_username>")
@login_required(role="Student")
def mentor_human_chat(mentor_username):
    username = _current_user()
    from db.appointment_repository import get_appointments_for_student
    appts = get_appointments_for_student(username)
    accepted_appt = next(
        (a for a in appts if a.get('provider_username') == mentor_username and (a.get('provider_type') or '').strip().lower() == 'mentor' and a.get('status') == 'accepted'),
        None
    )
    if accepted_appt:
        return redirect(f"/chat/session/{accepted_appt['id']}")
        
    flash("Mentor chat session is not available yet.", "warning")
    return redirect(url_for("student.dashboard"))


@student_bp.route("/emergency_chat/<int:conversation_id>")
@login_required(role="Student")
def emergency_chat(conversation_id):
    from db import chat_repository as repo
    from controllers.chat_service import is_authorized
    username = _current_user()
    conv = repo.get_conversation_by_id(conversation_id)
    if not conv or not is_authorized(conv, username):
        flash("Unable to access emergency session.", "error")
        return redirect(url_for("student.dashboard"))
        
    if conv.get("provider_type") != "Emergency":
        return redirect(url_for("student.dashboard"))
        
    return render_template("student/emergency_chat.html", conversation=conv)

@student_bp.route("/emergency_history")
@login_required(role="Student")
def emergency_history():
    from controllers.chat_service import get_student_emergency_history_grouped
    username = _current_user()
    grouped_history = get_student_emergency_history_grouped(username)
    return render_template("student/emergency_history.html", grouped_history=grouped_history)


@student_bp.route("/resources")
@login_required(role="Student")
def resources():
    username = _current_user()
    all_res = database_manager.get_all_resources()
    try:
        from services.resource_recommendation_service import get_personalized_resources
        recommended_res = get_personalized_resources(username, database_manager, limit=6)
    except Exception:
        recommended_res = []
    return render_template("student/resources.html", resources=all_res, recommended_resources=recommended_res)


@student_bp.route("/api/resources/search_online")
@login_required(role="Student")
def search_online_resources():
    query = request.args.get("query", "").strip()
    if not query or len(query) < 2:
        return jsonify({"ok": True, "results": [], "query": query})

    username = _current_user()
    student_profile = database_manager.get_profile(username) if hasattr(database_manager, "get_profile") else {}

    # -- Stage 5C: Gather student personalization context via shared builder --
    # All DB calls are parameterized by the current authenticated username only.
    # Failures are silently swallowed - personalization is best-effort.
    _online_ctx = _build_online_personalization_context(username)

    try:
        from services.online_resource_search_service import search_trusted_online_resources
        # Original search is UNCHANGED — query, providers, timeouts, deduplication
        # and TRUSTED_DOMAINS all remain exactly as they are.
        results = search_trusted_online_resources(query, student_context=student_profile, limit=6)

        # ── Stage 5B: Personalized re-ranking (pure in-memory, no new I/O) ──
        results = _rank_online_results(results, _online_ctx)

        return jsonify({"ok": True, "results": results, "query": query})
    except Exception:
        return jsonify({"ok": False, "error": "Online resource search is temporarily unavailable.", "results": []})


# ═════════════════════════════════════════════════════════════════════════════
# Stage 5B Helpers — Personalized Online Result Ranking
# These helpers are PRIVATE to this module and only called from
# search_online_resources().  They never modify any global/shared state.
# ═════════════════════════════════════════════════════════════════════════════

# ── Source-quality tier bonuses (within trusted bucket only) ─────────────────
# Does NOT modify TRUSTED_DOMAINS — this is a separate, additive quality layer.
_TIER1_DOMAINS = {
    "docs.python.org", "developer.mozilla.org", "react.dev",
    "docs.oracle.com", "docs.djangoproject.com", "flask.palletsprojects.com",
    "learn.microsoft.com", "ocw.mit.edu", "mit.edu",
}
_TIER2_DOMAINS = {
    "coursera.org", "edx.org", "khanacademy.org",
    "freecodecamp.org", "leetcode.com", "stackoverflow.com",
}
# Tier 3 (remaining trusted domains) receives no quality bonus (+0).


def _build_online_personalization_context(username: str) -> dict:
    """
    Stage 5C: Thin adapter that delegates all context-building to the shared
    StudentContextBuilder (services/student_context_service.py) and then maps
    the rich shared context dict to the online-scoring format expected by
    _score_online_result().

    The online scoring format uses short keys for historical compatibility:
        last_topic, current_topics, weak, revision, mastered, plan,
        pending_plan, recent, skill, department, goal_tokens, low_perf.

    Returns an empty-signals dict on total failure so the caller always
    receives a valid dict.
    """
    empty = {
        "last_topic": "",
        "current_topics": [],
        "weak": set(),
        "revision": set(),
        "mastered": set(),
        "plan": set(),
        "pending_plan": set(),
        "recent": set(),
        "skill": "",
        "department": "",
        "goal_tokens": set(),
        "low_perf": set(),
    }

    if not username:
        return empty

    try:
        from services.student_context_service import build_student_context
        sc = build_student_context(username, database_manager)
    except Exception:
        return empty

    try:
        return {
            "last_topic":    sc.get("last_topic", ""),
            "current_topics": sc.get("current_topics", []),
            "weak":          set(sc.get("weak_topics", [])),
            "revision":      set(sc.get("revision_topics", [])),
            "mastered":      set(sc.get("mastered_topics", [])),
            "plan":          set(sc.get("roadmap_topics", [])),
            "pending_plan":  set(sc.get("pending_roadmap_topics", [])),
            "recent":        set(sc.get("recent_practice_topics", [])),
            "skill":         sc.get("target_skill", ""),
            "department":    sc.get("department", ""),
            "goal_tokens":   sc.get("goal_tokens", set()),
            "low_perf":      set(sc.get("low_performance_subjects", [])),
        }
    except Exception:
        return empty


def _result_text(result: dict) -> str:
    """Return a single normalized lowercase string from a result's searchable fields."""
    return " ".join([
        (result.get("title") or ""),
        (result.get("description") or ""),
        (result.get("domain") or ""),
    ]).lower()


def _token_match(signal: str, text: str) -> bool:
    """
    Safe token-boundary match: the signal string must appear in the result
    text as a whole word or phrase, not as an arbitrary substring.
    e.g. 'java' should not match 'javascript'.
    """
    import re as _re
    if not signal or not text:
        return False
    # Escape the signal and require it to be surrounded by word boundaries
    pattern = r"(?<![a-z0-9])" + _re.escape(signal) + r"(?![a-z0-9])"
    return bool(_re.search(pattern, text))


def _domain_quality_bonus(domain: str, is_trusted: bool) -> int:
    """
    Returns tier quality bonus ONLY for trusted domains.
    Untrusted domains always receive 0.
    """
    if not is_trusted:
        return 0
    d = (domain or "").lower()
    if d in _TIER1_DOMAINS or any(d.endswith("." + t) for t in _TIER1_DOMAINS):
        return 10
    if d in _TIER2_DOMAINS or any(d.endswith("." + t) for t in _TIER2_DOMAINS):
        return 5
    return 0


def _score_online_result(result: dict, ctx: dict) -> int:
    """
    Compute a deterministic personalization score for a single online result.

    Trust separation is enforced via fixed base scores:
      Trusted   → base +50   (minimum a trusted result can score)
      Untrusted → base -100  (maximum an untrusted result can score with full
                               personalization ≈ 20+18+15+12+10+8+6+5 = 94,
                               minus 100 = -6, still below trusted floor of 50)

    Each signal bonus is applied AT MOST ONCE per result (first match wins).
    """
    is_trusted = bool(result.get("is_trusted"))
    domain = (result.get("domain") or "").lower()
    text = _result_text(result)

    # ── Hard trust base ───────────────────────────────────────────────────────
    score = 50 if is_trusted else -100

    # ── Source-quality tier (trusted only) ───────────────────────────────────
    score += _domain_quality_bonus(domain, is_trusted)

    # ── Personalization bonuses (each applied at most once) ───────────────────

    # 1. Last/current learning topic (+20)
    if ctx["last_topic"] and _token_match(ctx["last_topic"], text):
        score += 20

    # Stage 5C: additional current-context topics from learning_signals (+18, first match only)
    # Only applied if last_topic did not already match
    elif ctx.get("current_topics"):
        for ct in ctx["current_topics"]:
            if ct != ctx["last_topic"] and _token_match(ct, text):
                score += 18
                break

    # 2. Active pending roadmap/study-plan topic (+18) - first match only
    # Stage 5C: use pending_plan (not completed) for higher priority
    pending = ctx.get("pending_plan") or ctx.get("plan", set())
    for pt in pending:
        if _token_match(pt, text):
            score += 18
            break

    # 3. Revision topic (+15) - first match only
    for rt in ctx["revision"]:
        if _token_match(rt, text):
            score += 15
            break

    # 4. Weak topic (+12) - first match only
    for wt in ctx["weak"]:
        if _token_match(wt, text):
            score += 12
            break

    # 5. Target skill (+10)
    if ctx["skill"] and _token_match(ctx["skill"], text):
        score += 10

    # 6. Recent practice topic (+8) - first match only
    for rp in ctx["recent"]:
        if _token_match(rp, text):
            score += 8
            break

    # 7. Career goal token match (+6) - any single token match
    if ctx["goal_tokens"] and any(tok in text for tok in ctx["goal_tokens"]):
        score += 6

    # 8. Low-performance subject (+5) - first match only
    for lp in ctx["low_perf"]:
        if _token_match(lp, text):
            score += 5
            break

    # 9. Department context (+3) - lowest priority contextual bonus
    if ctx["department"] and _token_match(ctx["department"], text):
        score += 3

    # 10. Mastered topic penalty (-5) - small deprioritization only
    for mt in ctx["mastered"]:
        if _token_match(mt, text):
            score -= 5
            break

    return score


def _rank_online_results(results: list, ctx: dict) -> list:
    """
    Re-rank trusted-online results using personalization scores.

    Guarantees:
      - Trusted results always appear before untrusted results.
      - Within each trust bucket, higher personalization score wins.
      - Original list is returned unchanged if ranking fails for any reason.
      - Result dicts are not mutated (a copy is not required; scores are
        computed but not stored in the dict, preserving the existing JSON schema).
    """
    if not results:
        return results
    try:
        # Sort descending: higher score = better. Trust separation is
        # baked into the score via the ±100 base, so a single sort suffices.
        return sorted(results, key=lambda r: _score_online_result(r, ctx), reverse=True)
    except Exception:
        # Fallback: return original list (already sorted trusted-first by service)
        return results




# ───────────────── PROFILE ─────────────────
@student_bp.route("/profile", methods=["GET", "POST"])
@login_required(role="Student")
def profile():
    username = _current_user()
    if request.method == "POST":
        database_manager.update_profile(
            username,
            name=request.form.get("name", "").strip(),
            skill=request.form.get("skill", "Not Set").strip(),
            mood=int(request.form.get("mood", 5) or 5),
            bio=request.form.get("bio", "").strip(),
            email=request.form.get("email", "").strip(),
            department=request.form.get("department", "").strip(),
            year=request.form.get("year_of_study", "").strip(),
        )
        flash("Profile updated.", "success")
        return redirect(url_for("student.profile"))
    stats = database_manager.get_user_stats(username) if hasattr(database_manager, "get_user_stats") else {}
    streak = _compute_streak(database_manager.get_mood_history(username, limit=30))
    try:
        from ai.learning_module import performance_tracker
        perf = performance_tracker.get_performance(username)
    except Exception:
        perf = {"subjects": {}, "total_attempts": 0, "overall_avg": 0}
    return render_template("student/profile.html", profile=database_manager.get_profile(username),
                            stats=stats, streak=streak, perf=perf)


# ───────────────── COUNSELOR DIRECTORY ─────────────────
@student_bp.route("/counselors")
@login_required(role="Student")
def counselors():
    """Browse all active Human Counselors and request a session."""
    username = _current_user()
    
    # Run query-time stale session cleanup before computing directory states
    from controllers.appointment_service import cleanup_stale_appointments
    cleanup_stale_appointments()

    counselor_list = database_manager.get_all_counselors()
    # Build a map of counselor_username -> request status for this student
    my_requests = database_manager.get_student_requests_all(username)
    
    # Get active appointments and conversations for the student
    from db.appointment_repository import get_appointments_for_student
    from db.chat_repository import get_conversations_for_user
    
    appointments = get_appointments_for_student(username)
    conversations = get_conversations_for_user(username)
    
    # Map appointment_id -> conversation dict (for checking session_ended)
    conv_map = {}
    for conv in conversations:
        if conv.get('appointment_id'):
            conv_map[conv['appointment_id']] = conv
            
    counselor_states = {}
    active_appointments = {}
    
    for c in counselor_list:
        c_user = c['username']
        c_appts = [a for a in appointments if a.get('provider_username') == c_user]
        
        # 1. Check for active usable accepted appointment (ONLY status 'accepted' AND session not ended)
        usable_appt = None
        for a in c_appts:
            if a.get('status') == 'accepted':
                conv = conv_map.get(a['id'])
                if not conv or conv.get('session_ended') != 1:
                    usable_appt = a
                    break
                    
        if usable_appt:
            counselor_states[c_user] = {
                'state': 'open_chat',
                'appointment_id': usable_appt['id'],
                'appointment_date': usable_appt['appointment_date'],
            }
            active_appointments[c_user] = [usable_appt]
        else:
            # 2. Check for genuinely pending appointment (status 'pending' or legacy 'booked')
            has_pending_appt = any(a.get('status') in ('pending', 'booked') for a in c_appts)
            
            # If the latest appointment for this counselor is closed (completed, rejected, cancelled),
            # it overrides any stale counselor_requests.pending row.
            latest_appt = c_appts[0] if c_appts else None
            latest_is_closed = latest_appt and latest_appt.get('status') in ('completed', 'rejected', 'cancelled')
            req = my_requests.get(c_user)
            has_pending_req = req and req.get('status') == 'pending' and not latest_is_closed
            
            if has_pending_appt or has_pending_req:
                counselor_states[c_user] = {
                    'state': 'pending',
                    'appointment_id': None,
                    'appointment_date': None,
                }
            else:
                counselor_states[c_user] = {
                    'state': 'available',
                    'appointment_id': None,
                    'appointment_date': None,
                }
                
    from controllers.chat_service import get_student_saved_emergency_count
    saved_count = get_student_saved_emergency_count(username)

    return render_template(
        "student/counselors.html",
        counselors=counselor_list,
        my_requests=my_requests,
        active_appointments=active_appointments,
        counselor_states=counselor_states,
        saved_count=saved_count,
    )


# ───────────────── REQUEST HUMAN COUNSELOR ─────────────────
@student_bp.route("/request_counselor", methods=["POST"])
@login_required(role="Student")
def request_counselor():
    username = _current_user()
    payload = request.get_json(silent=True) or request.form
    counselor_username = (payload.get("counselor_username") or "").strip()
    reason = (payload.get("reason") or "").strip()
    
    raw_is_anon = payload.get("is_anonymous")
    if isinstance(raw_is_anon, str):
        is_anon = 1 if raw_is_anon.lower() in ["true", "1", "yes"] else 0
    else:
        is_anon = 1 if raw_is_anon else 0

    ai_summary = (payload.get("ai_summary") or "").strip()
    ai_support_level = (payload.get("ai_support_level") or "").strip()
    appointment_date = payload.get("appointment_date")
    start_time = payload.get("start_time")
    end_time = payload.get("end_time")
    save_preference = payload.get("save_preference", "saved")

    if save_preference not in ["saved", "temporary"]:
        save_preference = "saved"

    # ── Request targeted at a specific counselor ──────────────
    if counselor_username:
        # Validate Counselor exists and is active
        all_counselors = database_manager.get_all_counselors()
        counselor_obj = next((c for c in all_counselors if c['username'] == counselor_username), None)
        if not counselor_obj:
            return jsonify({"ok": False, "error": "Selected counselor does not exist or is inactive."})

        if not appointment_date or not start_time or not end_time:
            return jsonify({"ok": False, "error": "Please select an appointment slot."})
            
        from controllers import appointment_service
        from db import appointment_repository
        
        # Book slot transactionally with strict timezone and overlap validation
        book_res = appointment_service.book_appointment(
            username, counselor_username, "counselor", appointment_date, start_time, end_time, save_preference, is_anonymous=is_anon
        )
        if not book_res.get("success"):
            return jsonify({"ok": False, "error": book_res.get("error", "Slot no longer available.")})
            
        # Ensure status is "pending"
        appointment_id = book_res.get("appointment_id")
        if appointment_id:
            appointment_repository.update_appointment_status(appointment_id, "pending")

        result = database_manager.create_counselor_request_to(
            username,
            counselor_username,
            reason=reason,
            is_anonymous=bool(is_anon),
            ai_summary=ai_summary,
            ai_support_level=ai_support_level
        )
        return jsonify({
            "ok": True,
            "request_id": result["id"],
            "status": result["status"],
            "created": result["created"],
        })

    # ── Legacy flow: generic request (original behaviour preserved) ────────
    existing = database_manager.get_student_request_status(username)
    if existing and existing["status"] in ("pending", "accepted"):
        return jsonify({
            "ok": True,
            "request_id": existing["id"],
            "status": existing["status"],
        })

    rid = database_manager.create_counselor_request(
        username, 
        reason=reason, 
        is_anonymous=is_anon,
        ai_summary=ai_summary,
        ai_support_level=ai_support_level
    )
    return jsonify({"ok": True, "request_id": rid, "status": "pending"})


@student_bp.route("/request_status", methods=["GET"])
@login_required(role="Student")
def request_status():
    info = database_manager.get_student_request_status(_current_user())
    if not info:
        return jsonify({"status": None, "request_id": None, "counselor": None})
    return jsonify({
        "status": info["status"],
        "request_id": info["id"],
        "counselor": info["counselor_username"],
    })


@student_bp.route("/human_chat/<counselor_username>")
@login_required(role="Student")
def human_chat(counselor_username):
    username = _current_user()
    
    my_requests = database_manager.get_student_requests_all(username)
    req = my_requests.get(counselor_username)
    
    if not req or req.get("status") != "accepted":
        flash("Chat session is not available yet.", "warning")
        return redirect(url_for("student.dashboard"))
        
    # BACKWARDS COMPATIBILITY: Ensure conversation exists for legacy accepted requests
    # that were approved before the Socket.IO unified migration.
    from controllers.chat_service import get_or_create_conversation
    get_or_create_conversation(
        student_username=username,
        provider_username=counselor_username,
        provider_type="Counselor",
        requesting_username=username
    )
    
    # We pass the counselor username as target_username so the SPA can open the unified conversation
    return render_template("chat_hub.html", target_username=counselor_username, chat_mode="counselor")


@student_bp.route("/human_chat/<int:request_id>/send", methods=["POST"])
@login_required(role="Student")
def human_chat_send(request_id):
    username = _current_user()
    info = database_manager.get_student_request_status(username)
    if not info or info["id"] != request_id or info["status"] != "accepted":
        return jsonify({"error": "unauthorized"}), 403
    payload = request.get_json(silent=True) or {}
    msg = (payload.get("message") or "").strip()
    if not msg:
        return jsonify({"error": "empty"}), 400
    database_manager.send_human_chat(request_id, username, msg)
    return jsonify({"ok": True})


@student_bp.route("/human_chat/<int:request_id>/messages", methods=["GET"])
@login_required(role="Student")
def human_chat_messages(request_id):
    username = _current_user()
    info = database_manager.get_student_request_status(username)
    if not info or info["id"] != request_id or info["status"] != "accepted":
        return jsonify({"error": "unauthorized"}), 403
    since = request.args.get("since")
    history = database_manager.get_human_chat(request_id, limit=200)
    if since:
        history = [m for m in history if m["timestamp"] > since]
    return jsonify({"messages": history})


# ─────────────────────────────────────────────────────────────────────────────
# AI LEARNING MODULE PAGES
# ─────────────────────────────────────────────────────────────────────────────

@student_bp.route("/ai-tutor")
@login_required(role="Student")
def ai_tutor():
    username = _current_user()
    material = None
    try:
        from ai.learning_module.document_processor import get_latest_material
        material = get_latest_material(username)
    except Exception:
        pass

    messages = []
    chat_dates = []
    active_session_id = None
    try:
        from database_manager import get_ai_tutor_sessions, get_ai_chat_by_session
        if username:
            raw_sessions = get_ai_tutor_sessions(username) or []
            # Group sessions by date
            date_groups = {}
            for sess in raw_sessions:
                d = sess["date"]
                if d not in date_groups:
                    date_groups[d] = []
                # Provide a fallback time string from the first_timestamp (which is YYYY-MM-DD HH:MM:SS)
                ts = sess.get("first_timestamp", "")
                time_str = ts[11:16] if len(ts) >= 16 else ""
                
                date_groups[d].append({
                    "session_id": sess["session_id"],
                    "message_count": sess["message_count"],
                    "time_str": time_str
                })
                
            # Convert to a list of dicts: {"date": d, "sessions": [...]}
            # Preserve the chronological ordering of the dates (which get_ai_tutor_sessions already handles)
            chat_dates = [{"date": d, "sessions": date_groups[d]} for d in dict.fromkeys(s["date"] for s in raw_sessions)]
            
            if raw_sessions:
                # By default, load messages for the most recent session
                active_session_id = raw_sessions[0]["session_id"]
                messages = get_ai_chat_by_session(username, active_session_id, chat_type="tutor") or []
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Error loading tutor chat history sessions: {e}")
        messages = []
        chat_dates = []

    return render_template("student/ai_tutor.html", material=material, messages=messages, chat_dates=chat_dates, active_session_id=active_session_id)


@student_bp.route("/ai-quiz")
@login_required(role="Student")
def ai_quiz():
    initial_topic = request.args.get("topic", "").strip()
    initial_subject = request.args.get("subject", "").strip()
    username = _current_user()
    readiness = None
    try:
        from services.daily_readiness_service import calculate_daily_readiness
        readiness = calculate_daily_readiness(username)
    except Exception:
        readiness = {
            "readiness_pct": 0,
            "is_unlocked": False,
            "target_topics": 3,
            "unique_topic_count": 0,
            "remaining_topics": 3,
            "tutor_topics": [],
            "mentor_topics": [],
            "unique_topics": [],
        }
    return render_template(
        "student/ai_quiz.html",
        initial_topic=initial_topic,
        initial_subject=initial_subject,
        readiness=readiness,
    )


@student_bp.route("/courses")
@login_required(role="Student")
def courses():
    """Course library, derived from real subject performance data
    (academic_performance / quiz_attempts) — no new schema needed."""
    username = _current_user()
    try:
        from ai.learning_module import performance_tracker
        perf = performance_tracker.get_performance(username)
    except Exception:
        perf = {"success": False, "subjects": {}, "weak_subjects": [], "strong_subjects": [],
                "overall_avg": 0, "total_attempts": 0}

    memory = database_manager.get_academic_memory(username) or {}
    weak_preferences = memory.get("weak_subjects", []) or []
    strong_preferences = memory.get("strong_subjects", []) or []
    preferred_subjects = list(dict.fromkeys(
        [str(subject).strip() for subject in weak_preferences + strong_preferences if str(subject).strip()]
    ))

    subjects = perf.get("subjects", {}) or {}
    for subject in preferred_subjects:
        matching_subject = next(
            (existing for existing in subjects if existing.casefold() == subject.casefold()),
            None,
        )
        if matching_subject is None:
            subjects[subject] = {"avg_score": 0, "attempts": 0}
    perf["subjects"] = subjects

    preference_order = {
        subject.casefold(): index
        for index, subject in enumerate(preferred_subjects)
    }
    perf["subjects"] = dict(sorted(
        perf.get("subjects", {}).items(),
        key=lambda item: (
            preference_order.get(str(item[0]).casefold(), len(preferred_subjects)),
            str(item[0]).casefold()
        )
    ))

    matched_preferences = {
        str(subject).casefold()
        for subject in perf["subjects"]
    }
    pending_preferences = [
        subject for subject in preferred_subjects
        if subject.casefold() not in matched_preferences
    ]

    return render_template(
        "student/courses.html",
        perf=perf,
        preferred_subjects=preferred_subjects,
        pending_preferences=pending_preferences,
    )


@student_bp.route("/ai-counselor")
@login_required(role="Student")
def ai_counselor():
    return render_template("student/ai_counselor.html")



@student_bp.route("/roadmap")
@login_required(role="Student")
def roadmap():
    return render_template("student/roadmap.html")


# ─────────────────────────────────────────────────────────────────────────────
# SPRINT 4.1: AI MENTOR EXPERIENCE
# ─────────────────────────────────────────────────────────────────────────────

@student_bp.route("/ai_mentor")
@login_required(role="Student")
def ai_mentor_home():
    username = _current_user()
    database_manager.ensure_learning_profile_exists(username)
    memory = database_manager.get_academic_memory(username)
    plan = database_manager.get_latest_study_plan(username)
    goals = database_manager.get_student_goals(username)
    # Get just the pending goals
    pending_goals = [g for g in goals if g.get("status") != "completed"]
    active_goal = pending_goals[0] if pending_goals else None
    
    # Calculate study streak and xp just to match the visual vibe of dashboard
    mood_history = database_manager.get_mood_history(username, limit=14)
    streak = _compute_streak(mood_history)
    
    # Fetch actual academic progress/mastery percentage
    try:
        from db.student_progress_analytics import get_progress_analytics
        analytics = get_progress_analytics(username)
        overall_mastery = int(round(analytics.get("overall_summary", {}).get("overall_mastery_percentage", 0.0)))
    except Exception:
        overall_mastery = 0
        
    return render_template(
        "student/mentor_home.html",
        memory=memory,
        plan=plan,
        active_goal=active_goal,
        streak=streak,
        overall_mastery=overall_mastery,
        disable_socketio=True
    )


@student_bp.route("/ai_mentor/chat")
@login_required(role="Student")
def ai_mentor_chat():
    username = _current_user()
    database_manager.ensure_learning_profile_exists(username)
    memory = database_manager.get_academic_memory(username)
    goals = database_manager.get_student_goals(username)
    plan = database_manager.get_latest_study_plan(username)
    
    # Fetch latest session for persistence
    all_sessions = database_manager.get_all_mentor_sessions(username)
    session = all_sessions[0] if all_sessions else None
    
    # Generate greeting for the initial page load / refresh.
    # The banner always reflects the CURRENT active session (all_sessions[0]).
    if not all_sessions:
        greeting = "👋 Welcome! What would you like to learn today?"
    else:
        active_title = session.get("title", "") if session else ""
        if not active_title or active_title == "New Study Session":
            greeting = "👋 Welcome! What would you like to learn today?"
        else:
            greeting = f"📚 Continuing your study session on <strong>{active_title}</strong>."
    session_id = session.get("session_id") if session else ""
    
    if session_id:
        active_session_data = database_manager.get_mentor_session(session_id)
        chat_history = active_session_data.get("messages", []) if active_session_data else []
    else:
        chat_history = []

    return render_template(
        "student/mentor_chat.html", 
        memory=memory, 
        greeting=greeting, 
        session_id=session_id,
        chat_history=chat_history,
        all_sessions=all_sessions,
        disable_socketio=True
    )

@student_bp.route("/ai_mentor/profile", methods=["GET", "POST"])
@login_required(role="Student")
def ai_mentor_profile():
    username = _current_user()
    if request.method == "POST":
        # Form submission to update academic memory directly
        form_data = {
            "learning_style": request.form.get("learning_style", "Not Set"),
            "preferred_study_times": request.form.get("preferred_study_times", "Not Set"),
            "strong_subjects": [s.strip() for s in request.form.get("strong_subjects", "").split(",") if s.strip()],
            "weak_subjects": [s.strip() for s in request.form.get("weak_subjects", "").split(",") if s.strip()]
        }
        database_manager.update_academic_memory(username, form_data)
        
        # Optionally add a career goal
        career_goal = request.form.get("career_goal", "").strip()
        if career_goal:
            database_manager.create_student_goal(username, career_goal, "Career Goal", target_date="Long-term")
            
        flash("Academic profile updated successfully", "success")
        return redirect(url_for("student.ai_mentor_home"))
        
    memory = database_manager.get_academic_memory(username)
    return render_template("student/mentor_profile.html", memory=memory, disable_socketio=True)


# ── Sprint 5.4.4.1 / 5.4.4.2.2: Student Progress Dashboard ───────────────────
import logging
_logger = logging.getLogger(__name__)

@student_bp.route("/progress")
@login_required(role="Student")
def student_progress():
    username = _current_user()
    from db.student_progress_service import get_progress_summary
    from db.student_progress_analytics import get_progress_analytics
    from db.student_weekly_report_service import get_weekly_report
    from ai.topic_normalizer import normalize_topic_name

    summary = get_progress_summary(username)
    analytics = get_progress_analytics(username)
    report = get_weekly_report(username)

    # ── Topic name normalization (in-memory presentation only)
    if analytics and "overall_summary" in analytics:
        s_data = analytics["overall_summary"]
        if s_data.get("strongest_topic"):
            s_data["strongest_topic"] = normalize_topic_name(s_data["strongest_topic"])
        if s_data.get("weakest_topic"):
            s_data["weakest_topic"] = normalize_topic_name(s_data["weakest_topic"])

    if report:
        if report.get("strongest_topic"):
            report["strongest_topic"] = normalize_topic_name(report["strongest_topic"])
        if report.get("needs_improvement"):
            report["needs_improvement"] = normalize_topic_name(report["needs_improvement"])
        for t_item in report.get("practiced_topics_list", []):
            if t_item.get("topic"):
                t_item["topic"] = normalize_topic_name(t_item["topic"])

    _logger.info(
        "My Progress Page Rendered\n\nStudent:\n%s\n\nOverall Mastery:\n%d%%\n\nWeekly Activity:\n%d",
        username,
        int(round(analytics.get("overall_summary", {}).get("overall_mastery_percentage", 0.0))),
        report.get("total_weekly_activity", 0) if report else 0
    )

    return render_template(
        "student/student_progress.html",
        summary=summary,
        analytics=analytics,
        report=report,
        disable_socketio=True
    )


# ── Sprint 5.5.1: Weekly Learning Report (Redirected to Unified My Progress) ──
@student_bp.route("/weekly-report")
@login_required(role="Student")
def student_weekly_report():
    return redirect(url_for("student.student_progress"))


# ── Sprint 5.5.5: Weekly Learning Report PDF Export ─────────────────────────
@student_bp.route("/weekly-report/pdf")
@login_required(role="Student")
def student_weekly_report_pdf():
    username = _current_user()
    from services.pdf.weekly_report_pdf import generate_weekly_report_pdf
    from flask import send_file

    pdf_buffer = generate_weekly_report_pdf(username)
    filename = f"weekly_learning_report_{username}.pdf"

    _logger.info(
        "Weekly Report PDF Downloaded\n\nStudent:\n%s\n\nFilename:\n%s",
        username, filename
    )

    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename
    )


# ── Sprint 5.6.6: Mark Study Plan Task Completed ───────────────────────────
@student_bp.route("/study-plan/complete", methods=["POST"])
@login_required(role="Student")
def study_plan_complete():
    username = _current_user()
    data = request.get_json(silent=True) or request.form
    topic = data.get("topic", "").strip() if data else ""
    activity = data.get("activity", "").strip() if data else ""

    if not topic or not activity:
        return jsonify({"success": False, "error": "Missing topic or activity"}), 400

    from ai.counselor_module.chat_repository import get_latest_roadmap
    roadmap = get_latest_roadmap(username)
    if roadmap and "entries" in roadmap:
        from ai.integration_engine.roadmap_generator import parse_roadmap_date, get_today_date
        start_date = parse_roadmap_date(roadmap.get("generated_at"))
        today_idx = max(0, (get_today_date() - start_date).days)
        target_day_idx = -1
        for i, day in enumerate(roadmap.get("entries", [])):
            for t in day.get("tasks", []):
                if t.get("subject", "").strip().lower() == topic.lower() and t.get("type", "").strip().lower() == activity.lower():
                    target_day_idx = i
                    break
            if target_day_idx != -1:
                break
        
        if target_day_idx > today_idx:
            return jsonify({"success": False, "error": "Future activities cannot be completed yet."}), 403

    from db.student_study_plan_progress_service import mark_task_completed
    mark_task_completed(username, topic, activity)
    return jsonify({"success": True})


# ── Sprint 8.1.2: Smart Revision Notes ─────────────────────────────────────────
@student_bp.route("/revision-notes")
@login_required(role="Student")
def student_revision_notes():
    username = _current_user()
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    from db.student_revision_notes_service import generate_smart_revision_notes
    
    notes_data = generate_smart_revision_notes(username, start_date=start_date, end_date=end_date)
    
    logger.info(
        "Smart Revision Notes Generated\n\nStudent:\n%s\n\nPeriod: %s to %s\nMistakes Analyzed:\n%d",
        username, notes_data.get("start_date"), notes_data.get("end_date"), notes_data.get("mistakes_analyzed", 0)
    )
    
    return render_template(
        "student/revision_notes.html",
        notes_data=notes_data,
        disable_socketio=True
    )


# ── Sprint 7: Student Chat Hub Landing Page Route ───────────────────────────
@student_bp.route("/chat_hub")
@login_required(role="Student")
def chat_hub_landing():
    username = _current_user()
    
    # Find active accepted counselor request
    my_counselor_reqs = database_manager.get_student_requests_all(username) or {}
    active_counselor = None
    for c_username, req in my_counselor_reqs.items():
        if req.get("status") == "accepted":
            active_counselor = c_username
            break
            
    # Find active accepted mentor request
    my_mentor_reqs = database_manager.get_student_mentor_requests(username) or {}
    active_mentor = None
    for m_username, req in my_mentor_reqs.items():
        if req.get("status") == "accepted":
            active_mentor = m_username
            break
            
    return render_template(
        "student/chat_hub_landing.html",
        active_counselor=active_counselor,
        active_mentor=active_mentor
    )


# ── Sprint 7: Live Mentor Session Routes ────────────────────────────────────
@student_bp.route("/live_sessions")
@login_required(role="Student")
def live_sessions_list():
    username = _current_user()
    invitations = database_manager.get_student_invited_sessions(username)
    return render_template("student/live_sessions_list.html", invitations=invitations)


@student_bp.route("/live_session/room/<meeting_id>")
@login_required(role="Student")
def student_live_session_room(meeting_id):
    from datetime import datetime
    username = _current_user()
    session_data = database_manager.get_live_session_by_meeting_id(meeting_id)
    if not session_data:
        flash("Live mentoring session not found.", "error")
        return redirect(url_for("student.dashboard"))

    # Verify invitation
    participant = database_manager.get_session_participant(session_data["id"], username)
    if not participant:
        flash("You are not authorized to join this session. You must be invited by the Mentor.", "error")
        return redirect(url_for("student.dashboard"))

    if session_data["status"] == "completed":
        flash("This live mentoring session has already ended.", "warning")
        return redirect(url_for("student.live_sessions_list"))

    # Update participant status to joined
    database_manager.update_participant_status(
        session_data["id"], 
        username, 
        "joined", 
        joined_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )

    messages = database_manager.get_live_session_messages(session_data["id"])
    return render_template(
        "live_session_room.html",
        session_data=session_data,
        is_host=False,
        username=username,
        messages=messages
    )
