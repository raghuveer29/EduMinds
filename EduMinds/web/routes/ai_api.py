"""
EduMinds AI – New API Routes Blueprint
Adds AI Learning + Counselor + Integration + Roadmap endpoints
WITHOUT touching any existing routes.

Registered in web/app.py as:
    from web.routes.ai_api import ai_api_bp
    app.register_blueprint(ai_api_bp)

All endpoints live under /api/* so they never clash with existing
/student/*, /counselor/*, /admin/*, /auth/* routes.
"""
import uuid as _uuid

from flask import Blueprint, jsonify, request, session as flask_session
from web.routes.auth import login_required

ai_api_bp = Blueprint("ai_api", __name__, url_prefix="/api")

# ── Lazy imports (avoid circular import at module load time) ──────────────────

def _learning():
    from ai.learning_module import (
        document_processor, rag_engine, quiz_generator, performance_tracker,
    )
    return document_processor, rag_engine, quiz_generator, performance_tracker


def _counselor():
    from ai.counselor_module import session_manager
    return session_manager


def _integration():
    from ai.integration_engine import insight_merger, roadmap_generator
    return insight_merger, roadmap_generator


# ── Helpers ───────────────────────────────────────────────────────────────────

def _session_id() -> str:
    """
    Resolve study session_id from:
      1. X-Session-ID header
      2. JSON body session_id
      3. multipart form field session_id  ← CRITICAL for file uploads
      4. query param session_id
      5. logged-in username (for authenticated users)
      6. generate new UUID
    """
    sid = (request.headers.get("X-Session-ID")
           or (request.get_json(silent=True) or {}).get("session_id")
           or request.form.get("session_id")          # ← fixes multipart uploads
           or request.args.get("session_id")
           or flask_session.get("username"))
    return sid or str(_uuid.uuid4())


def _chat_uuid() -> str:
    # ENFORCE STUDENT ISOLATION: 
    # Do not trust client-supplied session_uuid if user is authenticated
    username = flask_session.get("username")
    if username:
        return username

    # For non-authenticated requests (should be rare/disabled for counseling), fallback
    body = request.get_json(silent=True) or {}
    return (body.get("session_uuid")
            or request.args.get("session_uuid")
            or request.headers.get("X-Session-ID")
            or str(_uuid.uuid4()))


def _ok(data: dict, code: int = 200):
    return jsonify(data), code


def _err(msg: str, code: int = 400):
    return jsonify({"success": False, "error": msg}), code


# ─────────────────────────────────────────────────────────────────────────────
# LEARNING ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@ai_api_bp.route("/learning/upload", methods=["POST"])
@login_required(role='Student')
def learning_upload():
    """
    POST /api/learning/upload
    Upload PDF, DOCX, or plain text study material.
    Multipart: file=<file>, session_id=<str>
    JSON:       { "text": "...", "filename": "...", "session_id": "..." }
    """
    doc_proc, rag_eng, _, __ = _learning()
    session_id = _session_id()
    username = flask_session.get("username", "")

    if request.content_type and "multipart" in request.content_type:
        file = request.files.get("file")
        if file and file.filename:
            filename = file.filename
            raw = file.read()
            fn_lower = filename.lower()

            if fn_lower.endswith(".pdf"):
                result = doc_proc.chunk_document(session_id, filename,
                                                 username=username, pdf_bytes=raw)
            elif fn_lower.endswith(".docx"):
                result = doc_proc.chunk_document(session_id, filename,
                                                 username=username, docx_bytes=raw)
            elif fn_lower.endswith((".txt", ".md")):
                text = raw.decode("utf-8", errors="replace")
                result = doc_proc.chunk_document(session_id, filename,
                                                 username=username, text=text)
            else:
                return _err("Unsupported file format. Please upload PDF, TXT, MD, or DOCX.", 400)
        else:
            text = request.form.get("text", "").strip()
            if not text:
                return _err("No file or text provided.", 400)
            result = doc_proc.chunk_document(session_id, "inline_text.txt",
                                             username=username, text=text)
    else:
        body = request.get_json(silent=True) or {}
        text = body.get("text", "").strip()
        filename = body.get("filename", "document.txt")
        if not text:
            return _err("Provide 'text' in JSON body or upload a file.", 400)
        result = doc_proc.chunk_document(session_id, filename,
                                         username=username, text=text)

    # Invalidate retriever cache so next question uses fresh chunks
    rag_eng.invalidate(session_id)
    result["session_id"] = session_id
    
    if result.get("success") and username:
        from controllers.notification_service import create_notification
        create_notification(
            recipient_username=username,
            title="Learning Analysis Completed",
            message=f"Your document '{filename if 'filename' in locals() else 'inline_text.txt'}' has been analyzed.",
            notification_type="learning_analysis",
            action_url="/student/ai_tutor"
        )
        
    return _ok(result, 201 if result.get("success") else 422)


@ai_api_bp.route("/learning/ask", methods=["POST"])
@login_required(role='Student')
def learning_ask():
    """
    POST /api/learning/ask
    Body: { "question": "...", "session_id": "...", "top_k": 5 }
    """
    _, rag_eng, _, __ = _learning()
    body = request.get_json(silent=True) or {}
    session_id = body.get("session_id") or _session_id()
    question = body.get("question", "").strip()
    top_k = min(int(body.get("top_k", 5)), 10)
    username = flask_session.get("username", "")

    if not question:
        return _err("'question' is required.")

    result = rag_eng.answer_question(session_id, question, top_k=top_k)

    if result.get("success") and username:
        try:
            from database_manager import save_ai_chat
            answer = result.get("answer", "")
            save_ai_chat(username, role="user", message=question, chat_type="tutor", session_id=session_id)
            save_ai_chat(username, role="ai", message=answer, chat_type="tutor", session_id=session_id)
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Failed to persist AI Tutor chat: {e}")
        try:
            from services.daily_readiness_service import record_tutor_learning_topic
            record_tutor_learning_topic(username, question, session_id=session_id)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Failed to record daily AI Tutor topic: {e}")

    return _ok(result, 200 if result.get("success") else 422)


@ai_api_bp.route("/learning/history_by_session", methods=["GET"])
@login_required(role='Student')
def learning_history_by_session():
    """GET /api/learning/history_by_session?session_id=..."""
    session_id = request.args.get("session_id", "").strip()
    username = flask_session.get("username", "")
    if not session_id or not username:
        return _err("Session ID is required.", 400)
        
    try:
        from database_manager import get_ai_chat_by_session
        messages = get_ai_chat_by_session(username, session_id, chat_type="tutor") or []
        return _ok({"success": True, "messages": messages})
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Failed to fetch tutor chat history for session {session_id}: {e}")
        return _err("Failed to fetch history.", 500)


@ai_api_bp.route("/learning/quiz", methods=["POST"])
@login_required(role='Student')
def learning_quiz():
    """
    POST /api/learning/quiz
    Body: { "session_id": "...", "subject": "Mathematics", "n_questions": 5, "topic": "..." }
    """
    _, __, quiz_gen, ___ = _learning()
    body = request.get_json(silent=True) or {}
    session_id = body.get("session_id") or _session_id()
    subject = body.get("subject", "General")
    topic = body.get("topic")
    n = min(max(int(body.get("n_questions", 5)), 1), 15)
    username = flask_session.get("username", "")

    result = quiz_gen.generate_quiz(session_id, subject=subject,
                                    n_questions=n, username=username, topic=topic)
                                    
    if result.get("success") and username:
        from controllers.notification_service import create_notification
        display_sub = result.get("subject") or subject
        create_notification(
            recipient_username=username,
            title="AI Quiz Generated",
            message=f"Your {display_sub} quiz is ready.",
            notification_type="ai_quiz",
            action_url="/student/ai_quiz"
        )
        
    return _ok(result, 200 if result.get("success") else 422)


@ai_api_bp.route("/learning/quiz/submit", methods=["POST"])
@login_required(role='Student')
def learning_quiz_submit():
    """
    POST /api/learning/quiz/submit
    Body: { "session_id":"...", "quiz_id":1, "answers":{"0":"A",...}, "questions":[...] }
    """
    _, __, quiz_gen, ___ = _learning()
    body = request.get_json(silent=True) or {}
    session_id = body.get("session_id") or _session_id()
    quiz_id = body.get("quiz_id")
    answers = body.get("answers", {})
    questions = body.get("questions", [])
    username = flask_session.get("username", "")

    if quiz_id is None:
        return _err("'quiz_id' is required.")
    if not questions:
        return _err("'questions' list is required.")

    result = quiz_gen.submit_quiz(session_id, int(quiz_id), answers,
                                  questions, username=username)
    return _ok(result)


@ai_api_bp.route("/learning/performance", methods=["GET"])
@login_required(role='Student')
def learning_performance():
    """GET /api/learning/performance?session_id=..."""
    _, __, ___, perf = _learning()
    session_id = request.args.get("session_id") or _session_id()
    return _ok(perf.get_performance(session_id))


# ─────────────────────────────────────────────────────────────────────────────
# DAILY AI QUIZ ENDPOINTS (PHASE 2, STAGE 3)
# ─────────────────────────────────────────────────────────────────────────────

@ai_api_bp.route("/daily-quiz/status", methods=["GET"])
@login_required(role='Student')
def daily_quiz_status():
    """GET /api/daily-quiz/status"""
    username = flask_session.get("username", "")
    if not username:
        return _err("Authentication required.", 401)
    from db.daily_quiz_repository import get_daily_quiz, get_ist_date_str
    from services.daily_readiness_service import calculate_daily_readiness

    today = get_ist_date_str()
    readiness = calculate_daily_readiness(username, learning_date=today)
    existing = get_daily_quiz(username, today)
    status = existing["status"] if existing else "not_started"
    return _ok({
        "success": True,
        "quiz_date": today,
        "status": status,
        "readiness": readiness,
        "has_quiz": bool(existing),
    })


@ai_api_bp.route("/daily-quiz/start", methods=["POST"])
@login_required(role='Student')
def daily_quiz_start():
    """POST /api/daily-quiz/start"""
    username = flask_session.get("username", "")
    if not username:
        return _err("Authentication required.", 401)
    from services.daily_quiz_service import start_or_resume_daily_quiz

    result = start_or_resume_daily_quiz(username)
    return _ok(result, 200 if result.get("success") else 400)


@ai_api_bp.route("/daily-quiz/draft", methods=["POST"])
@login_required(role='Student')
def daily_quiz_draft():
    """POST /api/daily-quiz/draft"""
    username = flask_session.get("username", "")
    if not username:
        return _err("Authentication required.", 401)
    body = request.get_json(silent=True) or {}
    answers = body.get("answers")
    if not isinstance(answers, dict):
        return _err("'answers' object is required.")
    from db.daily_quiz_repository import save_daily_quiz_draft

    saved = save_daily_quiz_draft(username, answers)
    if not saved:
        return _err("Could not save draft (quiz not found or already completed).", 400)
    return _ok({"success": True})


@ai_api_bp.route("/daily-quiz/submit", methods=["POST"])
@login_required(role='Student')
def daily_quiz_submit():
    """POST /api/daily-quiz/submit"""
    username = flask_session.get("username", "")
    if not username:
        return _err("Authentication required.", 401)
    body = request.get_json(silent=True) or {}
    answers = body.get("answers")
    if not isinstance(answers, dict):
        return _err("'answers' object is required.")
    from services.daily_quiz_service import evaluate_daily_quiz_submission

    result = evaluate_daily_quiz_submission(username, answers)
    return _ok(result, 200 if result.get("success") else 400)


@ai_api_bp.route("/daily-quiz/results", methods=["GET"])
@login_required(role='Student')
def daily_quiz_results():
    """GET /api/daily-quiz/results"""
    username = flask_session.get("username", "")
    if not username:
        return _err("Authentication required.", 401)
    from db.daily_quiz_repository import get_daily_quiz, get_ist_date_str

    today = get_ist_date_str()
    existing = get_daily_quiz(username, today)
    if not existing or existing.get("status") != "completed":
        return _err("No completed Daily Quiz found for today.", 404)
    return _ok({
        "success": True,
        "quiz_date": today,
        "evaluation": existing.get("evaluation_json", {}),
    })


# ─────────────────────────────────────────────────────────────────────────────
# COUNSELOR ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@ai_api_bp.route("/ai_chat/send", methods=["POST"])
@login_required(role="Student")
def ai_chat_send():
    """
    POST /api/ai_chat/send
    Body: { "message": "...", "emotion": "(optional)" }
    """
    sm = _counselor()
    body = request.get_json(silent=True) or {}
    
    # ENFORCE STUDENT ISOLATION
    username = flask_session.get("username")
    session_uuid = username

    message = body.get("message", "").strip()
    camera_emotion = body.get("emotion", "").strip() or None

    if not message:
        return _err("'message' is required.")

    result = sm.send_message(session_uuid, message, camera_emotion=camera_emotion)
    import logging
    logging.getLogger(__name__).warning(f"DEBUG ai_chat_send result for message '{message}': crisis={result.get('crisis')}, recommend_human_counselor={result.get('recommend_human_counselor')}")
    return _ok(result)


@ai_api_bp.route("/ai_chat/history", methods=["GET"])
@login_required(role="Student")
def ai_chat_history():
    """GET /api/ai_chat/history?limit=50"""
    sm = _counselor()
    session_uuid = flask_session.get("username")
    limit = min(int(request.args.get("limit", 50)), 200)
    return _ok(sm.get_session_history(session_uuid, limit=limit))

@ai_api_bp.route("/ai_chat/clear", methods=["POST"])
@login_required(role="Student")
def ai_chat_clear():
    """POST /api/ai_chat/clear"""
    sm = _counselor()
    session_uuid = flask_session.get("username")
    return _ok(sm.clear_session_chat(session_uuid))

@ai_api_bp.route("/ai_chat/dismiss_popup", methods=["POST"])
@login_required(role="Student")
def ai_chat_dismiss_popup():
    """POST /api/ai_chat/dismiss_popup
    Called when student clicks 'Continue with AI' on the gradual popup.
    Sets popup_pending = False so the rolling threshold can fire again later.
    Does NOT reset distress, crisis state, memory, or session history.
    """
    sm = _counselor()
    session_uuid = flask_session.get("username")
    return _ok(sm.dismiss_popup(session_uuid))

@ai_api_bp.route("/ai_chat/dump", methods=["GET"])
@login_required(role='Admin')
def dump_memory():
    from ai.counselor_module.session_manager import _session_profiles
    return _ok(_session_profiles)

# ─────────────────────────────────────────────────────────────────────────────
# INTEGRATION + ROADMAP ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@ai_api_bp.route("/profile", methods=["GET"])
@login_required(role='Student')
def student_profile():
    """
    GET /api/profile?session_id=...
    Returns merged academic + emotional student profile.
    """
    merger, _ = _integration()
    session_id = (request.args.get("session_id")
                  or request.args.get("session_uuid")
                  or flask_session.get("username")
                  or str(_uuid.uuid4()))
    return _ok(merger.merge(session_id))


@ai_api_bp.route("/roadmap", methods=["GET"])
@login_required(role='Student')
def student_roadmap():
    """
    GET /api/roadmap?session_id=...&rebuild=false
    Returns personalised 7-day study roadmap.
    """
    from ai.counselor_module.chat_repository import get_latest_roadmap
    _, road_gen = _integration()

    session_id = (request.args.get("session_id")
                  or request.args.get("session_uuid")
                  or flask_session.get("username")
                  or str(_uuid.uuid4()))
    rebuild = request.args.get("rebuild", "false").lower() == "true"

    if not rebuild:
        cached = get_latest_roadmap(session_id)
        if cached:
            from ai.integration_engine.roadmap_generator import (
                inject_completion_status, parse_roadmap_date, get_today_date
            )
            entries = cached.get("entries", [])
            gen_at = cached.get("generated_at")
            start_date = parse_roadmap_date(gen_at)
            today = get_today_date()
            today_idx = max(0, min(6, (today - start_date).days))
            recovery_queue = inject_completion_status(session_id, entries, today_idx=today_idx)
            return _ok({
                "success": True,
                "session_uuid": session_id,
                "stress_category": cached.get("stress_category", "LOW"),
                "generated_at": gen_at,
                "start_date": start_date.strftime("%Y-%m-%d"),
                "today_index": today_idx,
                "roadmap": entries,
                "recovery_queue": recovery_queue,
            })

    result = road_gen.generate(session_id)
    if result.get("success") and flask_session.get("username"):
        from controllers.notification_service import create_notification
        create_notification(
            recipient_username=flask_session.get("username"),
            title="AI Roadmap Generated",
            message="Your personalized study roadmap is ready.",
            notification_type="ai_roadmap",
            action_url="/student/roadmap"
        )
    return _ok(result)


# ─────────────────────────────────────────────────────────────────────────────
# HEALTH CHECK
# ─────────────────────────────────────────────────────────────────────────────

@ai_api_bp.route("/health", methods=["GET"])
@login_required()
def health():
    from ai.ai_service import ai_service
    active_providers = [p.__class__.__name__.replace('Provider', '').lower() for p in ai_service.providers]
    return _ok({
        "status": "ok",
        "service": "EduMinds AI Modules",
        "endpoints": [
            "POST /api/learning/upload",
            "POST /api/learning/ask",
            "POST /api/learning/quiz",
            "POST /api/learning/quiz/submit",
            "GET  /api/learning/performance",
            "POST /api/chat/send",
            "GET  /api/chat/history",
            "GET  /api/profile",
            "GET  /api/roadmap",
        ],
        "ai_service_available": ai_service.is_available(),
        "active_providers": active_providers,
        "primary_provider": active_providers[0] if active_providers else "none",
    })
