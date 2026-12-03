"""Student Practice Persistence Service

Provides a reusable function to record a practice attempt and update topic mastery.
The implementation mirrors the exact behaviour of the original Mentor engine block.
"""

from db.practice_attempt_repository import save_practice_attempt, get_topic_attempts
from db.topic_mastery_repository import save_topic_mastery
from ai.mentor_module.mastery_score_engine import calculate_mastery
from ai.mentor_module.mastery_constants import MASTERY_ENGINE_VERSION


def record_practice_attempt(
    student_id,
    session_id,
    topic,
    flow_type,
    practice_type,
    difficulty,
    result,
    evaluation_confidence,
    feedback_summary="",
    classifier_version=1,
):
    """Record a practice attempt and update mastery.

    Parameters
    ----------
    student_id: str
    session_id: str
    topic: str
    flow_type: str
    practice_type: str
    difficulty: str
    result: any
    evaluation_confidence: float
    feedback_summary: str, optional
    classifier_version: int, optional
    """
    # ── DEBUG: Sprint 6.0.1 pipeline trace ──────────────────────────
    print("========== RECORD PRACTICE ATTEMPT ==========")
    print("student_id          :", student_id)
    print("session_id          :", session_id)
    print("topic               :", topic)
    print("flow_type           :", flow_type)
    print("practice_type       :", practice_type)
    print("difficulty          :", difficulty)
    print("result              :", result)
    print("evaluation_confidence:", evaluation_confidence)
    print("============================================")
    # ─────────────────────────────────────────────────────────────────

    # 1. Persist the practice attempt
    saved_ok = save_practice_attempt(
        student_id=student_id,
        session_id=session_id,
        topic=topic,
        flow_type=flow_type,
        practice_type=practice_type,
        difficulty=difficulty,
        result=result,
        evaluation_confidence=evaluation_confidence,
        feedback_summary=feedback_summary,
        classifier_version=classifier_version,
    )
    print("save_practice_attempt returned:", saved_ok)

    # 2. If saved successfully, update mastery
    if saved_ok:
        attempts = get_topic_attempts(student_id, topic)
        if attempts:
            score, level = calculate_mastery(attempts)
            save_topic_mastery(
                student_id=student_id,
                topic=topic,
                mastery_score=score,
                mastery_level=level,
                attempt_count=len(attempts),
                score_version=MASTERY_ENGINE_VERSION,
            )
