import json
import sqlite3
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ai.topic_normalizer import normalize_topic_name
from db.core import get_connection

IST = ZoneInfo("Asia/Kolkata")


def _to_ist_date(ts_str):
    """Convert a SQLite UTC timestamp or YYYY-MM-DD string to an Asia/Kolkata date."""
    if not ts_str:
        return None
    s = str(ts_str).strip()
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return dt.astimezone(IST).date()
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).date()
    except ValueError:
        return None


def get_student_performance_overview():
    """
    Returns aggregated read-only performance metrics across the entire student population
    for the Admin Academic Analytics dashboard.
    """
    conn = get_connection()
    c = conn.cursor()

    overview = {
        "total_students": 0,
        "active_students": 0,
        "average_mastery": 0.0,
        "total_practice_attempts": 0,
        "overall_accuracy": 0.0,
    }

    try:
        # 1. Total Students (eligible registered student accounts, deduplicated)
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
        overview["total_students"] = len(eligible_students)

        if not eligible_students:
            return overview

        today_ist = datetime.now(IST).date()
        cutoff_7d = today_ist - timedelta(days=6)

        # 2. Active Students (last 7 Asia/Kolkata days across Tutor/Mentor, Daily Quiz, Roadmap, Practice)
        active_7d = set()

        c.execute("SELECT username, learning_date FROM daily_learning_topics")
        for r in c.fetchall():
            if r["username"] in eligible_students:
                d = _to_ist_date(r["learning_date"])
                if d and cutoff_7d <= d <= today_ist:
                    active_7d.add(r["username"])

        c.execute(
            "SELECT username, quiz_date, completed_at, score, total, evaluation_json "
            "FROM daily_quizzes WHERE status = 'completed'"
        )
        completed_quizzes = [r for r in c.fetchall() if r["username"] in eligible_students]
        for r in completed_quizzes:
            d = _to_ist_date(r["completed_at"]) or _to_ist_date(r["quiz_date"])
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

        c.execute("SELECT student_id, result, created_at FROM practice_attempts")
        practice_rows = [r for r in c.fetchall() if r["student_id"] in eligible_students]
        for r in practice_rows:
            d = _to_ist_date(r["created_at"])
            if d and cutoff_7d <= d <= today_ist:
                active_7d.add(r["student_id"])

        overview["active_students"] = len(active_7d)

        # 3. Average Mastery (student-weighted across students with mastery data)
        student_topics = {}  # username -> {norm_topic: [scores]}

        c.execute("SELECT student_id, topic, mastery_score FROM topic_mastery")
        for r in c.fetchall():
            u = r["student_id"]
            if u not in eligible_students:
                continue
            norm_t = normalize_topic_name(r["topic"])
            student_topics.setdefault(u, {}).setdefault(norm_t, []).append(float(r["mastery_score"]))

        for q in completed_quizzes:
            u = q["username"]
            eval_raw = q["evaluation_json"]
            if not eval_raw:
                continue
            try:
                eval_data = json.loads(eval_raw) if isinstance(eval_raw, str) else eval_raw
            except (TypeError, ValueError):
                continue
            tp = eval_data.get("topic_performance") if isinstance(eval_data, dict) else None
            if isinstance(tp, list):
                items = [(it.get("topic"), it) for it in tp if isinstance(it, dict) and it.get("topic")]
            elif isinstance(tp, dict):
                items = list(tp.items())
            else:
                continue
            for raw_t, perf in items:
                if not isinstance(perf, dict):
                    continue
                if "percentage" in perf and perf["percentage"] is not None:
                    pct = float(perf["percentage"])
                elif perf.get("total"):
                    pct = (float(perf.get("score", perf.get("correct", 0))) / float(perf["total"])) * 100.0
                else:
                    continue
                norm_t = normalize_topic_name(raw_t)
                student_topics.setdefault(u, {}).setdefault(norm_t, []).append(pct)

        student_masteries = []
        for u, topics_map in student_topics.items():
            if not topics_map:
                continue
            topic_avgs = [sum(scores) / len(scores) for scores in topics_map.values()]
            student_masteries.append(sum(topic_avgs) / len(topic_avgs))

        if student_masteries:
            overview["average_mastery"] = round(sum(student_masteries) / len(student_masteries), 1)

        # 4. Total Practice Attempts (legacy question attempts + completed Daily Quiz question totals)
        legacy_count = len(practice_rows)
        legacy_correct = sum(
            1 for r in practice_rows
            if str(r["result"]).strip().lower() in ("correct", "master", "1")
        )
        quiz_total = sum(float(q["total"] or 0) for q in completed_quizzes)
        quiz_score = sum(float(q["score"] or 0) for q in completed_quizzes)

        total_attempts = int(round(legacy_count + quiz_total))
        combined_total = legacy_count + quiz_total
        overview["total_practice_attempts"] = total_attempts

        # 5. Overall Practice Accuracy (weighted)
        if combined_total > 0:
            overview["overall_accuracy"] = round(((legacy_correct + quiz_score) / combined_total) * 100)

    except Exception as e:
        print(f"Error fetching student performance overview: {e}")
    finally:
        conn.close()

    return overview
