import json
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ai.topic_normalizer import normalize_topic_name
from db.admin_academic_analytics_service import _to_ist_date
from db.daily_quiz_repository import get_completed_daily_quizzes
from db.practice_attempt_repository import get_recent_attempts, get_daily_practice_activity
from db.topic_mastery_repository import get_all_mastery
from db.student_progress_analytics import get_progress_analytics

IST = ZoneInfo("Asia/Kolkata")

logger = logging.getLogger(__name__)

def get_student_learning_insights(username):
    """
    Read-only service to generate AI Learning Insights.
    Reads practice attempts, mastery, and analytics to calculate insights.
    """
    
    # 1. Fetch data
    attempts = get_recent_attempts(username, limit=10000)
    masteries = list(get_all_mastery(username))
    daily_activity = get_daily_practice_activity(username, days=30)
    completed_quizzes = get_completed_daily_quizzes(username)

    # 2. Base metrics
    legacy_attempts = len(attempts)
    legacy_correct = 0

    for att in attempts:
        res = str(att.get('result', '')).lower()
        if 'correct' in res or 'master' in res or res == '1':
            legacy_correct += 1

    quiz_total = sum(float(q.get('total') or 0) for q in completed_quizzes)
    quiz_score = sum(float(q.get('score') or 0) for q in completed_quizzes)

    total_attempts = int(round(legacy_attempts + quiz_total))
    combined_total = legacy_attempts + quiz_total
    accuracy = int(round(((legacy_correct + quiz_score) / combined_total) * 100)) if combined_total > 0 else 0

    # Merge topic_mastery with completed Daily Quiz topic_performance
    topic_scores = {}
    for m in masteries:
        norm_t = normalize_topic_name(m.get('topic', ''))
        if norm_t:
            topic_scores.setdefault(norm_t, []).append(float(m.get('mastery_score', 0)))

    today_ist = datetime.now(IST).date()
    cutoff_30d = today_ist - timedelta(days=29)
    active_dates_30 = {d.get('date') for d in daily_activity if d.get('date')}

    for q in completed_quizzes:
        q_date = _to_ist_date(q.get('completed_at')) or _to_ist_date(q.get('quiz_date'))
        if q_date and cutoff_30d <= q_date <= today_ist:
            active_dates_30.add(q_date.strftime('%Y-%m-%d'))

        eval_raw = q.get('evaluation_json')
        if not eval_raw:
            continue
        try:
            eval_data = json.loads(eval_raw) if isinstance(eval_raw, str) else eval_raw
        except (TypeError, ValueError):
            continue
        tp = eval_data.get('topic_performance') if isinstance(eval_data, dict) else None
        if isinstance(tp, list):
            items = [(it.get('topic'), it) for it in tp if isinstance(it, dict) and it.get('topic')]
        elif isinstance(tp, dict):
            items = list(tp.items())
        else:
            continue
        for raw_t, perf in items:
            if not isinstance(perf, dict):
                continue
            if 'percentage' in perf and perf['percentage'] is not None:
                pct = float(perf['percentage'])
            elif perf.get('total'):
                pct = (float(perf.get('score', perf.get('correct', 0))) / float(perf['total'])) * 100.0
            else:
                continue
            norm_t = normalize_topic_name(raw_t)
            if norm_t:
                topic_scores.setdefault(norm_t, []).append(pct)

    merged_masteries = [
        {'topic': t, 'mastery_score': sum(scores) / len(scores)}
        for t, scores in topic_scores.items()
    ]
    masteries = merged_masteries

    total_mastery = sum(float(m.get('mastery_score', 0)) for m in masteries)
    mastery_average = round(total_mastery / len(masteries), 1) if masteries else 0
    
    strongest_topic = "None"
    weakest_topic = "None"
    
    if masteries:
        sorted_mastery = sorted(masteries, key=lambda x: float(x.get('mastery_score', 0)))
        weakest_topic = sorted_mastery[0].get('topic', 'None')
        strongest_topic = sorted_mastery[-1].get('topic', 'None')
        
    # 3. Intelligent Insights
    
    # Practice Consistency
    # Based on days active in the last 30 days
    active_days_30 = len(active_dates_30)
    if active_days_30 >= 15:
        practice_consistency = "Excellent"
    elif active_days_30 >= 8:
        practice_consistency = "Good"
    elif active_days_30 >= 3:
        practice_consistency = "Average"
    else:
        practice_consistency = "Needs Improvement"
        
    # Learning Speed
    # A simple heuristic: High mastery with fewer attempts is fast.
    avg_attempts_per_topic = total_attempts / len(masteries) if masteries else 0
    if mastery_average >= 80 and avg_attempts_per_topic < 5:
        learning_speed = "Fast"
    elif mastery_average >= 50 and avg_attempts_per_topic < 10:
        learning_speed = "Normal"
    elif mastery_average > 0:
        learning_speed = "Slow"
    else:
        learning_speed = "Not enough data"
        
    # Confidence Level
    if accuracy >= 80:
        confidence_level = "High"
    elif accuracy >= 60:
        confidence_level = "Medium"
    else:
        confidence_level = "Low"
        
    # Recommended Focus
    recommended_focus = weakest_topic if weakest_topic != "None" else "Start a new topic"
    next_goal = f"Reach {mastery_average + 10}% mastery in {recommended_focus}" if weakest_topic != "None" else "Complete your first lesson"
    
    # 4. AI Summary
    if total_attempts == 0:
        summary = "Welcome! You haven't started practicing yet.\nStart by choosing a topic to learn.\nYour AI Mentor is ready to help you.\nPractice consistently to build your mastery.\nGood luck!"
    else:
        if strongest_topic != "None":
            line1 = f"You are performing well in {strongest_topic}."
        else:
            line1 = "You are making steady progress."
            
        line2 = f"Your weakest area is {weakest_topic}." if weakest_topic != "None" else "Keep learning new topics."
        line3 = f"Your practice consistency is {practice_consistency.lower()}."
        line4 = f"Continue practicing {recommended_focus} to improve overall mastery."
        line5 = f"Your accuracy is {accuracy}%, indicating a {confidence_level.lower()} confidence level."
        
        summary = f"{line1}\n{line2}\n{line3}\n{line4}\n{line5}"
        
    # Color logic will be applied in the Jinja template based on the values.
    
    return {
        "overall_performance": f"{accuracy}% Accuracy",
        "strongest_topic": strongest_topic,
        "weakest_topic": weakest_topic,
        "accuracy": accuracy,
        "mastery_average": mastery_average,
        "practice_consistency": practice_consistency,
        "learning_speed": learning_speed,
        "recommended_focus": recommended_focus,
        "confidence_level": confidence_level,
        "next_goal": next_goal,
        "summary": summary
    }
