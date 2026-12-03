import sqlite3
import logging
import json
from db.core import get_connection
from ai.topic_normalizer import normalize_topic_name
from db.student_progress_analytics import get_progress_analytics
from db.student_streak_service import get_student_learning_streak
from db.student_learning_insights_service import get_student_learning_insights
from db.practice_attempt_repository import get_recent_attempts
from db.daily_quiz_repository import get_completed_daily_quizzes

logger = logging.getLogger(__name__)

def get_all_students_for_select():
    """
    Fetch all active students for the Admin dropdown selector.
    """
    conn = get_connection()
    c = conn.cursor()
    students = []
    try:
        c.execute("""
            SELECT u.username, 
                   COALESCE(NULLIF(p.name, ''), NULLIF(u.full_name, ''), u.username) as display_name
            FROM users u
            LEFT JOIN profiles p ON u.username = p.username
            WHERE LOWER(u.role) = 'student'
            ORDER BY u.username ASC
        """)
        for row in c.fetchall():
            students.append({
                "username": row["username"],
                "display_name": row["display_name"]
            })
    except Exception as e:
        logger.error(f"Error fetching students for select: {e}")
    finally:
        conn.close()
    return students

def get_student_analysis(username):
    """
    Aggregates all relevant academic data for a specific student safely,
    utilizing existing repositories and services.
    """
    if not username:
        return None
        
    analysis = {
        "username": username,
        "overview": {},
        "topics": [],
        "strong_topics": [],
        "weak_topics": [],
        "recent_activity": [],
        "insights": None
    }
    
    # 1. Overview & Topics (Using Progress Analytics & Topic Mastery)
    conn = get_connection()
    c = conn.cursor()
    try:
        # Fetch name
        c.execute("SELECT full_name FROM users WHERE username = ? AND LOWER(role) = 'student'", (username,))
        row = c.fetchone()
        if not row:
            return None # Student not found or not a student
            
        analysis["full_name"] = row["full_name"] or username
        
        # Raw topic mastery fetch
        c.execute("SELECT topic, mastery_score FROM topic_mastery WHERE student_id = ?", (username,))
        raw_topics = c.fetchall()
        
        # Aggregate normalized topics from legacy topic_mastery and completed Daily Quizzes
        grouped_topics = {}
        for r in raw_topics:
            raw_t = r["topic"]
            score = float(r["mastery_score"])
            norm_t = normalize_topic_name(raw_t)
            
            if norm_t not in grouped_topics:
                grouped_topics[norm_t] = []
            grouped_topics[norm_t].append(score)

        completed_quizzes = get_completed_daily_quizzes(username)
        for q in completed_quizzes:
            eval_raw = q.get("evaluation_json")
            if not eval_raw:
                continue
            try:
                eval_data = json.loads(eval_raw) if isinstance(eval_raw, str) else eval_raw
            except (TypeError, ValueError):
                continue
            topic_perf = eval_data.get("topic_performance") if isinstance(eval_data, dict) else None
            if isinstance(topic_perf, list):
                items = [
                    (item.get("topic"), item)
                    for item in topic_perf
                    if isinstance(item, dict) and item.get("topic")
                ]
            elif isinstance(topic_perf, dict):
                items = list(topic_perf.items())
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
                if norm_t not in grouped_topics:
                    grouped_topics[norm_t] = []
                grouped_topics[norm_t].append(pct)
            
        merged_topics = []
        for norm_t, scores in grouped_topics.items():
            avg_score = sum(scores) / len(scores)
            
            classification = "Developing"
            if avg_score >= 70:
                classification = "Strong"
            elif avg_score < 50:
                classification = "Needs Attention"
                
            topic_dict = {
                "display_name": norm_t,
                "average_mastery": round(avg_score),
                "_raw_average": avg_score,
                "classification": classification
            }
            merged_topics.append(topic_dict)
            
            if avg_score >= 70:
                analysis["strong_topics"].append(topic_dict)
            elif avg_score < 50:
                analysis["weak_topics"].append(topic_dict)
                
        # Sort topics descending
        merged_topics.sort(key=lambda x: x["average_mastery"], reverse=True)
        analysis["topics"] = merged_topics
        
    except Exception as e:
        logger.error(f"Error fetching DB data for {username}: {e}")
    finally:
        conn.close()
        
    # 2. Insights & Overview Metrics
    try:
        from web.routes.student import _compute_learning_streak
        insights = get_student_learning_insights(username)
        streak_data = get_student_learning_streak(username)
        current_streak = _compute_learning_streak(username)
        
        analysis["insights"] = insights
        
        # Populate overview
        total_mastery = sum(t.get("_raw_average", t["average_mastery"]) for t in analysis["topics"])
        avg_mastery = round(total_mastery / len(analysis["topics"]), 1) if analysis["topics"] else 0
        
        # Fetch total attempts accurately directly or via insights
        attempts = get_recent_attempts(username, limit=100) # getting last 100 for recent_activity
        
        analysis["overview"] = {
            "overall_mastery": avg_mastery,
            "accuracy": insights.get("accuracy", 0),
            "current_streak": current_streak,
            "longest_streak": streak_data.get("longest_streak", 0) if streak_data else 0
        }
        
        # Parse recent activity (completed Daily Quizzes + legacy practice_attempts, newest first)
        parsed_activity = []
        for q in completed_quizzes:
            q_score = float(q.get("score") or 0)
            q_total = q.get("total") or 0
            score_str = f"{q_score:g}"
            parsed_activity.append({
                "topic": "Daily AI Quiz",
                "result": f"{score_str}/{q_total}",
                "date": q.get("quiz_date") or "Unknown",
                "difficulty": "Daily Quiz"
            })
        for att in attempts:
            parsed_activity.append({
                "topic": normalize_topic_name(att["topic"]),
                "result": att["result"],
                "date": att["created_at"].split()[0] if "created_at" in att else "Unknown",
                "difficulty": att["difficulty"]
            })
        parsed_activity.sort(key=lambda x: x["date"], reverse=True)
        analysis["recent_activity"] = parsed_activity[:10]
        
        # Calculate accurate attempts and accuracy (legacy practice_attempts + completed Daily Quizzes)
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT result FROM practice_attempts WHERE student_id = ?", (username,))
        all_results = c.fetchall()
        
        legacy_count = len(all_results)
        legacy_correct = 0
        
        for r in all_results:
            res_str = str(r["result"]).strip().lower()
            if res_str == "correct" or res_str == "master" or res_str == "1":
                legacy_correct += 1

        quiz_total = sum(float(q.get("total") or 0) for q in completed_quizzes)
        quiz_score = sum(float(q.get("score") or 0) for q in completed_quizzes)

        total_count = int(round(legacy_count + quiz_total))
        combined_total = legacy_count + quiz_total
        actual_accuracy = int(round(((legacy_correct + quiz_score) / combined_total) * 100)) if combined_total > 0 else 0
        
        analysis["overview"]["practice_attempts"] = total_count
        analysis["overview"]["accuracy"] = actual_accuracy

        if total_count == 0 and not analysis["topics"] and current_streak == 0 and insights:
            insights["summary"] = "No recorded learning or quiz activity yet."
            insights["practice_consistency"] = "No activity"
            insights["learning_speed"] = "No activity"
        
        if insights:
            insights["accuracy"] = actual_accuracy
            
            # Recalculate confidence
            if actual_accuracy >= 80:
                new_conf = "High"
            elif actual_accuracy >= 60:
                new_conf = "Medium"
            else:
                new_conf = "Low"
                
            insights["confidence_level"] = new_conf
            
            # Patch the summary string safely
            if "summary" in insights:
                lines = insights["summary"].split("\n")
                for i, line in enumerate(lines):
                    if line.startswith("Your accuracy is"):
                        lines[i] = f"Your accuracy is {actual_accuracy}%, indicating a {new_conf.lower()} confidence level."
                insights["summary"] = "\n".join(lines)
        
        conn.close()
        
    except Exception as e:
        logger.error(f"Error compiling external services for {username}: {e}")
        
    return analysis
