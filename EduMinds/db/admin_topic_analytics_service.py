import json
import sqlite3
from db.core import get_connection
from ai.topic_normalizer import normalize_topic_name

def get_topic_performance_overview():
    """
    Returns read-only aggregated topic performance analytics across all students.
    Merges duplicate raw topics that resolve to the same normalized display name.
    """
    conn = get_connection()
    c = conn.cursor()
    
    result = {
        "topics": [],
        "strong_topics": [],
        "weak_topics": [],
        "average_topic_mastery": 0.0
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

        c.execute("""
            SELECT 
                topic, 
                student_id, 
                mastery_score 
            FROM topic_mastery 
        """)
        rows = c.fetchall()
        
        # Group by normalized display name
        # Structure: display_name -> { "raw_topic": str, "students": { student_id: [scores] } }
        grouped_topics = {}
        
        for row in rows:
            student_id = row["student_id"]
            if student_id not in eligible_students:
                continue
            raw_topic = row["topic"]
            mastery_score = float(row["mastery_score"])
            display_name = normalize_topic_name(raw_topic)
            
            if display_name not in grouped_topics:
                grouped_topics[display_name] = {
                    "raw_topic": raw_topic,
                    "students": {}
                }
                
            students_dict = grouped_topics[display_name]["students"]
            if student_id not in students_dict:
                students_dict[student_id] = []
                
            students_dict[student_id].append(mastery_score)

        # Include completed Daily Quiz topic_performance
        c.execute(
            "SELECT username, evaluation_json FROM daily_quizzes WHERE status = 'completed'"
        )
        for q in c.fetchall():
            student_id = q["username"]
            if student_id not in eligible_students:
                continue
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
            for raw_topic, perf in items:
                if not isinstance(perf, dict):
                    continue
                if "percentage" in perf and perf["percentage"] is not None:
                    pct = float(perf["percentage"])
                elif perf.get("total"):
                    pct = (float(perf.get("score", perf.get("correct", 0))) / float(perf["total"])) * 100.0
                else:
                    continue
                display_name = normalize_topic_name(raw_topic)
                if display_name not in grouped_topics:
                    grouped_topics[display_name] = {
                        "raw_topic": raw_topic,
                        "students": {}
                    }
                students_dict = grouped_topics[display_name]["students"]
                students_dict.setdefault(student_id, []).append(pct)
            
        merged_topics = []
        
        for display_name, data in grouped_topics.items():
            students_dict = data["students"]
            student_count = len(students_dict)
            
            if student_count == 0:
                continue
                
            # Average the scores for each student first, so a student with multiple 
            # raw topic variants doesn't disproportionately weight the final average.
            student_averages = [sum(scores) / len(scores) for scores in students_dict.values()]
            
            # Then average across all unique students
            overall_avg = sum(student_averages) / student_count
            
            merged_topics.append({
                "raw_topic": data["raw_topic"],
                "display_name": display_name,
                "student_count": student_count,
                "average_mastery": round(overall_avg)
            })
            
        # Sort by average_mastery descending
        merged_topics.sort(key=lambda x: x["average_mastery"], reverse=True)
        
        total_mastery = 0.0
        
        for topic_data in merged_topics:
            result["topics"].append(topic_data)
            total_mastery += topic_data["average_mastery"]
            
            avg_mastery = topic_data["average_mastery"]
            
            # Classification
            if avg_mastery >= 70:
                result["strong_topics"].append(topic_data)
            elif avg_mastery < 50:
                result["weak_topics"].append(topic_data)
                
        if merged_topics:
            result["average_topic_mastery"] = round(total_mastery / len(merged_topics))
            
    except Exception as e:
        print(f"Error fetching topic performance overview: {e}")
    finally:
        conn.close()
        
    return result
