"""
Sprint 5.6.3 – Recommendation Explanation Engine
================================================
Attaches deterministic human-readable explanation bullet points and prioritized
mentor tips to each study recommendation without calling external LLMs.
"""
import logging
from .topic_mastery_repository import get_all_mastery
from .practice_attempt_repository import get_recent_attempts

logger = logging.getLogger(__name__)


def get_student_recommendations(student_id: str) -> list:
    """
    Evaluates topic mastery, revision signals, and practice history to produce
    prioritized study recommendations with intelligent weighted recommendation scores,
    deterministic explanation bullets, and mentor tips. Single public entry point.
    """
    try:
        topic_records = get_all_mastery(student_id) or []
        recent_attempts = get_recent_attempts(student_id, limit=20) or []

        evaluated_scores = []
        raw_recommendations = []

        for item in topic_records:
            topic_name = item.get("topic", "General")
            mastery_score = float(item.get("mastery_score", 0.0))

            # 1. Component Weights
            w_mastery = _calculate_mastery_weight(mastery_score)
            w_revision = _calculate_revision_weight(item)
            w_practice = _calculate_practice_weight(topic_name, recent_attempts)

            # 2. Weighted Recommendation Score (0–100)
            rec_score = _calculate_recommendation_score(w_mastery, w_revision, w_practice)
            evaluated_scores.append(rec_score)

            # 3. Priority Threshold Rules
            if rec_score >= 80:
                priority = "High"
                reason = "Low mastery score" if mastery_score < 50 else "High revision priority"
                action = "Revise Topic"
            elif rec_score >= 60:
                priority = "Medium"
                reason = "Needs additional practice"
                action = "Practice Questions"
            elif rec_score >= 40:
                priority = "Low"
                reason = "Good progress, practice for mastery"
                action = "Quick Revision"
            else:
                # Below 40 -> Do not recommend
                continue

            # 4. Deterministic Explanation & Mentor Tip Generation
            explanation = _build_explanation(item, w_revision, w_practice)
            mentor_tip = _build_mentor_tip(priority)

            raw_recommendations.append({
                "topic": topic_name,
                "priority": priority,
                "reason": reason,
                "recommended_action": action,
                "recommendation_score": rec_score,
                "explanation": explanation,
                "mentor_tip": mentor_tip
            })

        # 5. Sort by recommendation_score descending and Limit to top 5
        recommendations = _sort_recommendations(raw_recommendations)[:5]

        # 6. Empty State / All Mastered
        if not recommendations:
            recommendations = [
                {
                    "title": "Excellent Progress",
                    "message": "You have mastered all tracked topics.",
                    "mentor_tip": "Continue practicing occasionally to maintain your mastery."
                }
            ]
            total_explanations = 0
        else:
            total_explanations = sum(len(r.get("explanation", [])) for r in recommendations)

        logger.info(
            "Student Study Recommendations & Explanations Generated\n\nStudent:\n%s\n\nRecommendations:\n%d\n\nExplanations Generated:\n%d",
            student_id, len(recommendations), total_explanations
        )

        return recommendations

    except Exception as e:
        logger.error(f"Error generating recommendations & explanations for {student_id}: {e}")
        return [
            {
                "title": "Excellent Progress",
                "message": "You have mastered all tracked topics.",
                "mentor_tip": "Continue practicing occasionally to maintain your mastery."
            }
        ]


def _calculate_mastery_weight(mastery_score: float) -> float:
    """
    Private helper: 50% component weight based on topic mastery score.
    Lower mastery = higher weight (0 to 100).
    """
    return max(0.0, min(100.0, 100.0 - float(mastery_score)))


def _calculate_revision_weight(item: dict) -> float:
    """
    Private helper: 30% component weight based on revision need.
    Uses mastery_level and mastery_score to assign urgency (0 to 100).
    """
    level = str(item.get("mastery_level", "")).strip()
    score = float(item.get("mastery_score", 0.0))

    if level == "Needs Revision" or score < 40.0:
        return 100.0
    elif level == "Learning" or score < 70.0:
        return 70.0
    elif level == "Good" or score < 90.0:
        return 30.0
    else:
        return 0.0


def _calculate_practice_weight(topic: str, recent_attempts: list) -> float:
    """
    Private helper: 20% component weight based on recent practice activity.
    Unpracticed topics = 100.0 (high priority).
    Recently practiced topics = lower weight based on position in recent attempt history.
    """
    topic_lower = topic.lower()
    for idx, attempt in enumerate(recent_attempts):
        attempt_topic = str(attempt.get("topic", "")).lower()
        if attempt_topic == topic_lower:
            if idx == 0:
                return 10.0  # Attempted most recently (just practiced)
            elif idx <= 2:
                return 30.0
            elif idx <= 5:
                return 50.0
            else:
                return 75.0
    return 100.0  # Unpracticed in recent history


def _calculate_recommendation_score(mastery_weight: float, revision_weight: float, practice_weight: float) -> int:
    """
    Private helper: Weighted Formula:
    50% Mastery Weight + 30% Revision Weight + 20% Practice Weight.
    Returns integer score bounded between 0 and 100.
    """
    score = (0.50 * mastery_weight) + (0.30 * revision_weight) + (0.20 * practice_weight)
    return int(round(max(0.0, min(100.0, score))))


def _sort_recommendations(recommendations: list) -> list:
    """
    Private helper: Sorts recommendations by recommendation_score descending (highest first).
    """
    return sorted(recommendations, key=lambda x: x.get("recommendation_score", 0), reverse=True)


def _build_explanation(item: dict, w_revision: float, w_practice: float) -> list:
    """
    Private helper: Smart explanation builder. Generates explanation bullet points
    based on mastery score, revision status, and practice recency.
    """
    bullets = []
    score = float(item.get("mastery_score", 0.0))

    # Rule 1: Poor Mastery (< 40%)
    if score < 40.0:
        bullets.append(f"Your mastery score is only {int(round(score))}%.")

    # Rule 2: High Revision Priority
    if w_revision >= 70.0 or item.get("mastery_level") == "Needs Revision":
        bullets.append("This topic has been marked for revision.")

    # Rule 3 & 4: Practice Recency Explanation (Sprint 5.6.3B threshold check)
    if w_practice >= 75.0:
        bullets.append("You have not practiced this topic recently.")
    else:
        bullets.append("You recently practiced this topic.")

    return bullets


def _build_mentor_tip(priority: str) -> str:
    """
    Private helper: Assigns action-oriented mentor tips based on priority level.
    """
    if priority == "High":
        return "Review this topic before attempting new practice questions."
    elif priority == "Medium":
        return "Practice a few questions to strengthen your understanding."
    elif priority == "Low":
        return "Do a quick revision to maintain your knowledge."
    return "Do a quick revision to maintain your knowledge."
