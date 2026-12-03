"""
Sprint 5.4.4.2.2B – Student Progress Analytics Engine (Versioned with Timestamp)
===================================================================================
Versioned data aggregation service for student progress analytics.
Includes ANALYTICS_VERSION metadata and analytics_generated_at timestamp header
to support cache validation, debugging, and scheduled analytics refreshes.
"""
import logging
from datetime import datetime
from .topic_mastery_repository import get_all_mastery
from .practice_attempt_repository import get_daily_practice_activity
from ai.mentor_module.analytics_constants import ANALYTICS_VERSION, ANALYTICS_TIMESTAMP_FORMAT

logger = logging.getLogger(__name__)


def build_learning_summary(analytics: dict) -> str:
    """
    Sprint 5.4.4.2.2A – Deterministically generates an AI-style plain-text learning summary
    from existing analytics data without calling external LLMs.
    """
    try:
        if not analytics or not isinstance(analytics, dict):
            return "No learning summary is available yet. Complete study sessions and practice activities to begin building your learning profile."

        summary = analytics.get("overall_summary", {})
        total_topics = summary.get("total_topics", 0)

        if total_topics == 0:
            return "No learning summary is available yet. Complete study sessions and practice activities to begin building your learning profile."

        overall_mastery = int(round(summary.get("overall_mastery_percentage", 0.0)))
        strongest = summary.get("strongest_topic")
        weakest = summary.get("weakest_topic")

        parts = [f"Your overall mastery is {overall_mastery}%."]
        if strongest:
            parts.append(f"You are strongest in {strongest}.")
        if weakest:
            parts.append(f"{weakest} currently needs the most attention.")
        parts.append("Keep practicing consistently to improve your overall mastery.")

        return " ".join(parts)
    except Exception:
        return "No learning summary is available yet. Complete study sessions and practice activities to begin building your learning profile."


def get_progress_analytics(student_id: str) -> dict:
    """
    Public entry point for student progress analytics.
    Returns structured analytics payload including ANALYTICS_VERSION and analytics_generated_at metadata
    headers to support debugging, cache validation, and future scheduled analytics refreshes.
    """
    try:
        all_mastery = get_all_mastery(student_id) or []

        if not all_mastery:
            from .daily_quiz_repository import get_completed_daily_quizzes
            completed_quizzes = get_completed_daily_quizzes(student_id)
            topic_agg: dict[str, dict] = {}
            for q in completed_quizzes:
                ev = q.get("evaluation_json") or {}
                if not isinstance(ev, dict):
                    continue
                for tp in ev.get("topic_performance", []) or []:
                    t_name = str(tp.get("topic", "")).strip()
                    t_tot = int(tp.get("total") or 0)
                    t_cor = int(tp.get("correct") or 0)
                    if not t_name or t_tot <= 0:
                        continue
                    if t_name not in topic_agg:
                        topic_agg[t_name] = {"correct": 0, "total": 0}
                    topic_agg[t_name]["correct"] += t_cor
                    topic_agg[t_name]["total"] += t_tot

            for t_name, counts in topic_agg.items():
                score = round((counts["correct"] / counts["total"]) * 100.0, 1)
                if score >= 90.0:
                    level = "Mastered"
                elif score >= 75.0:
                    level = "Good"
                elif score >= 50.0:
                    level = "Learning"
                else:
                    level = "Needs Revision"
                all_mastery.append({
                    "topic": t_name,
                    "mastery_score": score,
                    "mastery_level": level,
                })

        topic_mastery = _build_topic_mastery(all_mastery)
        overall_summary = _build_overall_summary(topic_mastery)
        mastery_distribution = _build_mastery_distribution(overall_summary)
        practice_activity = _build_practice_activity(student_id)
        recent_growth = _build_recent_growth(student_id)

        # Generate timestamp (Sprint 5.4.4.2.2B) for debugging, cache validation, and scheduled refreshes
        generated_at = datetime.now().strftime(ANALYTICS_TIMESTAMP_FORMAT)

        raw_analytics = {
            "analytics_version": ANALYTICS_VERSION,
            "analytics_generated_at": generated_at,
            "overall_summary": overall_summary,
            "mastery_distribution": mastery_distribution,
            "topic_mastery": topic_mastery,
            "practice_activity": practice_activity,
            "recent_growth": recent_growth
        }

        learning_summary = build_learning_summary(raw_analytics)
        raw_analytics["learning_summary"] = learning_summary

        # Developer logging requirement (Sprint 5.4.4.2.2B)
        logger.info(
            "Progress Analytics Generated\n\nAnalytics Version:\n%d\n\nGenerated At:\n%s\n\nStudent:\n%s\n\nTopics:\n%d\n\nOverall Mastery:\n%d%%",
            ANALYTICS_VERSION, generated_at, student_id, overall_summary["total_topics"], int(round(overall_summary["overall_mastery_percentage"]))
        )

        return raw_analytics

    except Exception as e:
        logger.error(f"Error generating progress analytics for {student_id}: {e}")
        return _empty_analytics()


def _build_topic_mastery(all_mastery: list[dict]) -> list[dict]:
    """
    Sorts topic mastery records descending by mastery_score and builds formatted topic list.
    """
    sorted_mastery = sorted(
        all_mastery,
        key=lambda x: (x.get("mastery_score", 0.0), x.get("topic", "")),
        reverse=True
    )
    return [
        {
            "topic": item.get("topic", ""),
            "mastery_score": float(item.get("mastery_score", 0.0)),
            "mastery_level": item.get("mastery_level", "Needs Revision")
        }
        for item in sorted_mastery
    ]


def _build_overall_summary(topic_mastery_list: list[dict]) -> dict:
    """
    Computes overall summary metrics including overall mastery percentage, strongest/weakest topics, and level counts.
    """
    total_topics = len(topic_mastery_list)
    if total_topics > 0:
        scores = [item["mastery_score"] for item in topic_mastery_list]
        overall_mastery_percentage = round(sum(scores) / total_topics, 1)
        strongest_topic = topic_mastery_list[0]["topic"]
        weakest_topic = topic_mastery_list[-1]["topic"]
    else:
        overall_mastery_percentage = 0.0
        strongest_topic = None
        weakest_topic = None

    mastered_topics = sum(1 for item in topic_mastery_list if item["mastery_level"] == "Mastered")
    learning_topics = sum(1 for item in topic_mastery_list if item["mastery_level"] == "Learning")
    revision_topics = sum(1 for item in topic_mastery_list if item["mastery_level"] == "Needs Revision")

    return {
        "overall_mastery_percentage": overall_mastery_percentage,
        "strongest_topic": strongest_topic,
        "weakest_topic": weakest_topic,
        "total_topics": total_topics,
        "mastered_topics": mastered_topics,
        "learning_topics": learning_topics,
        "revision_topics": revision_topics
    }


def _build_mastery_distribution(overall_summary: dict) -> dict:
    """
    Extracts counts for each mastery category from overall summary.
    """
    return {
        "Mastered": overall_summary["mastered_topics"],
        "Learning": overall_summary["learning_topics"],
        "Needs Revision": overall_summary["revision_topics"]
    }


def _build_practice_activity(student_id: str) -> list[dict]:
    """
    Fetches daily practice activity for the last 30 days from the repository.
    """
    return get_daily_practice_activity(student_id, days=30) or []


def _build_recent_growth(student_id: str) -> list[dict]:
    """
    Returns historical mastery score improvements. Returns empty list if snapshots unavailable.
    """
    return []


def _empty_analytics() -> dict:
    """
    Returns default empty analytics structure with ANALYTICS_VERSION and analytics_generated_at timestamp
    for new students or failure fallbacks.
    analytics_generated_at exists for debugging, cache validation, and future scheduled analytics refreshes.
    """
    empty_payload = {
        "analytics_version": ANALYTICS_VERSION,
        "analytics_generated_at": datetime.now().strftime(ANALYTICS_TIMESTAMP_FORMAT),
        "overall_summary": {
            "overall_mastery_percentage": 0.0,
            "strongest_topic": None,
            "weakest_topic": None,
            "total_topics": 0,
            "mastered_topics": 0,
            "learning_topics": 0,
            "revision_topics": 0
        },
        "mastery_distribution": {
            "Mastered": 0,
            "Learning": 0,
            "Needs Revision": 0
        },
        "topic_mastery": [],
        "practice_activity": [],
        "recent_growth": []
    }
    empty_payload["learning_summary"] = build_learning_summary(empty_payload)
    return empty_payload
