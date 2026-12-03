"""
EduMinds AI – Daily Learning Readiness Service (Phase 1)
========================================================
1. Extracts & stores meaningful unique AI Tutor topics without extra LLM calls.
2. Aggregates today's unique topics from AI Tutor and AI Mentor.
3. Computes Daily Quiz eligibility readiness against configurable targets.

Note: 100% readiness means eligible to take the Daily Quiz, not topic mastery.
"""

import logging
import re

from ai.topic_normalizer import normalize_topic_name
from db.daily_learning_topic_repository import (
    get_today_learning_topics,
    upsert_daily_topic,
)

logger = logging.getLogger(__name__)

# ── Configurable Readiness Policy ─────────────────────────────────────────────
DAILY_TARGET_TOPICS = 3
MIN_MEANINGFUL_WORDS = 3
MIN_MEANINGFUL_CHARS = 12

_NON_MEANINGFUL_MESSAGES = {
    "hi", "hello", "hey", "hola", "gm", "gn", "good morning", "good evening",
    "good afternoon", "thanks", "thank you", "thx", "ty", "ok", "okay", "k",
    "yes", "no", "yep", "nope", "sure", "cool", "nice", "great", "got it",
    "bye", "goodbye", "see you", "help", "test", "testing",
}

_QUESTION_PREFIXES = (
    "can you please explain ",
    "could you explain ",
    "please explain ",
    "can you explain ",
    "tell me about ",
    "what is the difference between ",
    "difference between ",
    "what are the ",
    "what is a ",
    "what is an ",
    "what is ",
    "what are ",
    "how does ",
    "how do ",
    "how to ",
    "why does ",
    "why do ",
    "explain ",
    "define ",
    "teach me about ",
    "teach me ",
    "describe ",
    "summarize ",
)


def is_meaningful_tutor_query(question: str) -> bool:
    """
    Return True only for meaningful learning questions.
    Ignores greetings, thanks, confirmations, and very short messages.
    """
    if not question or not isinstance(question, str):
        return False

    cleaned = re.sub(r"[^\w\s]", "", question.lower()).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return False

    if cleaned in _NON_MEANINGFUL_MESSAGES:
        return False

    if len(cleaned) < MIN_MEANINGFUL_CHARS:
        return False

    if len(cleaned.split()) < MIN_MEANINGFUL_WORDS:
        return False

    return True


def extract_tutor_topic(question: str, subject: str = "") -> tuple[str, str, str]:
    """
    Extract (subject, normalized_topic, display_topic) from an AI Tutor question.
    Returns ("", "", "") if the message is not a meaningful learning query.
    """
    if not is_meaningful_tutor_query(question):
        return "", "", ""

    raw = re.sub(r"\s+", " ", question.strip()).rstrip("?.!,;:")
    lower = raw.lower()

    extracted = raw
    for prefix in _QUESTION_PREFIXES:
        if lower.startswith(prefix):
            extracted = raw[len(prefix):].strip()
            break

    # Trim overly long trailing clauses to keep topic concise
    words = extracted.split()
    if len(words) > 6:
        extracted = " ".join(words[:6])

    display_topic = extracted.strip("?.!,;: ")
    normalized_topic = normalize_topic_name(display_topic)

    if not normalized_topic:
        return "", "", ""

    return (subject or "").strip(), normalized_topic, display_topic


def record_tutor_learning_topic(
    username: str,
    question: str,
    session_id: str = "",
    subject: str = "",
) -> bool:
    """
    Record a meaningful AI Tutor learning topic for today's local calendar date.
    Safe no-op for greetings, short replies, or missing usernames.
    """
    if not username:
        return False

    subj, norm_topic, disp_topic = extract_tutor_topic(question, subject=subject)
    if not norm_topic:
        return False

    return upsert_daily_topic(
        username=username,
        source="ai_tutor",
        subject=subj,
        normalized_topic=norm_topic,
        display_topic=disp_topic,
        session_id=session_id,
    )


def record_mentor_learning_topic(
    username: str,
    question: str,
    session_id: str = "",
    subject: str = "",
) -> bool:
    """
    Record a meaningful AI Mentor learning topic for today's local calendar date.
    Reuses deterministic topic extraction and upsert_daily_topic (zero LLM calls).
    """
    if not username:
        return False

    subj, norm_topic, disp_topic = extract_tutor_topic(question, subject=subject)
    if not norm_topic:
        return False

    return upsert_daily_topic(
        username=username,
        source="ai_mentor",
        subject=subj,
        normalized_topic=norm_topic,
        display_topic=disp_topic,
        session_id=session_id,
    )


def compute_source_readiness(
    tutor_count: int,
    mentor_count: int,
    target_topics: int = DAILY_TARGET_TOPICS,
) -> dict:
    """
    Compute 50/50 split readiness:
    - AI Tutor: max 50% (target_topics unique topics = 50%)
    - AI Mentor: max 50% (target_topics unique topics = 50%)
    - Total readiness: min(100, round(tutor_raw + mentor_raw))
    """
    target = max(1, int(target_topics))
    t_count = max(0, int(tutor_count))
    m_count = max(0, int(mentor_count))

    tutor_raw = min(50.0, (t_count / target) * 50.0)
    mentor_raw = min(50.0, (m_count / target) * 50.0)

    tutor_pct = int(round(tutor_raw))
    mentor_pct = int(round(mentor_raw))
    total_pct = min(100, int(round(tutor_raw + mentor_raw)))

    return {
        "tutor_pct": tutor_pct,
        "mentor_pct": mentor_pct,
        "readiness_pct": total_pct,
        "is_unlocked": total_pct >= 100,
        "tutor_remaining": max(0, target - t_count),
        "mentor_remaining": max(0, target - m_count),
    }


def calculate_daily_readiness(
    username: str,
    learning_date: str | None = None,
    target_topics: int = DAILY_TARGET_TOPICS,
) -> dict:
    """
    Calculate today's Daily Quiz readiness percentage using a 50/50 split
    between AI Tutor (max 50%) and AI Mentor (max 50%).
    """
    data = get_today_learning_topics(username, learning_date=learning_date)
    unique_topics = data.get("unique_topics", [])
    tutor_topics = data.get("tutor_topics", [])
    mentor_topics = data.get("mentor_topics", [])

    target = max(1, int(target_topics))
    scores = compute_source_readiness(len(tutor_topics), len(mentor_topics), target_topics=target)

    return {
        "learning_date": data.get("learning_date", ""),
        "readiness_pct": scores["readiness_pct"],
        "is_unlocked": scores["is_unlocked"],
        "target_topics": target,
        "unique_topic_count": len(unique_topics),
        "remaining_topics": scores["tutor_remaining"] + scores["mentor_remaining"],
        "tutor_topic_count": len(tutor_topics),
        "mentor_topic_count": len(mentor_topics),
        "tutor_pct": scores["tutor_pct"],
        "mentor_pct": scores["mentor_pct"],
        "tutor_remaining": scores["tutor_remaining"],
        "mentor_remaining": scores["mentor_remaining"],
        "tutor_topics": tutor_topics,
        "mentor_topics": mentor_topics,
        "unique_topics": unique_topics,
    }
