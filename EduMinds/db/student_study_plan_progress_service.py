"""
Sprint 5.6.6 – Study Plan Progress Tracking Service
===================================================
Manages persistent completion records for personalized study plan tasks.
"""
import logging
from .core import get_connection

logger = logging.getLogger(__name__)


def get_completed_tasks(student_id: str) -> list:
    """
    Retrieves all completed study plan tasks for a given student.
    Returns list of dicts: [{"topic": ..., "activity": ..., "status": "Completed", "completed_at": ...}]
    """
    if not student_id:
        return []
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT topic, activity, status, completed_at
            FROM study_plan_progress
            WHERE student_id = ? AND status = 'Completed'
            ORDER BY id ASC
        """, (student_id,))
        rows = c.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        logger.error(f"Error fetching completed study plan tasks for {student_id}: {e}")
        return []


def mark_task_completed(student_id: str, topic: str, activity: str) -> bool:
    """
    Marks a specific study plan task (uniquely identified by student_id, topic, activity) as Completed.
    Prevents duplicate database records.
    """
    if not student_id or not topic or not activity:
        return False
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT OR IGNORE INTO study_plan_progress (student_id, topic, activity, status)
            VALUES (?, ?, ?, 'Completed')
        """, (student_id.strip(), topic.strip(), activity.strip()))
        conn.commit()
        conn.close()
        logger.info("Study Plan Task Marked Completed\n\nStudent:\n%s\n\nTopic:\n%s\n\nActivity:\n%s", student_id, topic, activity)
        return True
    except Exception as e:
        logger.error(f"Error marking task completed for {student_id} ({topic} - {activity}): {e}")
        return False


def clear_completed_tasks(student_id: str) -> bool:
    """
    Clears all completed tasks for a student.
    """
    if not student_id:
        return False
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("DELETE FROM study_plan_progress WHERE student_id = ?", (student_id.strip(),))
        conn.commit()
        conn.close()
        logger.info("Study Plan Completed Tasks Cleared for Student: %s", student_id)
        return True
    except Exception as e:
        logger.error(f"Error clearing completed tasks for {student_id}: {e}")
        return False
