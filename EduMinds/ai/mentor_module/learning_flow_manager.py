"""
EduMinds AI – Learning Flow Manager  (Sprint 5.3.1)
===================================================
Intelligently determines the natural next learning step for a student
based on the query type and conversation history.

Key Goals:
  - Personalise follow-up suggestions (don't repeat robotic questions).
  - Offer exactly ONE natural next step.
  - Never force the student.
  - Avoid numbered lists or robotic menus.

Flow Types:
  - Definition
  - Explanation
  - Teaching Lesson
  - Programming
  - Exam Answer
  - Revision
  - Interview
  - General Conversation
"""

import re
import random
import logging

logger = logging.getLogger(__name__)

# ── Rotation Option Pools ──────────────────────────────────────────────────
_FLOW_OPTIONS = {
    "Definition": [
        {"type": "example", "text": "Would you like a quick real-world example of this?"},
        {"type": "diagram", "text": "Want a simple diagram to help visualize it?"},
        {"type": "practice", "text": "Shall we try a quick practice question to test your understanding?"}
    ],
    "Explanation": [
        {"type": "example", "text": "Would you like a concrete example to see how this works?"},
        {"type": "practice", "text": "Shall we solve a quick problem on this together?"},
        {"type": "recap", "text": "Want a quick recap of the key points?"}
    ],
    "Teaching Lesson": [
        {"type": "practice", "text": "Shall we try a quick practice question to test your understanding?"},
        {"type": "continue", "text": "Ready to move on to the next lesson?"},
        {"type": "recap", "text": "Would you like a brief summary before we continue?"}
    ],
    "Programming": [
        {"type": "exercise", "text": "Want to try a small coding puzzle on this?"},
        {"type": "predict", "text": "Shall we try to predict the output of a short code snippet?"}
    ],
    "Exam Answer": [
        {"type": "exam_question", "text": "Should we practice an important exam question on this topic?"},
        {"type": "memory_trick", "text": "Would you like a quick memory trick to remember this concept?"}
    ],
    "Revision": [
        {"type": "quiz", "text": "Ready for a quick 1-question quiz to test your memory?"}
    ],
    "Interview": [
        {"type": "interview_q", "text": "Want to try answering a typical interview question on this?"}
    ],
}

def detect_flow_type(user_input: str) -> str:
    """
    Classify the student query into one of the known learning flow types.
    """
    query = user_input.lower().strip()

    # General greeting / conversational fallbacks
    if query in {"hi", "hello", "hey", "hola", "gm", "gn", "thanks", "thank you", "ok", "yes", "no", "bye"}:
        return "General Conversation"

    # Exam Mode
    if any(k in query for k in ["exam", "vtu", "10 marks", "marks", "marks question", "vtu question"]):
        return "Exam Answer"

    # Revision Mode
    if any(k in query for k in ["revise", "revision", "summary", "recap"]):
        return "Revision"

    # Interview Mode
    if any(k in query for k in ["interview", "placement", "coding interview", "hr interview"]):
        return "Interview"

    # Teaching Lesson Mode
    if any(k in query for k in ["teach", "lesson"]):
        return "Teaching Lesson"

    # Programming Mode
    if any(k in query for k in ["code", "program", "python", "java", "snippet", "syntax", "compile"]):
        return "Programming"


    # Definition Mode
    if query.startswith("what is") or query.startswith("define") or query.endswith("?"):
        if len(query.split()) < 5:
            return "Definition"

    # Explanation Mode (default for standard queries)
    return "Explanation"

def get_last_used_followup(history: list[dict]) -> str | None:
    """
    Inspect the recent model messages in the conversation history
    to see what follow-up type was last used.
    """
    if not history:
        return None

    # Inspect last 2 model replies
    model_replies = [m.get("message", "") for m in history if m.get("role") == "model"]
    for reply in reversed(model_replies[:2]):
        reply_lower = reply.lower()
        if "example" in reply_lower:
            return "example"
        if "diagram" in reply_lower:
            return "diagram"
        if "quiz" in reply_lower:
            return "quiz"
        if "practice" in reply_lower or "solve" in reply_lower:
            return "practice"
        if "lesson" in reply_lower or "move on" in reply_lower:
            return "continue"
        if "coding puzzle" in reply_lower or "exercise" in reply_lower:
            return "exercise"
        if "exam question" in reply_lower:
            return "exam_question"
        if "interview question" in reply_lower:
            return "interview_q"
        if "memory trick" in reply_lower:
            return "memory_trick"

    return None

class FlowDecision:
    def __init__(self, flow_type: str, follow_up: str, instruction: str):
        self.flow_type = flow_type
        self.follow_up = follow_up
        self.instruction = instruction


def decide_next_step(user_input: str, history: list[dict]) -> FlowDecision | None:
    """
    Decide the best next learning step instruction block to suggest to the LLM.
    Returns FlowDecision or None.
    """
    try:
        flow_type = detect_flow_type(user_input)
        if flow_type == "General Conversation":
            logger.debug("Flow type classified as general conversation. No follow-up injected.")
            return None

        options = _FLOW_OPTIONS.get(flow_type, [])
        if not options:
            return None

        if flow_type == "Teaching Lesson":
            chosen = next(
                (opt for opt in options if opt["type"] == "practice"),
                options[0]
            )
        else:
            # Filter out the last used follow-up type to avoid repeating
            last_used = get_last_used_followup(history)
            valid_options = [opt for opt in options if opt["type"] != last_used]

            # Fallback to all options if all were filtered
            if not valid_options:
                valid_options = options

            # Pick one next step option
            chosen = random.choice(valid_options)
        
        instruction = (
            "At the end of your response, naturally and encouragingly offer "
            "the following next learning step: '{}'\n"
            "Keep the suggestion completely conversational and avoid numbered choices."
        ).format(chosen["text"])

        logger.debug("Learning flow decision: type=%s, suggestion=%r, follow_up=%s", flow_type, chosen["text"], chosen["type"])
        return FlowDecision(
            flow_type=flow_type,
            follow_up=chosen["type"],
            instruction=instruction
        )

    except Exception as e:
        logger.error("Error in learning flow manager: %s", e)
        return None


