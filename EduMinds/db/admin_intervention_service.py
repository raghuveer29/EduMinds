import json
import sqlite3
import logging
from collections import defaultdict
import datetime
from zoneinfo import ZoneInfo
from db.admin_academic_analytics_service import _to_ist_date
from db.core import get_connection
from ai.topic_normalizer import normalize_topic_name

IST = ZoneInfo("Asia/Kolkata")

logger = logging.getLogger(__name__)

def get_academic_intervention_overview():
    """
    Analyzes existing academic data using bulk SQL aggregation to classify students
    into risk categories and identify weak topics.
    Designed to prevent N+1 query problems and maintain strict Read-Only integrity.
    """
    conn = get_connection()
    c = conn.cursor()
    
    # 1. Bulk load all students
    try:
        c.execute("""
            SELECT username, COALESCE(NULLIF(full_name, ''), username) as name 
            FROM users 
            WHERE LOWER(role) = 'student'
        """)
        students = {row["username"]: {
            "username": row["username"], 
            "name": row["name"], 
            "total_attempts": 0, 
            "correct_attempts": 0, 
            "active_days": set(), 
            "topics_raw": []
        } for row in c.fetchall()}
    except Exception as e:
        logger.error(f"Intervention Audit Error (Users): {e}")
        conn.close()
        return {"summary": {}, "students": [], "weak_topics": []}
    
    # 2. Bulk load all practice attempts (for accuracy, total attempts, and consistency)
    try:
        c.execute("""
            SELECT student_id, result, 
                   date(created_at) as attempt_date,
                   (created_at >= datetime('now', '-30 days')) as is_recent
            FROM practice_attempts
        """)
        for row in c.fetchall():
            s_id = row["student_id"]
            if s_id in students:
                students[s_id]["total_attempts"] += 1
                
                # Accuracy logic (safely fixed exact match)
                res_str = str(row["result"]).strip().lower()
                if res_str in ('correct', 'master', '1'):
                    students[s_id]["correct_attempts"] += 1
                    
                # Consistency logic (active days in last 30 days)
                if row["is_recent"] and row["attempt_date"]:
                    students[s_id]["active_days"].add(row["attempt_date"])
    except Exception as e:
        logger.error(f"Intervention Audit Error (Attempts): {e}")

    # 3. Bulk load topic mastery
    try:
        c.execute("SELECT student_id, topic, mastery_score FROM topic_mastery")
        for row in c.fetchall():
            s_id = row["student_id"]
            if s_id in students:
                students[s_id]["topics_raw"].append({
                    "topic": normalize_topic_name(row["topic"]),
                    "score": float(row["mastery_score"] or 0)
                })
    except Exception as e:
        logger.error(f"Intervention Audit Error (Mastery): {e}")

    # 4. Bulk load completed Daily Quizzes
    try:
        today_ist = datetime.datetime.now(IST).date()
        cutoff_30d = today_ist - datetime.timedelta(days=29)
        c.execute(
            "SELECT username, quiz_date, completed_at, score, total, evaluation_json "
            "FROM daily_quizzes WHERE status = 'completed'"
        )
        for row in c.fetchall():
            s_id = row["username"]
            if s_id not in students:
                continue
            q_total = float(row["total"] or 0)
            q_score = float(row["score"] or 0)
            students[s_id]["total_attempts"] += int(round(q_total))
            students[s_id]["correct_attempts"] += q_score

            q_date = _to_ist_date(row["completed_at"]) or _to_ist_date(row["quiz_date"])
            if q_date and cutoff_30d <= q_date <= today_ist:
                students[s_id]["active_days"].add(q_date.strftime("%Y-%m-%d"))

            eval_raw = row["evaluation_json"]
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
                students[s_id]["topics_raw"].append({
                    "topic": normalize_topic_name(raw_t),
                    "score": pct
                })
    except Exception as e:
        logger.error(f"Intervention Audit Error (Daily Quizzes): {e}")
    finally:
        conn.close()
        
    # Process each student using the loaded dicts
    summary = {
        "not_started": 0,
        "at_risk": 0,
        "needs_attention": 0,
        "on_track": 0,
        "developing": 0
    }
    
    processed_students = []
    global_weak_topics = defaultdict(lambda: {"total_score": 0.0, "student_count": 0})
    
    for s_id, s_data in students.items():
        # Consistency
        active_days = len(s_data["active_days"])
        if active_days >= 15:
            consistency = "Excellent"
        elif active_days >= 8:
            consistency = "Good"
        elif active_days >= 3:
            consistency = "Average"
        else:
            consistency = "Needs Improvement"
            
        # Accuracy
        total_att = s_data["total_attempts"]
        accuracy = int(round((s_data["correct_attempts"] / total_att) * 100)) if total_att > 0 else 0
        
        # Mastery & Topics
        topics_grouped = defaultdict(list)
        for t in s_data["topics_raw"]:
            topics_grouped[t["topic"]].append(t["score"])
            
        merged_topics = []
        overall_mastery = 0
        
        if topics_grouped:
            total_mastery = 0
            for t_name, scores in topics_grouped.items():
                avg_score = sum(scores) / len(scores)
                merged_topics.append({
                    "topic": t_name,
                    "mastery": int(round(avg_score))
                })
                total_mastery += avg_score
                
                # Global weak topics tracker (only count if mastery < 50)
                if avg_score < 50:
                    global_weak_topics[t_name]["total_score"] += avg_score
                    global_weak_topics[t_name]["student_count"] += 1
                    
            overall_mastery = int(round(total_mastery / len(topics_grouped)))
            
        primary_weak_topics = [t for t in merged_topics if t["mastery"] < 50]
        primary_weak_topics.sort(key=lambda x: x["mastery"])
        
        # Classification Priority Engine
        status = "Developing"
        
        if total_att == 0:
            status = "Not Started"
        elif total_att >= 3 and overall_mastery < 40 and accuracy < 50 and consistency == "Needs Improvement":
            status = "At Risk"
        elif overall_mastery >= 70 and accuracy >= 60:
            status = "On Track"
        elif overall_mastery < 50 or accuracy < 60:
            status = "Needs Attention"
            
        summary[status.lower().replace(" ", "_")] += 1
        
        # Recommendations Engine
        recs = []
        if status == "Not Started":
            recs.append("Encourage the student to begin their first practice activity.")
        else:
            if primary_weak_topics:
                worst_topic = primary_weak_topics[0]["topic"]
                recs.append(f"Prioritize revision of {worst_topic}.")
            if overall_mastery < 40:
                recs.append("Recommend focused revision and additional practice.")
            if accuracy < 50:
                recs.append("Recommend reviewing incorrect answers and practicing the topic again.")
            if consistency == "Needs Improvement":
                recs.append("Recommend a regular practice schedule.")
            
        recommendation_str = " ".join(recs) if recs else "Keep up the good work."
        
        processed_students.append({
            "username": s_data["username"],
            "name": s_data["name"],
            "status": status,
            "mastery": overall_mastery,
            "accuracy": accuracy,
            "practice_attempts": total_att,
            "consistency": consistency,
            "primary_weak_topics": primary_weak_topics,
            "recommendation": recommendation_str
        })
        
    # Format global weak topics
    weak_topics_list = []
    for t_name, data in global_weak_topics.items():
        weak_topics_list.append({
            "topic": t_name,
            "mastery": int(round(data["total_score"] / data["student_count"])),
            "student_count": data["student_count"]
        })
    weak_topics_list.sort(key=lambda x: x["mastery"])
    
    return {
        "summary": summary,
        "students": processed_students,
        "weak_topics": weak_topics_list
    }
