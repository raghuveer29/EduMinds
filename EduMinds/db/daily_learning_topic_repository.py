"""
EduMinds AI – Daily Learning Topic Repository
=============================================
Stores and retrieves today's meaningful unique learning topics
from AI Tutor (`daily_learning_topics`) and AI Mentor (`learning_signals`).
"""

import logging
from datetime import datetime
from .core import get_connection
from ai.topic_normalizer import normalize_topic_name

logger = logging.getLogger(__name__)


def get_local_date_str(dt: datetime | None = None) -> str:
    """Return the local calendar date as YYYY-MM-DD."""
    target = dt or datetime.now()
    return target.strftime("%Y-%m-%d")


def upsert_daily_topic(
    username: str,
    source: str,
    subject: str,
    normalized_topic: str,
    display_topic: str,
    session_id: str = "",
    learning_date: str | None = None,
) -> bool:
    """
    Insert a daily learning topic or increment its interaction_count if
    already recorded for (username, learning_date, source, normalized_topic).
    """
    if not username or not normalized_topic:
        return False

    date_str = learning_date or get_local_date_str()
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO daily_learning_topics (
                username, learning_date, source, subject,
                normalized_topic, display_topic, session_id, interaction_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(username, learning_date, source, normalized_topic)
            DO UPDATE SET
                interaction_count = interaction_count + 1,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                username,
                date_str,
                source,
                subject or "",
                normalized_topic,
                display_topic or normalized_topic,
                session_id or "",
            ),
        )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logger.error("Failed to upsert daily learning topic for %s: %s", username, e)
        return False


def get_today_tutor_topics(username: str, learning_date: str | None = None) -> list[dict]:
    """Retrieve today's unique AI Tutor topics for a student."""
    if not username:
        return []

    date_str = learning_date or get_local_date_str()
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            """
            SELECT subject, normalized_topic, display_topic, session_id,
                   interaction_count, created_at, updated_at
            FROM daily_learning_topics
            WHERE username = ? AND learning_date = ? AND source = 'ai_tutor'
            ORDER BY created_at ASC
            """,
            (username, date_str),
        )
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        for r in rows:
            r["source"] = "ai_tutor"
        return rows
    except Exception as e:
        logger.error("Failed to fetch today's AI Tutor topics for %s: %s", username, e)
        return []


def get_today_mentor_topics(username: str, learning_date: str | None = None) -> list[dict]:
    """
    Retrieve today's unique meaningful AI Mentor topics from `daily_learning_topics`
    (`source='ai_mentor'`) merged and deduplicated with `learning_signals`
    for the student's local calendar date.
    """
    if not username:
        return []

    date_str = learning_date or get_local_date_str()
    try:
        conn = get_connection()
        c = conn.cursor()

        # 1. Primary: deterministic records in daily_learning_topics
        c.execute(
            """
            SELECT subject, normalized_topic, display_topic, session_id,
                   interaction_count, created_at, updated_at
            FROM daily_learning_topics
            WHERE username = ? AND learning_date = ? AND source = 'ai_mentor'
            ORDER BY created_at ASC
            """,
            (username, date_str),
        )
        direct_rows = c.fetchall()

        # 2. Compatibility: extracted rows in learning_signals
        c.execute(
            """
            SELECT topic, intent, requested_code, session_id, created_at
            FROM learning_signals
            WHERE student_username = ?
              AND DATE(created_at, 'localtime') = ?
              AND TRIM(COALESCE(topic, '')) != ''
            ORDER BY created_at ASC
            """,
            (username, date_str),
        )
        signal_rows = c.fetchall()
        conn.close()

        grouped: dict[str, dict] = {}

        for row in direct_rows:
            norm = normalize_topic_name(row["normalized_topic"] or row["display_topic"])
            if not norm:
                continue
            key = norm.lower()
            if key not in grouped:
                grouped[key] = {
                    "source": "ai_mentor",
                    "subject": row["subject"] or "",
                    "normalized_topic": norm,
                    "display_topic": row["display_topic"] or norm,
                    "session_id": row["session_id"] or "",
                    "interaction_count": int(row["interaction_count"] or 1),
                    "requested_code": 0,
                    "created_at": row["created_at"],
                }

        for row in signal_rows:
            raw_topic = (row["topic"] or "").strip()
            norm = normalize_topic_name(raw_topic)
            if not norm:
                continue
            key = norm.lower()
            if key not in grouped:
                grouped[key] = {
                    "source": "ai_mentor",
                    "subject": "",
                    "normalized_topic": norm,
                    "display_topic": raw_topic,
                    "session_id": row["session_id"] or "",
                    "interaction_count": 1,
                    "requested_code": int(bool(row["requested_code"])),
                    "created_at": row["created_at"],
                }
            else:
                grouped[key]["interaction_count"] += 1
                if row["requested_code"]:
                    grouped[key]["requested_code"] = 1

        return list(grouped.values())
    except Exception as e:
        logger.error("Failed to fetch today's AI Mentor topics for %s: %s", username, e)
        return []


def get_today_learning_topics(username: str, learning_date: str | None = None) -> dict:
    """
    Return today's unique topics from AI Tutor, AI Mentor, and a combined
    deduplicated list across both sources.
    """
    date_str = learning_date or get_local_date_str()
    tutor_topics = get_today_tutor_topics(username, date_str)
    mentor_topics = get_today_mentor_topics(username, date_str)

    combined: dict[str, dict] = {}
    for item in tutor_topics + mentor_topics:
        key = item["normalized_topic"].strip().lower()
        if not key:
            continue
        if key not in combined:
            combined[key] = {
                "normalized_topic": item["normalized_topic"],
                "display_topic": item["display_topic"],
                "sources": [item["source"]],
                "interaction_count": item.get("interaction_count", 1),
            }
        else:
            if item["source"] not in combined[key]["sources"]:
                combined[key]["sources"].append(item["source"])
            combined[key]["interaction_count"] += item.get("interaction_count", 1)

    return {
        "learning_date": date_str,
        "tutor_topics": tutor_topics,
        "mentor_topics": mentor_topics,
        "unique_topics": list(combined.values()),
    }


def get_recent_learning_topics(username: str, days: int = 7) -> dict:
    """
    Read-only helper returning deduplicated learned topics from the most recent
    `days` in Asia/Kolkata time, separated by `ai_tutor` and `ai_mentor`,
    preferring the most recently learned occurrence.
    """
    if not username:
        return {"tutor_topics": [], "mentor_topics": []}

    try:
        from datetime import timezone, timedelta
        try:
            from zoneinfo import ZoneInfo
            ist_tz = ZoneInfo("Asia/Kolkata")
        except Exception:
            ist_tz = timezone(timedelta(hours=5, minutes=30))

        cutoff_dt = datetime.now(ist_tz) - timedelta(days=max(0, int(days) - 1))
        cutoff_date = cutoff_dt.strftime("%Y-%m-%d")

        conn = get_connection()
        c = conn.cursor()

        c.execute(
            """
            SELECT source, subject, normalized_topic, display_topic, session_id,
                   interaction_count, learning_date, updated_at
            FROM daily_learning_topics
            WHERE username = ? AND learning_date >= ?
            ORDER BY learning_date DESC, updated_at DESC, id DESC
            """,
            (username, cutoff_date),
        )
        topic_rows = c.fetchall()

        c.execute(
            """
            SELECT topic, requested_code, session_id, created_at
            FROM learning_signals
            WHERE student_username = ?
              AND DATE(created_at, '+5 hours', '+30 minutes') >= ?
              AND TRIM(COALESCE(topic, '')) != ''
            ORDER BY created_at DESC, id DESC
            """,
            (username, cutoff_date),
        )
        signal_rows = c.fetchall()
        conn.close()

        tutor_map: dict[str, dict] = {}
        mentor_map: dict[str, dict] = {}

        for row in topic_rows:
            norm = normalize_topic_name(row["normalized_topic"] or row["display_topic"])
            if not norm:
                continue
            key = norm.lower()
            target_map = tutor_map if row["source"] == "ai_tutor" else mentor_map
            if key not in target_map:
                target_map[key] = {
                    "source": row["source"],
                    "subject": row["subject"] or "",
                    "normalized_topic": norm,
                    "display_topic": row["display_topic"] or norm,
                    "session_id": row["session_id"] or "",
                    "interaction_count": int(row["interaction_count"] or 1),
                    "learning_date": row["learning_date"],
                }

        for row in signal_rows:
            raw_topic = (row["topic"] or "").strip()
            norm = normalize_topic_name(raw_topic)
            if not norm:
                continue
            key = norm.lower()
            if key not in mentor_map:
                mentor_map[key] = {
                    "source": "ai_mentor",
                    "subject": "",
                    "normalized_topic": norm,
                    "display_topic": raw_topic,
                    "session_id": row["session_id"] or "",
                    "interaction_count": 1,
                    "learning_date": str(row["created_at"])[:10],
                }

        return {
            "tutor_topics": list(tutor_map.values()),
            "mentor_topics": list(mentor_map.values()),
        }
    except Exception as e:
        logger.error("Failed to fetch recent learning topics for %s: %s", username, e)
        return {"tutor_topics": [], "mentor_topics": []}
