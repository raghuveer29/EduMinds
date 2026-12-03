"""
EduMinds AI – Daily Quiz Repository (Phase 2, Stage 1)
======================================================
Manages persistence for `daily_quizzes` with one-quiz-per-student-per-local-date
enforcement via UNIQUE(username, quiz_date).
"""

import json
import logging
from datetime import datetime, timezone, timedelta

from .core import get_connection

logger = logging.getLogger(__name__)


def get_ist_date_str(dt: datetime | None = None) -> str:
    """Return the current date in Asia/Kolkata as YYYY-MM-DD."""
    try:
        from zoneinfo import ZoneInfo
        ist_tz = ZoneInfo("Asia/Kolkata")
    except Exception:
        ist_tz = timezone(timedelta(hours=5, minutes=30))
    now_ist = dt.astimezone(ist_tz) if dt else datetime.now(ist_tz)
    return now_ist.strftime("%Y-%m-%d")


def _deserialize_quiz_row(row) -> dict | None:
    if not row:
        return None
    data = dict(row)
    for key, fallback in (
        ("topics_json", []),
        ("questions_json", []),
        ("draft_answers_json", {}),
        ("submitted_answers_json", {}),
        ("evaluation_json", {}),
    ):
        raw = data.get(key)
        try:
            data[key] = json.loads(raw) if raw else fallback
        except Exception:
            data[key] = fallback
    return data


def get_daily_quiz(username: str, quiz_date: str | None = None) -> dict | None:
    """Retrieve today's Daily Quiz record for a student, or None if not created."""
    if not username:
        return None
    target_date = quiz_date or get_ist_date_str()
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT * FROM daily_quizzes WHERE username = ? AND quiz_date = ?",
            (username, target_date),
        )
        row = c.fetchone()
        conn.close()
        return _deserialize_quiz_row(row)
    except Exception as e:
        logger.error("Failed to fetch daily quiz for %s (%s): %s", username, target_date, e)
        return None


def create_daily_quiz(
    username: str,
    topics: list | dict,
    questions: list,
    quiz_date: str | None = None,
    total: int = 16,
) -> dict | None:
    """
    Create today's Daily Quiz record. Enforces UNIQUE(username, quiz_date);
    if one already exists for today, returns the existing record without overwriting.
    """
    if not username:
        return None
    target_date = quiz_date or get_ist_date_str()
    existing = get_daily_quiz(username, target_date)
    if existing:
        return existing

    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO daily_quizzes (
                username, quiz_date, topics_json, questions_json,
                draft_answers_json, submitted_answers_json, evaluation_json,
                score, total, status
            ) VALUES (?, ?, ?, ?, '{}', '{}', '{}', 0.0, ?, 'in_progress')
            """,
            (
                username,
                target_date,
                json.dumps(topics),
                json.dumps(questions),
                int(total),
            ),
        )
        conn.commit()
        conn.close()
        return get_daily_quiz(username, target_date)
    except Exception as e:
        logger.error("Failed to create daily quiz for %s (%s): %s", username, target_date, e)
        return get_daily_quiz(username, target_date)


def save_daily_quiz_draft(
    username: str,
    draft_answers: dict,
    quiz_date: str | None = None,
) -> bool:
    """Save in-progress draft answers for today's Daily Quiz (only if not completed)."""
    if not username:
        return False
    target_date = quiz_date or get_ist_date_str()
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            """
            UPDATE daily_quizzes
            SET draft_answers_json = ?
            WHERE username = ? AND quiz_date = ? AND status = 'in_progress'
            """,
            (json.dumps(draft_answers or {}), username, target_date),
        )
        updated = c.rowcount > 0
        conn.commit()
        conn.close()
        return updated
    except Exception as e:
        logger.error("Failed to save daily quiz draft for %s (%s): %s", username, target_date, e)
        return False


def complete_daily_quiz(
    username: str,
    submitted_answers: dict,
    evaluation: dict,
    score: float,
    total: int = 16,
    quiz_date: str | None = None,
) -> bool:
    """Finalize today's Daily Quiz, preventing duplicate completion."""
    if not username:
        return False
    target_date = quiz_date or get_ist_date_str()
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            """
            UPDATE daily_quizzes
            SET submitted_answers_json = ?,
                evaluation_json = ?,
                score = ?,
                total = ?,
                status = 'completed',
                completed_at = CURRENT_TIMESTAMP
            WHERE username = ? AND quiz_date = ? AND status = 'in_progress'
            """,
            (
                json.dumps(submitted_answers or {}),
                json.dumps(evaluation or {}),
                float(score),
                int(total),
                username,
                target_date,
            ),
        )
        updated = c.rowcount > 0
        conn.commit()
        conn.close()
        return updated
    except Exception as e:
        logger.error("Failed to complete daily quiz for %s (%s): %s", username, target_date, e)
        return False


def get_completed_daily_quizzes(username: str, days: int | None = None) -> list[dict]:
    """
    Retrieve completed Daily Quiz records for a student.
    When `days` is supplied, filters by `quiz_date` using Asia/Kolkata calendar dates.
    """
    if not username:
        return []

    try:
        conn = get_connection()
        c = conn.cursor()

        if days is not None:
            try:
                from zoneinfo import ZoneInfo
                ist_tz = ZoneInfo("Asia/Kolkata")
            except Exception:
                ist_tz = timezone(timedelta(hours=5, minutes=30))
            cutoff_dt = datetime.now(ist_tz) - timedelta(days=max(0, int(days) - 1))
            cutoff_date = cutoff_dt.strftime("%Y-%m-%d")
            c.execute(
                """
                SELECT id, username, quiz_date, score, total, evaluation_json, completed_at
                FROM daily_quizzes
                WHERE username = ? AND status = 'completed' AND quiz_date >= ?
                ORDER BY quiz_date ASC, id ASC
                """,
                (username, cutoff_date),
            )
        else:
            c.execute(
                """
                SELECT id, username, quiz_date, score, total, evaluation_json, completed_at
                FROM daily_quizzes
                WHERE username = ? AND status = 'completed'
                ORDER BY quiz_date ASC, id ASC
                """,
                (username,),
            )

        rows = c.fetchall()
        conn.close()

        results = []
        for row in rows:
            item = dict(row)
            raw_eval = item.get("evaluation_json")
            try:
                item["evaluation_json"] = json.loads(raw_eval) if raw_eval else {}
            except Exception:
                item["evaluation_json"] = {}
            results.append(item)
        return results
    except Exception as e:
        logger.error("Failed to fetch completed daily quizzes for %s: %s", username, e)
        return []
