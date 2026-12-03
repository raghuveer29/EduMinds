"""
EduMinds AI – Pending Action Manager  (Sprint 5.3.2)
===================================================
Manages Pending Teaching Actions inside the current Mentor Session.
If a student replies positively to a suggested follow-up, this module
detects the continuation and injects specific prompt instructions.

Pending Context Schema:
{
    "action":        "SHOW_EXAMPLE" | "PRACTICE" | "NEXT_LESSON" | "SHOW_DIAGRAM" | "SHOW_RECAP" | "EXAM_QUESTION" | "MEMORY_TRICK" | "INTERVIEW_QUESTION",
    "topic":         "DBMS" | "Python loops" | etc.,
    "created_at":    "2026-08-06T20:15:31",
    "status":        "pending" | "executed" | "expired",
    "expires_after": 1  # turns
}
"""

import logging
from datetime import datetime, timezone

from db.academic_repository import get_mentor_session, update_mentor_session_pending_context

logger = logging.getLogger(__name__)

# ── Continuation Detection Keywords ───────────────────────────────────────
_CONTINUATION_KEYWORDS = {
    "yes", "yeah", "ok", "okay", "continue", "next", "go on", "show me",
    "practice", "let's do it", "sure", "please", "yep", "do it"
}

def is_continuation_reply(user_input: str) -> bool:
    """
    Return True if the user reply matches one of the continuation keywords.
    """
    clean = user_input.lower().strip().replace(".", "").replace("!", "")
    return clean in _CONTINUATION_KEYWORDS

def create_pending_action(session_id: str, action: str, topic: str) -> None:
    """
    Create and persist a new pending action context inside the session.
    """
    try:
        context = {
            "action": action,
            "topic": topic,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "pending",
            "expires_after": 1
        }
        update_mentor_session_pending_context(session_id, context)
        logger.debug("Pending action created for session %s: %s (%s)", session_id, action, topic)
    except Exception as e:
        logger.error("Failed to create pending action for %s: %s", session_id, e)

def check_and_execute_pending_action(session_id: str, user_input: str) -> str | None:
    """
    Analyze the student query against any pending actions.
    If it is a valid continuation, returns the system instruction to execute,
    and automatically clears the pending action.
    If the student changed topic, discards/expires the pending action.

    Returns
    -------
    str | None
        The prompt instructions to inject, or None.
    """
    try:
        session = get_mentor_session(session_id)
        if not session:
            return None

        pending = session.get("pending_context")
        if not pending or pending.get("status") != "pending":
            return None

        action = pending.get("action")
        topic = pending.get("topic", "the concept")

        # ── Expiration check: did they change topic? ──────────────────────
        is_continue = is_continuation_reply(user_input)
        
        # We also check if the user query mentions the topic name directly
        mentions_topic = topic.lower() in user_input.lower()

        if not is_continue and not mentions_topic:
            # Student asked something completely different -> Discard/Expire pending
            logger.debug(
                "Pending action expired for session %s — student changed topic: %r",
                session_id, user_input
            )
            update_mentor_session_pending_context(session_id, {})
            return None

        # ── Valid Continuation -> Build Prompt Instruction ────────────────
        instruction = None
        
        if action == "SHOW_EXAMPLE":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by providing ONE clear, real-life example about {}."
            ).format(topic)
            
        elif action == "PRACTICE":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by providing ONE simple practice or exercises question about {}."
            ).format(topic)
            
        elif action == "NEXT_LESSON":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by introducing the next logical lesson or sub-concept of {}."
            ).format(topic)
            
        elif action == "SHOW_DIAGRAM":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by showing a simple ASCII diagram representing {}."
            ).format(topic)
            
        elif action == "SHOW_RECAP":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by providing a quick recap summary of {}."
            ).format(topic)
            
        elif action == "EXAM_QUESTION":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by sharing one important exam-style question about {}."
            ).format(topic)
            
        elif action == "MEMORY_TRICK":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by giving a helpful memory trick or mnemonic for {}."
            ).format(topic)
            
        elif action == "INTERVIEW_QUESTION":
            instruction = (
                "The student accepted your previous suggestion. "
                "Continue naturally by asking a typical technical interview question about {}."
            ).format(topic)

        # Clear/execute pending action immediately (auto-clear rule, using save_pending_context to preserve rotation state)
        save_pending_context(session_id, {})
        
        if instruction:
            logger.info("Executing pending action %s for session %s", action, session_id)
            return instruction

    except Exception as e:
        logger.error("Error executing pending action for %s: %s", session_id, e)
        
    return None


def extract_topic(user_input: str) -> str:
    """
    Extract the core topic string from the student's query.
    """
    query = user_input.lower().strip()
    # Remove common prefixes
    for prefix in ["what is a ", "what is ", "define ", "explain ", "teach me ", "teach ", "revise ", "revision on ", "summary of "]:
        if query.startswith(prefix):
            query = query[len(prefix):]
    # Remove common suffixes
    for suffix in [" for 10 marks", " marks", " exam", " vtu", " please"]:
        if query.endswith(suffix):
            query = query[:-len(suffix)]
    
    # Capitalize words nicely
    words = [w.capitalize() for w in query.strip().split()]
    topic = " ".join(words)
    return topic if topic else "the concept"


_ACTION_TYPE_MAP = {
    "example": "SHOW_EXAMPLE",
    "diagram": "SHOW_DIAGRAM",
    "practice": "PRACTICE",
    "recap": "SHOW_RECAP",
    "continue": "NEXT_LESSON",
    "exercise": "PRACTICE",
    "predict": "PRACTICE",
    "exam_question": "EXAM_QUESTION",
    "memory_trick": "MEMORY_TRICK",
    "quiz": "PRACTICE",
    "interview_q": "INTERVIEW_QUESTION"
}


def build_pending_context(flow_decision, user_input: str) -> dict | None:
    """
    Converts a FlowDecision into a Pending Teaching Context dictionary.
    """
    if not flow_decision:
        return None
        
    topic = extract_topic(user_input)
    action = _ACTION_TYPE_MAP.get(flow_decision.follow_up, "SHOW_EXAMPLE")
    
    return {
        "action": action,
        "topic": topic,
        "flow_type": flow_decision.flow_type,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
        "expires_after": 1
    }



def save_pending_context(session_id: str, pending_context: dict | None) -> None:
    """
    Persist the pending context dict to the SQLite database, preserving last_practice_type.
    """
    try:
        ctx = pending_context if pending_context else {}
        
        # Always merge/preserve existing last_practice_type if not explicitly overwritten
        if "last_practice_type" not in ctx:
            session = get_mentor_session(session_id)
            if session:
                last_type = session.get("pending_context", {}).get("last_practice_type")
                if last_type:
                    ctx["last_practice_type"] = last_type
                    
        update_mentor_session_pending_context(session_id, ctx)
    except Exception as e:
        logger.error("Failed to save pending context for session %s: %s", session_id, e)


