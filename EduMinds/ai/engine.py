from ai.ai_service import ai_service
from ai.prompts import COUNSELOR_SYSTEM, MENTOR_SYSTEM
from ai.emotion_detector import get_emotion_from_text, HF_AVAILABLE
from ai.retrieval import rag_retrieve_multi, _smart_mentor
from ai.analytics import analyze_mood_data, analyze_mood_trend

import json
import re


# ============================================================
# GENERIC AI SERVICE HELPER
# ============================================================

def _ai_service_response(prompt, history, system):
    if not ai_service.is_available():
        raise ImportError("AI service not available")

    messages = []

    for m in history[-8:]:
        role = "user" if m["role"] == "user" else "model"

        messages.append({
            "role": role,
            "text": m.get("message", "")
        })

    messages.append({
        "role": "user",
        "text": prompt
    })

    result = ai_service.generate_with_history(
        messages,
        system=system,
        max_tokens=450
    )

    if result is None:
        raise RuntimeError("AI service returned no response")

    return result


# ============================================================
# GREETING DETECTION
# ============================================================

def is_pure_greeting(text: str) -> bool:
    cleaned = re.sub(
        r'[^a-z\s]',
        '',
        text.lower()
    ).strip()

    greetings = {
        "hi",
        "hello",
        "hey",
        "hii",
        "hiiii",
        "good morning",
        "good afternoon",
        "good evening",
        "good night",
        "hey there",
        "hello there",
        "hi there",
        "hi how are you",
        "how are you"
    }

    return cleaned in greetings


# ============================================================
# AI COUNSELOR
# ============================================================

def get_counselor_response(
    user_input,
    emotion,
    history=None,
    memory=None,
    crisis_detected=False,
    crisis_severity=0
):
    history = history or []
    memory = memory or {}

    # --------------------------------------------------------
    # Deterministic greeting path
    # --------------------------------------------------------

    if not crisis_detected and is_pure_greeting(user_input):
        import random

        name = (
            memory.get("personal_info", {}).get("name", "")
            if isinstance(memory, dict)
            else ""
        )

        name_str = f" {name}" if name else ""

        greetings = [
            f"Hi{name_str}! It's nice to hear from you. How are you feeling today?",
            f"Hey{name_str}! Welcome back. How's your day going?",
            f"Hi there{name_str}! I'm here with you. What's on your mind today?",
            f"Hello{name_str}! It's good to hear from you. How are things today?"
        ]

        return random.choice(greetings)

    # --------------------------------------------------------
    # Memory
    # --------------------------------------------------------

    memory_str = (
        json.dumps(memory, indent=2)
        if memory
        else "{}"
    )

    import logging

    mem_logger = logging.getLogger("memory_pipeline")
    crisis_logger = logging.getLogger("crisis_pipeline")

    mem_logger.info(
        f"Engine generating response with memory:\n{memory_str}"
    )

    # --------------------------------------------------------
    # Counselor system prompt
    # --------------------------------------------------------

    system_prompt = f"""
You are EduMinds, a highly trained, empathetic, and professional AI counselor for university students.

You have access to relevant conversation memory. Use it to maintain continuity and personalize support, but do not unnecessarily reveal or mention previous conversations.

For simple greetings (e.g., "hi", "hello", "good morning"), respond warmly and naturally without immediately bringing up previous emotional states, problems, or conversations.

Use remembered context only when it is relevant to the student's current message or when the student explicitly asks about the past.

Prioritize the student's current message and emotional needs.

CRITICAL INSTRUCTIONS:

1. If the user asks a direct question about themselves (e.g., "What is my name?", "What year am I in?", "What subject do I like?", "What am I stressed about?"), YOU MUST answer directly using the Stored Conversation Memory below. Do NOT ask them to repeat the information or pretend you don't know.

2. If multiple concerns exist in memory (e.g., exams, financial, family), you MUST combine them naturally when referencing their stress, or occasionally summarize the discussion to show you are listening.

3. MEMORY PRIORITY:
CURRENT MESSAGE > CURRENT CONVERSATION CONTEXT > RELEVANT MEMORY.

Never allow irrelevant old memories to dominate the response.

CONVERSATION QUALITY RULES:

1. NO CLICHES:
Strictly avoid repetitive, robotic phrases like "I understand", "I'm here for you", "That sounds difficult", or "Tell me more".

2. NATURAL VARIETY:
Vary your sentence structures and vocabulary. Speak like a real human counselor.

3. CONTEXT-AWARE QUESTIONS:
Your follow-up questions must be highly specific to the context.

4. BALANCE EMPATHY & ACTION:
Do not just validate feelings. Combine emotional validation with gentle, practical guidance.

5. SMALL ACHIEVABLE ACTIONS:
Suggest tiny, actionable steps such as creating a study schedule, taking a short walk, practicing breathing exercises, taking breaks, or breaking large goals into smaller tasks.

6. SPECIALIZED STYLES:

- Academic/Placement Stress:
  Focus on breaking down tasks, study planning, and managing fear of results.

- Anxiety/Burnout:
  Focus on grounding techniques, breathing, reducing overwhelming feelings, and taking breaks.

- Depression/Homesickness:
  Focus on connection with friends or relatives, gentle routines, and self-compassion.

- Family/Financial/Relationship:
  Focus on communication, boundaries, and how it impacts daily life.

7. KEEP IT CONCISE:
Keep responses to 3-4 natural sentences. Do not overwhelm the student.

Stored Conversation Memory:
{memory_str}
"""

    # --------------------------------------------------------
    # Crisis handling
    # --------------------------------------------------------

    if crisis_detected:
        try:
            import os

            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "regional_config.json"
            )

            with open(config_path, "r") as f:
                regional_config = json.load(f)

            region = regional_config.get(
                "region",
                "Unknown"
            )

            emergency = regional_config.get(
                "emergency_number",
                "112"
            )

            crisis_logger.info(
                "[Crisis] Regional Resources Loaded"
            )

            trusted = ", ".join(
                regional_config.get(
                    "trusted_contacts",
                    []
                )
            )

            helplines = "\n".join(
                [
                    f"- {k}: {v}"
                    for k, v in regional_config.get(
                        "helplines",
                        {}
                    ).items()
                ]
            )

            if crisis_severity == 1:

                severity_instructions = """
- Provide deep empathy and practical coping suggestions.
- Validate their exhaustion or distress.
- Do NOT output emergency numbers or helplines.
"""

            elif crisis_severity == 2:

                severity_instructions = f"""
- Provide strong acknowledgement and validation.
- Encourage them to contact trusted people: {trusted}.
- Do NOT output emergency numbers unless they explicitly state a plan to harm themselves.
"""

            elif crisis_severity == 4:
                return f"If you are in immediate danger, please contact emergency services immediately.\n\nEmergency Number: {emergency}\n\nHelplines:\n{helplines}"

            else:

                severity_instructions = f"""
- Provide compassionate acknowledgement.
- Encourage immediate support from trusted contacts: {trusted}.
- Provide these regional emergency resources:

{helplines}

Emergency Number: {emergency}
"""

            system_prompt += f"""

*** CRISIS PROTOCOL ACTIVE (Severity {crisis_severity}) ***

The user is experiencing significant distress.

While continuing to use the Stored Conversation Memory and answering direct questions normally, you MUST ALSO follow these crisis guidelines for your response:

{severity_instructions}

CRITICAL RULES FOR ALL CRISIS LEVELS:

- Dynamically adapt your response. Do not use a fixed crisis template.
- Combine empathetic validation with practical safety guidance.
- ALWAYS use their Conversation Memory to ask a context-aware follow-up question.
- Do NOT ignore their direct questions.
- If they ask about themselves, answer it using Memory, then provide support.
- Do not provide a generic crisis script or overwhelm the student with information.
"""

        except Exception as e:
            crisis_logger.error(
                f"[Crisis] Failed to load regional resources: {e}"
            )

    if ai_service.is_available():
        try:
            return _ai_service_response(
                user_input,
                history,
                system_prompt
            )
        except Exception as e:
            print(f"[AI Counselor] {e}")

    if crisis_detected:
        return (
            "I’m sorry you’re carrying this much right now. Please contact "
            "someone you trust and stay with them, and use your local emergency "
            "services if you may hurt yourself. Are you in immediate danger "
            "right now?"
        )

    return (
        "It sounds like this is weighing on you. Try taking one small step "
        "toward what you need today, and tell me what feels hardest right now."
    )


def smart_counselor_response(user_input):
    emotion = get_emotion_from_text(user_input)
    return get_counselor_response(
        user_input,
        emotion,
        history=[],
        memory={}
    )


def smart_mentor_response(user_input):
    return get_mentor_response(user_input)


def get_mentor_response(
    user_input,
    history=None,
    gemini_key="",
    openai_key="",
    student_context=None
):
    history = history or []
    student_context = student_context or {}

    # Existing RAG
    rag_response = rag_retrieve_multi(
        user_input,
        domain="mentor",
        top_k=3
    )

    context_parts = []

    try:
        profile = student_context.get("student_profile", {})
        memory = student_context.get("academic_memory", {})
        goals = student_context.get("active_goals", [])
        study_plan = student_context.get("latest_study_plan", {})

        if profile:
            context_parts.append(
                "STUDENT PROFILE:\n"
                f"Name: {profile.get('name', 'Not provided')}\n"
                f"Department: {profile.get('department', 'Not provided')}\n"
                f"Year of study: {profile.get('year_of_study', 'Not provided')}\n"
                f"Skills/Interests: {profile.get('skill', 'Not provided')}\n"
                f"Bio: {profile.get('bio', 'Not provided')}"
            )

        if memory:
            context_parts.append(
                "ACADEMIC MEMORY:\n"
                f"Learning style: {memory.get('learning_style', 'Not provided')}\n"
                f"Preferred study times: {memory.get('preferred_study_times', 'Not provided')}\n"
                f"Strong subjects: {memory.get('strong_subjects', [])}\n"
                f"Weak subjects: {memory.get('weak_subjects', [])}"
            )

        if goals:
            context_parts.append(
                "ACTIVE GOALS:\n" +
                json.dumps(goals, indent=2)
            )

        if study_plan:
            context_parts.append(
                "CURRENT STUDY PLAN:\n" +
                json.dumps(study_plan, indent=2)
            )

    except Exception as e:
        print(f"[AIMentorContext] {e}")

    personalized_context = ""

    if context_parts:
        personalized_context = (
            "\n\nSTUDENT INFORMATION:\n"
            + "\n\n".join(context_parts)
            + "\n\n"
            "Use this information to personalize your response. "
            "Do not repeatedly ask for information already provided. "
            "Prioritize the student's current question."
        )

    rag_context = ""

    if rag_response:
        rag_context = (
            "\n\nRELEVANT LEARNING CONTEXT:\n"
            + str(rag_response)
        )

    mentor_prompt = (
        user_input
        + personalized_context
        + rag_context
    )

    if ai_service.is_available():
        try:
            return _ai_service_response(
                mentor_prompt,
                history,
                MENTOR_SYSTEM
            )
        except Exception as e:
            print(f"[AI Mentor] {e}")

    # Existing fallback
    return (
        rag_response
        if rag_response
        else _smart_mentor(user_input)
    )