import logging
from .core import get_connection

logger = logging.getLogger(__name__)

def save_topic_mastery(student_id, topic, mastery_score, mastery_level, attempt_count, score_version):
    """
    Save or update topic mastery score and level for a student in SQLite.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO topic_mastery (
                student_id, topic, mastery_score, mastery_level, attempt_count, score_version, last_updated
            ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(student_id, topic) DO UPDATE SET
                mastery_score = excluded.mastery_score,
                mastery_level = excluded.mastery_level,
                attempt_count = excluded.attempt_count,
                score_version = excluded.score_version,
                last_updated = CURRENT_TIMESTAMP
        """, (student_id, topic, mastery_score, mastery_level, attempt_count, score_version))
        conn.commit()
        conn.close()
        
        # Sprint 5.4.2.1 developer logging requirement
        logger.info(
            "Mastery Updated\n\nStudent:\n%s\n\nTopic:\n%s\n\nAttempts:\n%d\n\nScore:\n%d\n\nLevel:\n%s\n\nVersion:\n%d",
            student_id, topic, attempt_count, int(round(mastery_score)), mastery_level, score_version
        )
        return True
    except Exception as e:
        logger.error(f"Error saving topic mastery for {student_id} on {topic}: {e}")
        return False

def get_topic_mastery(student_id, topic):
    """
    Retrieve the mastery record for a specific student and topic.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT * FROM topic_mastery
            WHERE student_id = ? AND topic = ?
        """, (student_id, topic))
        row = c.fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception as e:
        logger.error(f"Error getting topic mastery for {student_id} on {topic}: {e}")
        return None

def get_all_mastery(student_id):
    """
    Retrieve all topic mastery records for a specific student.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT * FROM topic_mastery
            WHERE student_id = ?
            ORDER BY last_updated DESC
        """, (student_id,))
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Error getting all topic mastery for {student_id}: {e}")
        return []
