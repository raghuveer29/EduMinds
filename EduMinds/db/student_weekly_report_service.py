"""
Sprint 5.5.1 – Weekly Learning Report Foundation Service
=========================================================
Aggregates student learning data over the last 7 days from mentor_sessions,
practice_attempts, and topic_mastery tables.
"""
import logging
from datetime import datetime, timedelta
from .core import get_connection
from .student_progress_analytics import get_progress_analytics

logger = logging.getLogger(__name__)


def get_weekly_report(student_id: str) -> dict:
    """
    Gathers and aggregates 7-day learning report metrics for a student.
    Returns structured dictionary with summary metrics, timeline, and topic details.
    """
    try:
        conn = get_connection()
        c = conn.cursor()

        # Date boundary: 7 days ago in Asia/Kolkata
        try:
            from zoneinfo import ZoneInfo
            ist_tz = ZoneInfo("Asia/Kolkata")
        except Exception:
            from datetime import timezone
            ist_tz = timezone(timedelta(hours=5, minutes=30))

        now = datetime.now(ist_tz)
        seven_days_ago = (now - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
        seven_days_ago_str = seven_days_ago.strftime("%Y-%m-%d %H:%M:%S")

        from .daily_quiz_repository import get_completed_daily_quizzes
        completed_quizzes = get_completed_daily_quizzes(student_id, days=7)
        quiz_attempts_7d = sum(int(q.get("total") or 0) for q in completed_quizzes)
        quiz_score_7d = sum(float(q.get("score") or 0.0) for q in completed_quizzes)

        # 1. Total Study Sessions in last 7 days
        c.execute("""
            SELECT COUNT(*) FROM mentor_sessions
            WHERE username = ? AND datetime(created_at, '+5 hours', '+30 minutes') >= ?
        """, (student_id, seven_days_ago_str))
        study_sessions = c.fetchone()[0] or 0

        # 2. Total Practice Attempts in last 7 days (legacy + completed Daily Quizzes)
        c.execute("""
            SELECT COUNT(*) FROM practice_attempts
            WHERE student_id = ? AND datetime(created_at, '+5 hours', '+30 minutes') >= ?
        """, (student_id, seven_days_ago_str))
        legacy_practice_7d = c.fetchone()[0] or 0
        practice_attempts = legacy_practice_7d + quiz_attempts_7d

        # 3. Unique Topics Practiced in last 7 days (computed after merging below)

        # 4 & 5 & 6. Reuse analytics information for average mastery, strongest topic, and needs improvement
        analytics = get_progress_analytics(student_id) or {}
        overall_summary = analytics.get("overall_summary", {})
        average_mastery = overall_summary.get("overall_mastery_percentage", 0.0)
        strongest_topic = overall_summary.get("strongest_topic")
        needs_improvement = overall_summary.get("weakest_topic")

        # 7. Timeline of activity over the last 7 days
        c.execute("""
            SELECT session_id, title, created_at FROM mentor_sessions
            WHERE username = ? AND created_at >= ?
            ORDER BY created_at ASC
        """, (student_id, seven_days_ago_str))
        weekly_sessions = [dict(row) for row in c.fetchall()]

        c.execute("""
            SELECT id, topic, practice_type, result, created_at FROM practice_attempts
            WHERE student_id = ? AND created_at >= ?
            ORDER BY created_at ASC
        """, (student_id, seven_days_ago_str))
        weekly_attempts = [dict(row) for row in c.fetchall()]

        conn.close()

        # Build daily timeline for each of the last 7 days
        timeline = []
        for i in range(7):
            day_date = (seven_days_ago + timedelta(days=i)).date()
            day_date_str = day_date.strftime("%Y-%m-%d")
            day_name = day_date.strftime("%A")
            formatted_date = day_date.strftime("%d %b %Y")
            is_today = (day_date == now.date())

            # Filter events for this day
            day_session_events = [
                s for s in weekly_sessions
                if str(s.get("created_at", "")).startswith(day_date_str)
            ]
            day_attempt_events = [
                a for a in weekly_attempts
                if str(a.get("created_at", "")).startswith(day_date_str)
            ]
            day_quiz_attempts = sum(
                int(q.get("total") or 0)
                for q in completed_quizzes
                if q.get("quiz_date") == day_date_str
            )
            total_day_attempts = len(day_attempt_events) + day_quiz_attempts

            has_activity = bool(day_session_events or total_day_attempts > 0)
            
            activity_parts = []
            if day_session_events:
                activity_parts.append(f"{len(day_session_events)} Study Session{'s' if len(day_session_events) > 1 else ''}")
            if total_day_attempts > 0:
                activity_parts.append(f"{total_day_attempts} Practice Attempt{'s' if total_day_attempts > 1 else ''}")

            activity_summary = " • ".join(activity_parts) if activity_parts else "No Activity"

            timeline.append({
                "day_name": day_name,
                "date": formatted_date,
                "is_today": is_today,
                "has_activity": has_activity,
                "activity_summary": activity_summary,
                "session_count": len(day_session_events),
                "attempt_count": total_day_attempts
            })

        # 8. Practiced topics list table with breakdown (legacy + completed Daily Quizzes)
        topic_groups: dict[str, dict] = {}
        legacy_correct_7d = 0
        for att in weekly_attempts:
            tp = att.get("topic", "General")
            if tp not in topic_groups:
                topic_groups[tp] = {"attempts": 0, "correct": 0}
            topic_groups[tp]["attempts"] += 1
            if att.get("result") == "Correct":
                topic_groups[tp]["correct"] += 1
                legacy_correct_7d += 1

        for q in completed_quizzes:
            ev = q.get("evaluation_json") or {}
            if not isinstance(ev, dict):
                continue
            for tp_item in ev.get("topic_performance", []) or []:
                tp = str(tp_item.get("topic", "")).strip() or "General"
                t_tot = int(tp_item.get("total") or 0)
                t_cor = int(tp_item.get("correct") or 0)
                if t_tot <= 0:
                    continue
                if tp not in topic_groups:
                    topic_groups[tp] = {"attempts": 0, "correct": 0}
                topic_groups[tp]["attempts"] += t_tot
                topic_groups[tp]["correct"] += t_cor

        practiced_topics_list = []
        for tp, data in topic_groups.items():
            acc = round((data["correct"] / data["attempts"]) * 100, 1) if data["attempts"] > 0 else 0.0
            practiced_topics_list.append({
                "topic": tp,
                "attempt_count": data["attempts"],
                "correct_count": data["correct"],
                "accuracy_percentage": acc
            })

        topics_practiced = len(practiced_topics_list)
        total_weighted_score = legacy_correct_7d + quiz_score_7d
        weekly_accuracy = round((total_weighted_score / practice_attempts) * 100, 1) if practice_attempts > 0 else 0.0

        report = {
            "study_sessions": study_sessions,
            "practice_attempts": practice_attempts,
            "topics_practiced": topics_practiced,
            "weekly_accuracy": weekly_accuracy,
            "average_mastery": average_mastery,
            "strongest_topic": strongest_topic,
            "needs_improvement": needs_improvement,
            "total_weekly_activity": study_sessions + practice_attempts,
            "timeline": timeline,
            "practiced_topics_list": practiced_topics_list
        }
        report["weekly_summary"] = build_weekly_summary(report)
        _calculate_goals_and_achievements(report)

        logger.info(
            "Weekly Learning Report Generated\n\nStudent:\n%s\n\nStudy Sessions:\n%d\n\nPractice Attempts:\n%d\n\nTopics Practiced:\n%d\n\nAvg Mastery:\n%.1f%%",
            student_id, study_sessions, practice_attempts, topics_practiced, average_mastery
        )

        return report

    except Exception as e:
        logger.error(f"Error generating weekly report for {student_id}: {e}")
        return _empty_weekly_report()


def build_weekly_summary(report: dict) -> str:
    """
    Sprint 5.5.3 – Deterministic AI-style Weekly Summary Builder
    Generates a concise learning summary based on 7-day activity metrics.
    Zero external AI calls.
    """
    if not report:
        return "No learning activity was recorded this week. Start learning with your AI Mentor to build your weekly progress report."

    total_activity = report.get("total_weekly_activity", 0)
    study_sessions = report.get("study_sessions", 0)
    practice_attempts = report.get("practice_attempts", 0)

    if total_activity == 0 or (study_sessions == 0 and practice_attempts == 0):
        return "No learning activity was recorded this week. Start learning with your AI Mentor to build your weekly progress report."

    topics_practiced = report.get("topics_practiced", 0)
    average_mastery = report.get("average_mastery", 0.0)
    strongest_topic = report.get("strongest_topic")
    needs_improvement = report.get("needs_improvement")

    parts = []

    # Sentence 1: Activity stats
    sess_str = f"{study_sessions} study session{'s' if study_sessions != 1 else ''}"
    att_str = f"{practice_attempts} practice attempt{'s' if practice_attempts != 1 else ''}"
    top_str = f"{topics_practiced} topic{'s' if topics_practiced != 1 else ''}"
    parts.append(f"This week you completed {sess_str} and {att_str} across {top_str}.")

    # Sentence 2: Average Mastery
    if average_mastery > 0:
        parts.append(f"Your average mastery reached {int(round(average_mastery))}%.")

    # Sentence 3: Strongest & Weakest topics
    if strongest_topic and needs_improvement and strongest_topic != needs_improvement:
        parts.append(f"Your strongest topic was {strongest_topic}, while {needs_improvement} needs more attention.")
    elif strongest_topic:
        parts.append(f"Your strongest topic was {strongest_topic}.")
    elif needs_improvement:
        parts.append(f"{needs_improvement} currently needs the most attention.")

    # Sentence 4: Encouragement
    parts.append("Keep up your consistent learning to continue improving.")

    return " ".join(parts)


def _calculate_goals_and_achievements(report: dict):
    """
    Sprint 5.5.4 – Goals & Achievements Calculator
    Computes weekly goals progress and unlocks achievements badges based on report metrics.
    """
    study_sessions = report.get("study_sessions", 0)
    practice_attempts = report.get("practice_attempts", 0)
    average_mastery = report.get("average_mastery", 0.0)

    # 1. Weekly Goals
    goals = [
        {
            "id": "study_sessions",
            "title": "Study Sessions",
            "icon": "📚",
            "current": study_sessions,
            "target": 5,
            "unit": "sessions",
            "percentage": min(int(round((study_sessions / 5) * 100)), 100) if 5 > 0 else 0,
            "status": "Completed" if study_sessions >= 5 else ("In Progress" if study_sessions > 0 else "Not Started")
        },
        {
            "id": "practice_attempts",
            "title": "Practice Attempts",
            "icon": "📝",
            "current": practice_attempts,
            "target": 10,
            "unit": "attempts",
            "percentage": min(int(round((practice_attempts / 10) * 100)), 100) if 10 > 0 else 0,
            "status": "Completed" if practice_attempts >= 10 else ("In Progress" if practice_attempts > 0 else "Not Started")
        },
        {
            "id": "average_mastery",
            "title": "Average Mastery",
            "icon": "🎯",
            "current": int(round(average_mastery)),
            "target": 80,
            "unit": "%",
            "percentage": min(int(round((average_mastery / 80) * 100)), 100) if 80 > 0 else 0,
            "status": "Completed" if average_mastery >= 80 else ("In Progress" if average_mastery > 0 else "Not Started")
        }
    ]

    # 2. Achievement Badges
    achievements = []
    if study_sessions >= 5:
        achievements.append({
            "title": "Consistent Learner",
            "icon": "🏅",
            "description": "Completed 5+ study sessions in a single week"
        })
    if practice_attempts >= 10:
        achievements.append({
            "title": "Practice Champion",
            "icon": "🥇",
            "description": "Completed 10+ practice attempts in a single week"
        })
    if average_mastery >= 80:
        achievements.append({
            "title": "Mastery Expert",
            "icon": "⭐",
            "description": "Reached 80%+ average mastery across all topics"
        })

    report["goals"] = goals
    report["achievements"] = achievements


def _empty_weekly_report() -> dict:
    """
    Returns empty weekly report structure on failure or new student state.
    """
    now = datetime.now()
    seven_days_ago = (now - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)

    timeline = []
    for i in range(7):
        day_date = (seven_days_ago + timedelta(days=i)).date()
        timeline.append({
            "day_name": day_date.strftime("%A"),
            "date": day_date.strftime("%d %b %Y"),
            "is_today": (day_date == now.date()),
            "has_activity": False,
            "activity_summary": "No Activity",
            "session_count": 0,
            "attempt_count": 0
        })

    empty_rep = {
        "study_sessions": 0,
        "practice_attempts": 0,
        "topics_practiced": 0,
        "average_mastery": 0.0,
        "strongest_topic": None,
        "needs_improvement": None,
        "total_weekly_activity": 0,
        "timeline": timeline,
        "practiced_topics_list": []
    }
    empty_rep["weekly_summary"] = build_weekly_summary(empty_rep)
    _calculate_goals_and_achievements(empty_rep)
    return empty_rep
