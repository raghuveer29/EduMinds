import logging
from db.practice_attempt_repository import get_recent_attempts
from db.topic_mastery_repository import get_all_mastery

logger = logging.getLogger(__name__)

def get_student_achievements(username):
    """
    Compute and return the student's earned and locked achievements.
    Reads from practice_attempts and topic_mastery. Does NOT modify the database.
    """
    
    # 1. Fetch data
    # We fetch all attempts by using a very high limit
    attempts = get_recent_attempts(username, limit=10000)
    masteries = get_all_mastery(username)
    
    # 2. Compute metrics
    total_attempts = len(attempts)
    
    correct_attempts = 0
    interview_attempts = 0
    
    # To find earliest date for achievements, we can sort attempts by created_at ascending
    # But since they are ordered DESC by default, we just process or use simple counts.
    # We'll just look at counts, and if earned, use the latest attempt date for simplicity
    # or the first one if we can find it.
    
    # Let's sort ascending to find the exact attempt where the condition was met.
    attempts_asc = list(reversed(attempts))
    
    first_practice_date = None
    third_correct_date = None
    tenth_practice_date = None
    fifth_interview_date = None
    
    correct_count = 0
    interview_count = 0
    
    for att in attempts_asc:
        if first_practice_date is None:
            first_practice_date = att.get('created_at')
            
        if att.get('result') == 'correct' or att.get('result') == 'Correct' or att.get('result') == 1:
            # Note: result formats may vary, handle gracefully
            pass
        
        # In this project, result is often a string like 'Mastered', 'Correct', 'Needs Revision'
        # Sprint 5 classifier uses specific result strings. Usually 'Correct' or 'Partially Correct'.
        # We will count 'Correct' and 'Mastered' as correct.
        res = str(att.get('result', '')).lower()
        if 'correct' in res or 'master' in res:
            correct_count += 1
            if correct_count == 3 and third_correct_date is None:
                third_correct_date = att.get('created_at')
                
        p_type = str(att.get('practice_type', '')).lower()
        if 'interview' in p_type:
            interview_count += 1
            if interview_count == 5 and fifth_interview_date is None:
                fifth_interview_date = att.get('created_at')
                
        if total_attempts >= 10 and tenth_practice_date is None:
            # The 10th attempt in ascending order
            if attempts_asc.index(att) == 9:
                tenth_practice_date = att.get('created_at')

    # Mastery metrics
    max_mastery = 0
    beginner_date = None
    intermediate_date = None
    advanced_date = None
    master_date = None
    
    for m in masteries:
        score = float(m.get('mastery_score', 0.0))
        max_mastery = max(max_mastery, score)
        date = m.get('last_updated')
        
        if score >= 25 and beginner_date is None:
            beginner_date = date
        if score >= 50 and intermediate_date is None:
            intermediate_date = date
        if score >= 75 and advanced_date is None:
            advanced_date = date
        if score >= 100 and master_date is None:
            master_date = date

    # 3. Build achievements list
    achievements = [
        {
            "title": "First Practice Completed",
            "icon": "🥇",
            "description": "Completed your first practice question.",
            "earned": total_attempts >= 1,
            "earned_date": first_practice_date if total_attempts >= 1 else None
        },
        {
            "title": "3 Correct Answers",
            "icon": "🔥",
            "description": "Answered three questions correctly.",
            "earned": correct_count >= 3,
            "earned_date": third_correct_date if correct_count >= 3 else None
        },
        {
            "title": "10 Practice Questions Completed",
            "icon": "📚",
            "description": "Completed 10 total practice attempts.",
            "earned": total_attempts >= 10,
            "earned_date": tenth_practice_date if total_attempts >= 10 else None
        },
        {
            "title": "Mastery Beginner",
            "icon": "⭐",
            "description": "Reached 25% mastery in any topic.",
            "earned": max_mastery >= 25,
            "earned_date": beginner_date if max_mastery >= 25 else None
        },
        {
            "title": "Intermediate Learner",
            "icon": "🚀",
            "description": "Reached 50% mastery in any topic.",
            "earned": max_mastery >= 50,
            "earned_date": intermediate_date if max_mastery >= 50 else None
        },
        {
            "title": "Advanced Learner",
            "icon": "💎",
            "description": "Reached 75% mastery in any topic.",
            "earned": max_mastery >= 75,
            "earned_date": advanced_date if max_mastery >= 75 else None
        },
        {
            "title": "Topic Master",
            "icon": "👑",
            "description": "Reached 100% mastery in any topic.",
            "earned": max_mastery >= 100, # Assuming max is 100
            "earned_date": master_date if max_mastery >= 100 else None
        },
        {
            "title": "Interview Ready",
            "icon": "🎯",
            "description": "Completed 5 interview-style practice attempts.",
            "earned": interview_count >= 5,
            "earned_date": fifth_interview_date if interview_count >= 5 else None
        }
    ]
    
    return achievements
