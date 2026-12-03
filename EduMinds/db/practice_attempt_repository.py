import logging
from .core import get_connection

logger = logging.getLogger(__name__)

def save_practice_attempt(student_id, session_id, topic, flow_type, practice_type, difficulty, result, evaluation_confidence, feedback_summary="", classifier_version=1):
    """
    Save a completed practice activity attempt to the database with feedback summary and classifier version.
    """
    print(">>> save_practice_attempt CALLED <<<")
    try:
        conn = get_connection()
        c = conn.cursor()
        print("Executing INSERT into practice_attempts...")
        c.execute("""
            INSERT INTO practice_attempts (
                student_id, session_id, topic, flow_type, practice_type, difficulty, result, evaluation_confidence, feedback_summary, classifier_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (student_id, session_id, topic, flow_type, practice_type, difficulty, result, evaluation_confidence, feedback_summary, classifier_version))
        conn.commit()
        print("INSERT SUCCESSFUL")
        conn.close()
        
        # Sprint 5.4.1/5.4.1.1/5.4.1.2 developer logging requirement
        logger.info(
            "Practice Attempt Saved\n\nStudent:\n%s\n\nTopic:\n%s\n\nPractice:\n%s\n\nResult:\n%s\n\nConfidence:\n%.2f\n\nClassifier Version:\n%d\n\nSummary:\n%s",
            student_id, topic, practice_type, result, evaluation_confidence, classifier_version, feedback_summary
        )
        return True
    except Exception as e:
        print("INSERT FAILED:", e)
        logger.error(f"Error saving practice attempt for {student_id}: {e}")
        return False



def get_recent_attempts(student_id, limit=10):
    """
    Retrieve recent practice attempts for a student.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT * FROM practice_attempts
            WHERE student_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """, (student_id, limit))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Error getting recent practice attempts for {student_id}: {e}")
        return []

def get_topic_attempts(student_id, topic):
    """
    Retrieve practice attempts for a specific student and topic.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT * FROM practice_attempts
            WHERE student_id = ? AND topic = ?
            ORDER BY created_at DESC, id DESC
        """, (student_id, topic))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Error getting topic practice attempts for {student_id} on {topic}: {e}")
        return []

def get_daily_practice_activity(student_id, days=30):
    """
    Retrieve daily practice attempt counts for a student over the last `days` days.
    Returns a list of dicts: [{"date": "YYYY-MM-DD", "attempt_count": N}, ...]
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT strftime('%Y-%m-%d', created_at) AS attempt_date, COUNT(*) AS attempt_count
            FROM practice_attempts
            WHERE student_id = ? AND created_at >= date('now', '-' || ? || ' days')
            GROUP BY attempt_date
            ORDER BY attempt_date ASC
        """, (student_id, days))
        rows = c.fetchall()
        conn.close()
        return [{"date": row["attempt_date"], "attempt_count": row["attempt_count"]} for row in rows]
    except Exception as e:
        logger.error(f"Error getting daily practice activity for {student_id}: {e}")
        return []

