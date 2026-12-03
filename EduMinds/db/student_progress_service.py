"""
Sprint 5.4.4.1 – Student Progress Dashboard Data Aggregation Service
====================================================================
Aggregates data from practice_attempts, topic_mastery, and mentor_sessions
into structured dictionaries for the Student Progress Dashboard.
"""
import logging
from .core import get_connection

logger = logging.getLogger(__name__)


def get_progress_summary(student_id: str) -> dict:
    """
    Aggregates overall progress statistics for a student.
    Returns a dictionary with total sessions, attempts, and mastery level counts.
    """
    try:
        conn = get_connection()
        c = conn.cursor()

        # Total study sessions
        c.execute("SELECT COUNT(*) FROM mentor_sessions WHERE username = ?", (student_id,))
        total_sessions = c.fetchone()[0] or 0

        # Total practice attempts (legacy practice_attempts + completed Daily Quizzes)
        c.execute("SELECT COUNT(*) FROM practice_attempts WHERE student_id = ?", (student_id,))
        legacy_attempts = c.fetchone()[0] or 0

        from .daily_quiz_repository import get_completed_daily_quizzes
        completed_quizzes = get_completed_daily_quizzes(student_id)
        quiz_attempts_total = sum(int(q.get("total") or 0) for q in completed_quizzes)
        total_attempts = legacy_attempts + quiz_attempts_total

        # Mastery level counts
        c.execute("""
            SELECT mastery_level, COUNT(*) FROM topic_mastery
            WHERE student_id = ?
            GROUP BY mastery_level
        """, (student_id,))
        level_counts = {"Mastered": 0, "Good": 0, "Learning": 0, "Needs Revision": 0}
        for row in c.fetchall():
            level_counts[row[0]] = row[1]

        conn.close()

        summary = {
            "total_sessions": total_sessions,
            "total_attempts": total_attempts,
            "mastered": level_counts["Mastered"],
            "good": level_counts["Good"],
            "learning": level_counts["Learning"],
            "needs_revision": level_counts["Needs Revision"]
        }

        logger.info(
            "Student Progress Dashboard Loaded\n\nStudent:\n%s\n\nSessions:\n%d\n\nPractice Attempts:\n%d\n\nMastered:\n%d",
            student_id, total_sessions, total_attempts, level_counts["Mastered"]
        )

        return summary
    except Exception as e:
        logger.error("Error aggregating progress summary for %s: %s", student_id, e)
        return {
            "total_sessions": 0,
            "total_attempts": 0,
            "mastered": 0,
            "good": 0,
            "learning": 0,
            "needs_revision": 0
        }
