import logging
from datetime import datetime, date, timedelta
from db.practice_attempt_repository import get_daily_practice_activity, get_recent_attempts

logger = logging.getLogger(__name__)

def get_student_learning_streak(username):
    """
    Calculate and return the student's learning streak analytics.
    Reads from practice_attempts. Does NOT modify the database.
    """
    
    # 1. Fetch data
    # Get up to 5 years of daily activity to calculate all-time streaks
    daily_activity = get_daily_practice_activity(username, days=1825)
    recent_attempts = get_recent_attempts(username, limit=1)
    
    last_activity = None
    if recent_attempts:
        last_activity_str = recent_attempts[0].get('created_at')
        if last_activity_str:
            try:
                # Format: 2024-03-12 14:30:00
                last_activity = datetime.strptime(last_activity_str, '%Y-%m-%d %H:%M:%S')
            except ValueError:
                pass

    active_days = len(daily_activity)
    study_sessions = active_days  # Same as active days based on requirements

    today_str = date.today().strftime('%Y-%m-%d')
    yesterday_str = (date.today() - timedelta(days=1)).strftime('%Y-%m-%d')
    
    studied_today = False
    
    current_streak = 0
    longest_streak = 0
    
    if daily_activity:
        # Check if studied today
        if daily_activity[-1]['date'] == today_str:
            studied_today = True
            
        # Calculate streaks
        temp_streak = 1
        longest_streak = 1
        
        # Parse dates to calculate consecutive days
        dates = [datetime.strptime(day['date'], '%Y-%m-%d').date() for day in daily_activity]
        
        for i in range(1, len(dates)):
            diff = (dates[i] - dates[i-1]).days
            if diff == 1:
                temp_streak += 1
            else:
                temp_streak = 1
            if temp_streak > longest_streak:
                longest_streak = temp_streak
                
        # Calculate current streak
        # If last practice was today or yesterday, count backwards
        if dates[-1] == date.today() or dates[-1] == (date.today() - timedelta(days=1)):
            current_streak = 1
            for i in range(len(dates) - 1, 0, -1):
                diff = (dates[i] - dates[i-1]).days
                if diff == 1:
                    current_streak += 1
                else:
                    break
        else:
            current_streak = 0
            
    return {
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "active_days": active_days,
        "study_sessions": study_sessions,
        "studied_today": studied_today,
        "last_activity": last_activity
    }
