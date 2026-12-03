import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from db.admin_academic_analytics_service import _to_ist_date
from db.core import get_connection

IST = ZoneInfo("Asia/Kolkata")


def get_learning_activity_overview():
    """
    Returns read-only aggregated learning activity analytics across all students.
    Uses Asia/Kolkata calendar dates for 7-day and 30-day windows.
    """
    conn = get_connection()
    c = conn.cursor()

    result = {
        "daily_activity": [],
        "practice_attempts_7d": 0,
        "practice_attempts_30d": 0,
        "active_students_7d": 0,
    }

    try:
        c.execute(
            """
            SELECT DISTINCT username
            FROM users
            WHERE LOWER(role) = 'student'
              AND username IS NOT NULL
              AND TRIM(username) != ''
            """
        )
        eligible_students = {row["username"] for row in c.fetchall()}
        if not eligible_students:
            return result

        today_ist = datetime.now(IST).date()
        cutoff_7d = today_ist - timedelta(days=6)
        cutoff_30d = today_ist - timedelta(days=29)

        db_daily_data = {}
        attempts_7d = 0.0
        attempts_30d = 0.0
        active_7d = set()

        # 1. Legacy practice_attempts
        c.execute("SELECT student_id, created_at FROM practice_attempts")
        for r in c.fetchall():
            u = r["student_id"]
            if u not in eligible_students:
                continue
            d = _to_ist_date(r["created_at"])
            if not d:
                continue
            if cutoff_30d <= d <= today_ist:
                attempts_30d += 1
                day_str = d.strftime("%Y-%m-%d")
                db_daily_data[day_str] = db_daily_data.get(day_str, 0) + 1
            if cutoff_7d <= d <= today_ist:
                attempts_7d += 1
                active_7d.add(u)

        # 2. Completed Daily Quizzes (question totals as practice attempts)
        c.execute(
            "SELECT username, quiz_date, completed_at, total FROM daily_quizzes WHERE status = 'completed'"
        )
        for r in c.fetchall():
            u = r["username"]
            if u not in eligible_students:
                continue
            d = _to_ist_date(r["completed_at"]) or _to_ist_date(r["quiz_date"])
            if not d:
                continue
            q_total = int(round(float(r["total"] or 0)))
            if cutoff_30d <= d <= today_ist:
                attempts_30d += q_total
                day_str = d.strftime("%Y-%m-%d")
                db_daily_data[day_str] = db_daily_data.get(day_str, 0) + q_total
            if cutoff_7d <= d <= today_ist:
                attempts_7d += q_total
                active_7d.add(u)

        # 3. Learning activity (Tutor/Mentor + Roadmap) for active_students_7d
        c.execute("SELECT username, learning_date FROM daily_learning_topics")
        for r in c.fetchall():
            if r["username"] in eligible_students:
                d = _to_ist_date(r["learning_date"])
                if d and cutoff_7d <= d <= today_ist:
                    active_7d.add(r["username"])

        c.execute(
            "SELECT student_id, completed_at FROM study_plan_progress WHERE status = 'Completed'"
        )
        for r in c.fetchall():
            if r["student_id"] in eligible_students:
                d = _to_ist_date(r["completed_at"])
                if d and cutoff_7d <= d <= today_ist:
                    active_7d.add(r["student_id"])

        result["practice_attempts_7d"] = int(round(attempts_7d))
        result["practice_attempts_30d"] = int(round(attempts_30d))
        result["active_students_7d"] = len(active_7d)

        daily_activity = []
        for i in range(29, -1, -1):
            day = today_ist - timedelta(days=i)
            day_str = day.strftime("%Y-%m-%d")
            display_day = day.strftime("%b %d")
            daily_activity.append({
                "date": day_str,
                "display_date": display_day,
                "attempts": db_daily_data.get(day_str, 0),
            })

        result["daily_activity"] = daily_activity

    except Exception as e:
        print(f"Error fetching learning activity overview: {e}")
    finally:
        conn.close()

    return result
