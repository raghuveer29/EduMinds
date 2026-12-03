"""
Sprint 5.6.4 / 5.6.6 – Personalized Study Plan Generator & Progress Tracking
==========================================================================
Transforms prioritized study recommendations into a structured, deterministic
learning task plan with task ordering, duration estimates, and persistent progress tracking.
"""
import logging
from datetime import datetime
from .student_recommendation_service import get_student_recommendations
from .student_study_plan_progress_service import get_completed_tasks

logger = logging.getLogger(__name__)


def get_student_study_plan(student_id: str) -> dict:
    """
    Generates a personalized study plan for a student based on current study recommendations.
    Merges completed task statuses from study_plan_progress without modifying recommendation order.
    Returns a structured dictionary with tasks, completion stats, duration estimates, and metadata.
    """
    try:
        recommendations = get_student_recommendations(student_id) or []

        # 1. Check for Empty State / Excellent Progress
        if not recommendations or (len(recommendations) == 1 and recommendations[0].get("title") == "Excellent Progress"):
            plan_payload = {
                "generated_at": datetime.now().isoformat(),
                "total_tasks": 0,
                "completed_tasks": 0,
                "completion_percentage": 0,
                "all_completed": False,
                "estimated_duration_minutes": 0,
                "tasks": [],
                "message": "No study plan is needed right now. Keep practicing to maintain your progress."
            }
            logger.info(
                "Study Plan Generated\n\nStudent:\n%s\n\nTasks:\n0\n\nEstimated Duration:\n0 minutes",
                student_id
            )
            return plan_payload

        # 2. Fetch Persistent Task Completions
        completed_records = get_completed_tasks(student_id) or []
        completed_set = {
            (r.get("topic", "").strip().lower(), r.get("activity", "").strip().lower())
            for r in completed_records
        }

        # 3. Map Recommendations to Tasks with Duration Rules
        duration_map = {
            "High": 45,
            "Medium": 30,
            "Low": 15
        }

        # 4. Priority Ordering (High -> Medium -> Low), preserving original order within priority
        priority_weights = {"High": 1, "Medium": 2, "Low": 3}
        sorted_recs = sorted(
            recommendations,
            key=lambda x: priority_weights.get(x.get("priority"), 99)
        )

        tasks = []
        total_duration = 0

        for idx, rec in enumerate(sorted_recs, start=1):
            priority = rec.get("priority", "Low")
            est_minutes = duration_map.get(priority, 15)
            total_duration += est_minutes
            topic = rec.get("topic", "General")
            activity = rec.get("recommended_action", "Revise Topic")

            is_completed = (topic.strip().lower(), activity.strip().lower()) in completed_set
            status = "Completed" if is_completed else "Pending"

            task = {
                "order": idx,
                "topic": topic,
                "priority": priority,
                "activity": activity,
                "estimated_minutes": est_minutes,
                "status": status
            }
            tasks.append(task)

        completed_count = sum(1 for t in tasks if t["status"] == "Completed")
        total_count = len(tasks)
        pct = int(round((completed_count / total_count) * 100)) if total_count > 0 else 0
        all_completed = (total_count > 0 and completed_count == total_count)

        # 5. Construct Final Study Plan Payload
        plan_payload = {
            "generated_at": datetime.now().isoformat(),
            "total_tasks": total_count,
            "completed_tasks": completed_count,
            "completion_percentage": pct,
            "all_completed": all_completed,
            "estimated_duration_minutes": total_duration,
            "tasks": tasks
        }

        if all_completed:
            plan_payload["message"] = "Excellent work! You have completed your current personalized study plan."

        logger.info(
            "Study Plan Generated\n\nStudent:\n%s\n\nTasks:\n%d\n\nCompleted:\n%d\n\nEstimated Duration:\n%d minutes",
            student_id, total_count, completed_count, total_duration
        )

        return plan_payload

    except Exception as e:
        logger.error(f"Error generating study plan for {student_id}: {e}")
        return {
            "generated_at": datetime.now().isoformat(),
            "total_tasks": 0,
            "completed_tasks": 0,
            "completion_percentage": 0,
            "all_completed": False,
            "estimated_duration_minutes": 0,
            "tasks": [],
            "message": "No study plan is needed right now. Keep practicing to maintain your progress."
        }
