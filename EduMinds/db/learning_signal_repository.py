"""
EduMinds AI – Learning Signal Repository  (Sprint 5.2.1 / 5.2.1.1)
====================================================================
Handles raw SQLite operations for the `learning_signals` table.

Learning Signals are temporary, per-turn observations extracted after
every AI Mentor response.  They are NOT the Learning Profile; they are
raw signals that will later be used to build and refine the profile.

API
---
  save_learning_signal(student_username, session_id, signal_data) -> bool
  get_recent_learning_signals(student_username, limit=20)          -> list[dict]
  delete_old_learning_signals(student_username, keep_latest=100)   -> None
"""

import json
import logging
from .core import get_connection
from ai.mentor_module.learning_signal_constants import (
    SIGNAL_VERSION,
    DEFAULT_SOURCE,
    FIRST_CLASS_FIELDS,
)

logger = logging.getLogger(__name__)


def save_learning_signal(
    student_username: str,
    session_id: str,
    signal_data: dict,
) -> bool:
    """
    Insert one Learning Signal row for the given student and session.

    Parameters
    ----------
    student_username : str
        The username of the student whose signal is being saved.
    session_id : str
        The active mentor session UUID.
    signal_data : dict
        Extracted signal fields.  Recognised first-class keys:
            topic, intent, difficulty, response_preference,
            requested_example, requested_code, requested_quiz,
            requested_exam_mode, follow_up, confidence,
            signal_version, extractor_model, source

    Returns
    -------
    bool  – True on success, False if an error occurred.
    """
    try:
        conn = get_connection()
        c = conn.cursor()

        # ── Core observation fields ──────────────────────────────────────
        topic               = signal_data.get("topic", "")
        intent              = signal_data.get("intent", "")
        difficulty          = signal_data.get("difficulty", "")
        response_preference = signal_data.get("response_preference", "")
        requested_example   = int(bool(signal_data.get("requested_example", 0)))
        requested_code      = int(bool(signal_data.get("requested_code", 0)))
        requested_quiz      = int(bool(signal_data.get("requested_quiz", 0)))
        requested_exam_mode = int(bool(signal_data.get("requested_exam_mode", 0)))
        follow_up           = int(bool(signal_data.get("follow_up", 0)))
        confidence          = signal_data.get("confidence", "")

        # ── Sprint 5.2.1.1 – Metadata fields ────────────────────────────
        # Use value from signal_data if present; fall back to constants.
        signal_version  = int(signal_data.get("signal_version", SIGNAL_VERSION))
        extractor_model = signal_data.get("extractor_model", "")
        source          = signal_data.get("source", DEFAULT_SOURCE)

        # Any extra / future fields go into metadata_json
        extra = {
            k: v for k, v in signal_data.items()
            if k not in FIRST_CLASS_FIELDS
        }
        metadata_json = json.dumps(extra) if extra else "{}"

        c.execute("""
            INSERT INTO learning_signals (
                student_username, session_id,
                topic, intent, difficulty, response_preference,
                requested_example, requested_code, requested_quiz,
                requested_exam_mode, follow_up, confidence,
                metadata_json,
                signal_version, extractor_model, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            student_username, session_id,
            topic, intent, difficulty, response_preference,
            requested_example, requested_code, requested_quiz,
            requested_exam_mode, follow_up, confidence,
            metadata_json,
            signal_version, extractor_model, source,
        ))

        conn.commit()
        conn.close()
        logger.debug(
            "Learning signal saved — student=%s session=%s topic=%r intent=%r "
            "v=%s model=%r source=%r",
            student_username, session_id, topic, intent,
            signal_version, extractor_model, source,
        )
        return True

    except Exception as e:
        logger.error("Error saving learning signal for %s: %s", student_username, e)
        return False


def get_recent_learning_signals(
    student_username: str,
    limit: int = 20,
) -> list:
    """
    Retrieve the most recent Learning Signals for a student.

    Parameters
    ----------
    student_username : str
    limit : int  – Maximum number of rows to return (default 20).

    Returns
    -------
    list[dict]  – Most-recent first.  Empty list on error.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT * FROM learning_signals
            WHERE student_username = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (student_username, limit))
        rows = c.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        logger.error(
            "Error fetching learning signals for %s: %s", student_username, e
        )
        return []


def delete_old_learning_signals(
    student_username: str,
    keep_latest: int = 100,
) -> None:
    """
    Prune old Learning Signals to prevent unbounded DB growth.

    Keeps the `keep_latest` most recent rows and deletes the rest.

    Parameters
    ----------
    student_username : str
    keep_latest : int  – Number of recent rows to retain (default 100).
    """
    try:
        conn = get_connection()
        c = conn.cursor()

        # Identify rows outside the keep window
        c.execute("""
            SELECT id FROM learning_signals
            WHERE student_username = ?
            ORDER BY created_at DESC
            LIMIT -1 OFFSET ?
        """, (student_username, keep_latest))
        rows_to_delete = c.fetchall()

        for row in rows_to_delete:
            c.execute(
                "DELETE FROM learning_signals WHERE id = ?", (row["id"],)
            )

        conn.commit()
        conn.close()
        if rows_to_delete:
            logger.debug(
                "Pruned %d old learning signals for %s",
                len(rows_to_delete), student_username,
            )
    except Exception as e:
        logger.error(
            "Error pruning learning signals for %s: %s", student_username, e
        )
