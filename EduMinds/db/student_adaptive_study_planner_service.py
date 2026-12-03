import logging
from db.topic_mastery_repository import get_all_mastery
from db.student_learning_insights_service import get_student_learning_insights
from db.student_streak_service import get_student_learning_streak
from db.student_achievement_service import get_student_achievements
import random

logger = logging.getLogger(__name__)

def get_adaptive_study_plan(username):
    """
    Read-only service to generate an adaptive, personalized study plan.
    Reads mastery, insights, streaks, and achievements.
    """
    masteries = get_all_mastery(username)
    insights = get_student_learning_insights(username)
    streak_data = get_student_learning_streak(username)
    
    # Process topics
    focus_topics = []
    revision_topics = []
    strong_topics = []
    
    # Sort masteries by score ascending
    sorted_masteries = sorted(masteries, key=lambda x: float(x.get('mastery_score', 0)))
    
    for m in sorted_masteries:
        topic = m.get('topic')
        score = float(m.get('mastery_score', 0))
        
        if score >= 80:
            strong_topics.append(topic)
        elif 50 <= score <= 70:
            revision_topics.append(topic)
            
    # Focus topics: top 3 lowest mastery
    focus_topics = [m.get('topic') for m in sorted_masteries[:3]]
    
    # Estimated time
    mastery_avg = insights.get('mastery_average', 0)
    current_streak = streak_data.get('current_streak', 0)
    consistency = insights.get('practice_consistency', 'Average')
    
    if consistency == 'Excellent' and mastery_avg > 60:
        estimated_time = "45 Minutes"
    elif current_streak > 7:
        estimated_time = "1 Hour"
    elif consistency == 'Good':
        estimated_time = "30 Minutes"
    else:
        estimated_time = "15 Minutes"
        
    # Difficulty target
    acc = insights.get('accuracy', 0)
    conf = insights.get('confidence_level', 'Low')
    
    if acc >= 80 and conf == 'High':
        difficulty = "Hard"
    elif acc >= 60 and conf == 'Medium':
        difficulty = "Medium"
    else:
        difficulty = "Easy"
        
    # Practice target
    practice_target = 5 if estimated_time == "15 Minutes" else 10 if estimated_time == "30 Minutes" else 15
    
    # Daily goal
    if focus_topics:
        daily_goal = f"Study {focus_topics[0]} for {estimated_time}"
    else:
        daily_goal = f"Complete {practice_target} practice questions"
        
    # Weekly goal
    weekly_goal = f"Reach a {current_streak + 5} Day Streak" if current_streak > 0 else "Practice for 3 days this week"
    
    # Motivation
    motivations = [
        "You're improving every day!",
        "Keep your streak alive!",
        "Excellent consistency this week!",
        "Every question makes you stronger!",
        "Keep pushing towards your next milestone!"
    ]
    motivation = random.choice(motivations)
    if current_streak > 0:
        motivation = "Keep your streak alive!"
    elif consistency == 'Excellent':
        motivation = "Excellent consistency this week!"
        
    return {
        "daily_goal": daily_goal,
        "estimated_time": estimated_time,
        "focus_topics": focus_topics,
        "revision_topics": revision_topics,
        "strong_topics": strong_topics,
        "practice_target": practice_target,
        "difficulty": difficulty,
        "weekly_goal": weekly_goal,
        "motivation": motivation
    }
