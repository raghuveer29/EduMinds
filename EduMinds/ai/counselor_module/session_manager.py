"""
EduMinds AI – Counselor Module: Session Manager
Manages anonymous UUID sessions for the counselor API layer.
"""
import uuid
from ai.counselor_module.chat_repository import (
    ensure_session, save_message, get_history as _get_history,
    clear_history as _clear_history
)
from ai.counselor_module.chat_engine import (
    get_response, detect_emotion, compute_stress_score, classify_stress,
)


_session_profiles = {}

def new_session() -> str:
    sid = str(uuid.uuid4())
    ensure_session(sid)
    return sid


def send_message(session_uuid: str, user_text: str,
                 camera_emotion: str = None) -> dict:
    """
    Full send-message flow:
      1. Ensure session exists
      2. Get chat history for context
      3. Generate response + sentiment
      4. Persist both sides
    Returns structured dict for API response.
    """
    ensure_session(session_uuid)
    history = _get_history(session_uuid, limit=20)

    # --- SPRINT 3: RISK ASSESSMENT (Backend Only) ---
    try:
        from ai.risk_assessment import analyze_conversation
        import logging
        risk_logger = logging.getLogger(__name__)
        
        from datetime import datetime
        
        def parse_ts(ts):
            if not ts: return datetime.utcnow()
            try:
                return datetime.fromisoformat(ts.replace("Z", "+00:00").split(".")[0])
            except ValueError:
                try:
                    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    return datetime.utcnow()
                    
        # Combine history with the new message for analysis
        current_messages = list(history) if history else []
        current_messages.append({
            "role": "user", 
            "content": user_text, 
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        })
        
        # --- SPRINT 2.1: CURRENT SESSION BOUNDARY ---
        # Only pass messages from the *active* session (no gap > 60 mins)
        # to the distress accumulator to prevent old distress from leaking.
        _session_boundary_reset = False
        session_messages = []
        if current_messages:
            session_messages.append(current_messages[-1])
            for i in range(len(current_messages)-2, -1, -1):
                msg_curr = current_messages[i+1]
                msg_prev = current_messages[i]
                t_curr = parse_ts(msg_curr.get("timestamp"))
                t_prev = parse_ts(msg_prev.get("timestamp"))
                
                if (t_curr - t_prev).total_seconds() > 3600: # 60 minutes
                    _session_boundary_reset = True
                    break
                session_messages.insert(0, msg_prev)
        
        risk_analysis = analyze_conversation(session_messages)
        
        # Update or Create Session Support Profile
        from datetime import datetime
        existing_profile = _session_profiles.get(session_uuid, {})
        
        # --- GRADUAL POPUP CYCLE LOGIC ---
        recommend = risk_analysis.get("recommended_human_counselor", False)
        risk_level = risk_analysis.get("risk_level", "LOW")
        distress = risk_analysis.get("distress_score", 0)

        # 60-min session boundary: reset gradual popup cycle for new session
        if _session_boundary_reset:
            existing_profile["popup_fired"] = False
            existing_profile["popup_pending"] = False

        # Read state variables
        popup_fired = existing_profile.get("popup_fired", False)
        popup_pending = existing_profile.get("popup_pending", False)

        if risk_level == "HIGH":
            # Immediate crisis bypasses gradual logic entirely
            recommend = True
            existing_profile["popup_pending"] = True
            existing_profile["counselor_cooldown"] = True  # kept for crisis compat
        else:
            # Gradual logic
            if distress < 50:
                popup_fired = False
                existing_profile["popup_fired"] = False

            if distress >= 50 and not popup_fired and not popup_pending:
                recommend = True
                popup_fired = True
                popup_pending = True
                existing_profile["popup_fired"] = True
                existing_profile["popup_pending"] = True
            elif popup_fired and distress >= 50:
                recommend = False
            elif popup_pending:
                recommend = False
            else:
                recommend = False
            
        existing_profile.update({
            "current_risk_level": risk_level,
            "current_emotion": risk_analysis.get("emotion", "Neutral"),
            "primary_concern": risk_analysis.get("primary_concern", "General Support"),
            "recommended_human_counselor": recommend,
            "distress_score": distress,
            "last_updated": datetime.utcnow().isoformat()
        })
        _session_profiles[session_uuid] = existing_profile
        
        risk_logger.info("Current Session Support Profile:")
        risk_logger.info(f"Risk Level: {_session_profiles[session_uuid]['current_risk_level']}")
        risk_logger.info(f"Emotion: {_session_profiles[session_uuid]['current_emotion']}")
        risk_logger.info(f"Concern: {_session_profiles[session_uuid]['primary_concern']}")
        risk_logger.info(f"Recommended Human Counselor: {_session_profiles[session_uuid]['recommended_human_counselor']}")
        risk_logger.info(f"Last Updated: {_session_profiles[session_uuid]['last_updated']}")
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Risk Assessment Engine failed: {str(e)}")
    # ------------------------------------------------
    # --- SPRINT 3.6: INTELLIGENT CONVERSATION MEMORY ---
    try:
        from ai.memory_manager import update_conversation_memory
        import json
        current_memory = _session_profiles.get(session_uuid, {}).get("memory", {})
        
        current_messages = list(history) if history else []
        current_messages.append({"role": "user", "content": user_text})
        
        new_memory = update_conversation_memory(current_messages, current_memory)
        
        if session_uuid not in _session_profiles:
            _session_profiles[session_uuid] = {}
        _session_profiles[session_uuid]["memory"] = new_memory
        
        import logging
        mem_logger = logging.getLogger("memory_pipeline")
        mem_logger.info(f"Conversation Memory Updated:\n{json.dumps(new_memory, indent=4)}")
        
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Memory extraction failed: {str(e)}")
        new_memory = _session_profiles.get(session_uuid, {}).get("memory", {})
    # ---------------------------------------------------

    result = get_response(user_text, history=history, emotion=camera_emotion, memory=new_memory)

    save_message(session_uuid, "user", user_text,
                 emotion=result["emotion"], stress_score=result["stress_score"])
    save_message(session_uuid, "assistant", result["reply"],
                 emotion="neutral", stress_score=0.0)

    # IMMEDIATE CRISIS OVERRIDE:
    # If the safety layer detected an explicit crisis (bypassing normal distress),
    # force the human counselor recommendation to True.
    if result.get("crisis"):
        if session_uuid not in _session_profiles:
            _session_profiles[session_uuid] = {}
        _session_profiles[session_uuid]["recommended_human_counselor"] = True
        _session_profiles[session_uuid]["current_risk_level"] = "HIGH"
        _session_profiles[session_uuid]["counselor_cooldown"] = True

    # Expose the support recommendation to the frontend
    recommend_human_counselor = _session_profiles.get(session_uuid, {}).get("recommended_human_counselor", False)
    
    conversation_summary = None
    if recommend_human_counselor:
        try:
            from ai.risk_assessment import generate_conversation_summary
            current_messages = list(history) if history else []
            current_messages.append({"role": "user", "content": user_text})
            risk_level = _session_profiles.get(session_uuid, {}).get("current_risk_level", "LOW")
            conversation_summary = generate_conversation_summary(current_messages, risk_level)
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Summary generation failed: {str(e)}")

    return {
        "success": True,
        "reply": result["reply"],
        "recommend_human_counselor": recommend_human_counselor,
        "conversation_summary": conversation_summary,
        "sentiment": {
            "emotion": result["emotion"],
            "confidence": result["confidence"],
            "stress_score": result["stress_score"],
            "stress_category": result["stress_category"],
            "distress_score": _session_profiles.get(session_uuid, {}).get("distress_score", 0),
        },
        "crisis": result["crisis"],
        "crisis_severity": result.get("crisis_severity", 0),
        "session_uuid": session_uuid,
    }


def get_session_history(session_uuid: str, limit: int = 50) -> dict:
    ensure_session(session_uuid)
    messages = _get_history(session_uuid, limit=limit)
    
    recommend_human_counselor = _session_profiles.get(session_uuid, {}).get("recommended_human_counselor", False)
    crisis = _session_profiles.get(session_uuid, {}).get("current_risk_level") == "HIGH"
    
    conversation_summary = None
    if recommend_human_counselor:
        try:
            from ai.risk_assessment import generate_conversation_summary
            risk_level = _session_profiles.get(session_uuid, {}).get("current_risk_level", "LOW")
            conversation_summary = generate_conversation_summary(messages, risk_level)
        except Exception:
            pass

    return {
        "success": True,
        "session_uuid": session_uuid,
        "message_count": len(messages),
        "messages": messages,
        "recommend_human_counselor": recommend_human_counselor,
        "crisis": crisis,
        "conversation_summary": conversation_summary
    }

def clear_session_chat(session_uuid: str) -> dict:
    ensure_session(session_uuid)
    _clear_history(session_uuid)
    # Reset gradual popup cycle on Clear Chat
    if session_uuid in _session_profiles:
        _session_profiles[session_uuid]["popup_fired"] = False
        _session_profiles[session_uuid]["popup_pending"] = False
        # Only clear recommendation flag if not in an active crisis
        if _session_profiles[session_uuid].get("current_risk_level") != "HIGH":
            _session_profiles[session_uuid]["recommended_human_counselor"] = False
    return {
        "success": True,
        "session_uuid": session_uuid
    }


def dismiss_popup(session_uuid: str) -> dict:
    """
    Called when student clicks 'Continue with AI' on the gradual popup.
    Clears popup_pending so the next threshold can fire when reached.
    Does NOT reset distress_score, crisis state, memory, or the 60-min boundary.
    """
    if session_uuid in _session_profiles:
        _session_profiles[session_uuid]["popup_pending"] = False
        # Mark recommendation as dismissed so page refresh does not re-show popup
        _session_profiles[session_uuid]["recommended_human_counselor"] = False
    return {"success": True, "session_uuid": session_uuid}


def get_emotional_summary(session_uuid: str) -> dict:
    """Compute current emotional state from session history."""
    messages = _get_history(session_uuid, limit=30)
    if not messages:
        return {
            "dominant_emotion": "neutral",
            "stress_score": 0.0,
            "stress_category": "LOW",
            "focus_areas": [],
        }
    user_msgs = [m for m in messages if m["role"] == "user"]
    from collections import Counter
    emotions = [detect_emotion(m["message"])[0] for m in user_msgs]
    dominant = Counter(emotions).most_common(1)[0][0] if emotions else "neutral"
    stress = compute_stress_score(messages)
    cat = classify_stress(stress)
    neg = [e for e in Counter(emotions) if e not in ("neutral", "joy")]
    focus_map = {
        "anxiety": "Exam/performance anxiety",
        "stress": "Academic workload management",
        "sadness": "Emotional wellbeing support",
        "loneliness": "Social connection & support",
        "anger": "Conflict resolution",
        "fear": "Managing uncertainty",
    }
    focus_areas = [focus_map.get(e, e.capitalize())
                   for e in sorted(neg, key=lambda x: emotions.count(x), reverse=True)[:2]]
    return {
        "dominant_emotion": dominant,
        "stress_score": stress,
        "stress_category": cat,
        "focus_areas": focus_areas or ["General wellbeing"],
    }

def discard_session_profile(session_uuid: str):
    """Discard the temporary session profile when the conversation ends."""
    if session_uuid in _session_profiles:
        del _session_profiles[session_uuid]
