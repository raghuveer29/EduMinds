import uuid
from flask import Blueprint, request, jsonify, session as flask_session
from web.routes.auth import login_required
from ai.mentor_module.mentor_engine import get_mentor_response, generate_session_title
from ai.mentor_module.mentor_memory import update_academic_memory_from_chat
from ai.mentor_module.goal_manager import add_goal, list_goals, complete_goal
from ai.mentor_module.study_planner import generate_study_plan
from ai.mentor_module.placement_prep import get_placement_advice
from database_manager import (
    get_academic_memory, update_academic_memory, get_latest_study_plan,
    get_mentor_session, create_mentor_session, update_mentor_session_messages, prune_mentor_sessions,
    update_mentor_session_title, get_learning_profile, ensure_learning_profile_exists
)

mentor_ai_bp = Blueprint("mentor_ai", __name__, url_prefix="/api/mentor")

@mentor_ai_bp.route("/chat", methods=["POST"])
@login_required(role='Student')
def mentor_chat():
    username = flask_session.get("username")
    if not username:
        return jsonify({"success": False, "error": "Not logged in"}), 401

    data = request.get_json() or {}
    user_input = data.get("message", "")
    session_id = data.get("session_id")
    
    if not session_id:
        session_id = str(uuid.uuid4())

    # Fetch context
    ensure_learning_profile_exists(username)
    learning_profile = get_learning_profile(username)
    memory_data = get_academic_memory(username)
    goals_data = list_goals(username)

    # Stage 7A: Build comprehensive shared student context
    from services.student_context_service import build_student_context
    import database_manager
    student_context = build_student_context(username, database_manager)

    # Stage 7C & 7D: Retrieve personalized DB resources first, fallback to trusted online discovery if insufficient
    available_resources = []
    has_strong_db_match = False

    try:
        from services.resource_recommendation_service import get_personalized_resources
        db_res = get_personalized_resources(username, database_manager, limit=5, current_query=user_input) or []
        for r in db_res:
            item = dict(r)
            item["source"] = "EduMinds Database"
            item["link"] = r.get("link") or r.get("url") or ""
            available_resources.append(item)
            if r.get("recommendation_score", 0) >= 80:
                has_strong_db_match = True
    except Exception:
        db_res = []

    # If no strong database resource matches the query topic, trigger trusted online discovery
    if not has_strong_db_match and user_input:
        try:
            from services.online_resource_search_service import search_trusted_online_resources
            online_res = search_trusted_online_resources(query=user_input, limit=3, only_trusted=True) or []
            for o in online_res:
                domain = o.get("domain") or "Online"
                available_resources.append({
                    "title": o.get("title", "Resource"),
                    "link": o.get("url", ""),
                    "description": o.get("description", ""),
                    "category": domain.title(),
                    "source": f"Trusted Online Source ({domain})",
                    "domain": domain,
                    "is_trusted": True
                })
        except Exception:
            pass

    # Load session history
    session = get_mentor_session(session_id)
    if not session:
        title = generate_session_title(user_input)
        create_mentor_session(username, session_id, title)
        prune_mentor_sessions(username, 20)
        session_messages = []
        session_title = title
    else:
        session_messages = session.get("messages", [])
        session_title = session.get("title", "New Study Session")
        
        # Auto-rename on first meaningful query if title is default
        if session_title == "New Study Session":
            session_title = generate_session_title(user_input)
            update_mentor_session_title(session_id, session_title)

    # Get response using full DB history, shared student context, and available resources
    response_text = get_mentor_response(
        user_input, session_messages, memory_data, goals_data, learning_profile,
        session_title=session_title, session_id=session_id, student_context=student_context,
        available_resources=available_resources
    )


    # Append and save
    session_messages.append({"role": "user", "message": user_input})
    session_messages.append({"role": "model", "message": response_text})
    update_mentor_session_messages(session_id, session_messages)

    # Record meaningful AI Mentor topic for Daily Quiz readiness (non-blocking)
    try:
        from services.daily_readiness_service import record_mentor_learning_topic
        record_mentor_learning_topic(username, user_input, session_id=session_id)
    except Exception:
        pass
    
    # Sprint 5.7: Background Learning Tasks (Latency Optimization)
    # Move heavy LLM memory and signal extraction to a non-blocking thread
    import threading
    import copy

    def _background_learning_tasks(bg_username, bg_session_id, bg_user_input, bg_response_text, bg_session_messages, bg_memory_data):
        import logging
        logger = logging.getLogger("mentor_ai_bg")
        
        # 1. Background memory update
        try:
            from ai.mentor_module.mentor_memory import update_academic_memory_from_chat
            from database_manager import update_academic_memory
            new_memory = update_academic_memory_from_chat(bg_session_messages, bg_memory_data)
            update_academic_memory(bg_username, new_memory)
        except Exception as e:
            logger.error(f"Background memory update error: {e}")

        # 2. Silent Learning Signal Extraction
        try:
            from ai.mentor_module.learning_signal_extractor import extract_learning_signal
            from db.learning_signal_repository import save_learning_signal
            signal = extract_learning_signal(bg_user_input, bg_response_text)
            if signal:
                save_learning_signal(bg_username, bg_session_id, signal)
        except Exception as e:
            logger.error(f"Background signal extraction error: {e}")

        # 3. Silent Learning Profile Update
        try:
            from ai.mentor_module.profile_update_engine import run_profile_update
            run_profile_update(bg_username)
        except Exception as e:
            logger.error(f"Background profile update error: {e}")

    # Launch background thread with deep copies of mutable states
    threading.Thread(
        target=_background_learning_tasks,
        args=(username, session_id, user_input, response_text, copy.deepcopy(session_messages), copy.deepcopy(memory_data))
    ).start()

    return jsonify({
        "success": True, 
        "response": response_text, 
        "session_id": session_id,
        "title": session_title,
        "message_count": len(session_messages)
    })

@mentor_ai_bp.route("/session/<session_id>", methods=["GET"])
@login_required(role='Student')
def get_session(session_id):
    username = flask_session.get("username")
    if not username:
        return jsonify({"success": False, "error": "Not logged in"}), 401
        
    session = get_mentor_session(session_id)
    if not session or session.get("username") != username:
        return jsonify({"success": False, "error": "Session not found"}), 404
        
    return jsonify({
        "success": True,
        "session_id": session_id,
        "title": session.get("title", "New Study Session"),
        "messages": session.get("messages", [])
    })

@mentor_ai_bp.route("/session/new", methods=["POST"])
@login_required(role='Student')
def new_session():
    username = flask_session.get("username")
    if not username:
        return jsonify({"success": False, "error": "Not logged in"}), 401
    
    session_id = str(uuid.uuid4())
    create_mentor_session(username, session_id, "New Study Session")
    prune_mentor_sessions(username, 20)
    
    return jsonify({"success": True, "session_id": session_id})

@mentor_ai_bp.route("/goals", methods=["GET", "POST", "PUT"])
@login_required(role='Student')
def manage_goals():
    username = flask_session.get("username")
    if not username:
        return jsonify({"success": False, "error": "Not logged in"}), 401

    if request.method == "GET":
        goals = list_goals(username)
        return jsonify({"success": True, "goals": goals})
    
    if request.method == "POST":
        data = request.get_json() or {}
        add_goal(username, data.get("title", ""), data.get("description", ""), data.get("target_date", ""))
        return jsonify({"success": True})
        
    if request.method == "PUT":
        data = request.get_json() or {}
        complete_goal(username, data.get("goal_id"))
        return jsonify({"success": True})

@mentor_ai_bp.route("/plan", methods=["GET", "POST"])
@login_required(role='Student')
def study_plan():
    username = flask_session.get("username")
    if not username:
        return jsonify({"success": False, "error": "Not logged in"}), 401

    if request.method == "GET":
        plan = get_latest_study_plan(username)
        return jsonify({"success": True, "plan": plan})
        
    if request.method == "POST":
        memory_data = get_academic_memory(username)
        goals_data = list_goals(username)
        new_plan = generate_study_plan(username, memory_data, goals_data)
        return jsonify({"success": True, "plan": new_plan})

@mentor_ai_bp.route("/placement", methods=["POST"])
@login_required(role='Student')
def placement():
    data = request.get_json() or {}
    inquiry = data.get("inquiry", "")
    advice = get_placement_advice(inquiry)
    return jsonify({"success": True, "advice": advice})
