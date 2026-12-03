import json
from .core import get_connection

def get_academic_memory(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM academic_memory WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    if row:
        return dict(row)
    return {
        "username": username,
        "learning_style": "Not Set",
        "strong_subjects": "{}",
        "weak_subjects": "{}",
        "preferred_study_times": "Not Set"
    }

def update_academic_memory(username, memory_data):
    conn = get_connection()
    c = conn.cursor()
    
    # Check if exists
    c.execute("SELECT username FROM academic_memory WHERE username = ?", (username,))
    exists = c.fetchone()
    
    strong_subj = memory_data.get("strong_subjects", "{}")
    if isinstance(strong_subj, (dict, list)):
        strong_subj = json.dumps(strong_subj)
        
    weak_subj = memory_data.get("weak_subjects", "{}")
    if isinstance(weak_subj, (dict, list)):
        weak_subj = json.dumps(weak_subj)
        
    learning_style = memory_data.get("learning_style", "Not Set")
    pref_times = memory_data.get("preferred_study_times", "Not Set")
    
    if exists:
        c.execute("""
            UPDATE academic_memory 
            SET learning_style=?, strong_subjects=?, weak_subjects=?, preferred_study_times=? 
            WHERE username=?
        """, (learning_style, strong_subj, weak_subj, pref_times, username))
    else:
        c.execute("""
            INSERT INTO academic_memory (username, learning_style, strong_subjects, weak_subjects, preferred_study_times)
            VALUES (?, ?, ?, ?, ?)
        """, (username, learning_style, strong_subj, weak_subj, pref_times))
        
    conn.commit()
    conn.close()

def create_student_goal(username, title, description="", target_date=""):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO student_goals (username, title, description, target_date, status)
        VALUES (?, ?, ?, ?, 'pending')
    """, (username, title, description, target_date))
    conn.commit()
    conn.close()

def get_student_goals(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM student_goals WHERE username = ? ORDER BY created_at DESC", (username,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

# =====================================================================
# SPRINT 4.3.5: MENTOR PERSISTENT SESSIONS
# =====================================================================

def create_mentor_session(username: str, session_id: str, title: str = 'New Study Session'):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO mentor_sessions (session_id, username, title, messages)
        VALUES (?, ?, ?, '[]')
    """, (session_id, username, title))
    conn.commit()
    conn.close()

def _utc_to_ist(ts_str: str) -> str:
    """Convert a SQLite UTC timestamp ('YYYY-MM-DD HH:MM:SS') to Asia/Kolkata."""
    if not ts_str or not isinstance(ts_str, str):
        return ts_str or ""
    try:
        from datetime import datetime, timezone, timedelta
        try:
            from zoneinfo import ZoneInfo
            ist_tz = ZoneInfo("Asia/Kolkata")
        except Exception:
            ist_tz = timezone(timedelta(hours=5, minutes=30))
        dt = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return dt.astimezone(ist_tz).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return ts_str


def get_all_mentor_sessions(username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT session_id, username, title, updated_at, created_at, messages 
        FROM mentor_sessions
        WHERE username = ?
        ORDER BY updated_at DESC
    """, (username,))
    rows = c.fetchall()
    conn.close()
    
    results = []
    for row in rows:
        data = dict(row)
        data['updated_at'] = _utc_to_ist(data.get('updated_at'))
        data['created_at'] = _utc_to_ist(data.get('created_at'))
        try:
            msgs = json.loads(data['messages'])
            data['message_count'] = len(msgs)
            
            subtitle = ""
            for m in msgs:
                if m.get('role') == 'user':
                    subtitle = m.get('message', '')
                    break
            data['subtitle'] = subtitle
        except:
            data['message_count'] = 0
            data['subtitle'] = ""
        del data['messages']
        results.append(data)
        
    return results

def get_mentor_session(session_id: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM mentor_sessions WHERE session_id = ?", (session_id,))
    row = c.fetchone()
    conn.close()
    if row:
        data = dict(row)
        data['messages'] = json.loads(data['messages'])
        
        # Parse pending_context JSON
        p_ctx = data.get('pending_context')
        try:
            data['pending_context'] = json.loads(p_ctx) if p_ctx else {}
        except:
            data['pending_context'] = {}
            
        return data
    return None

def get_latest_mentor_session(username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM mentor_sessions 
        WHERE username = ? 
        ORDER BY updated_at DESC LIMIT 1
    """, (username,))
    row = c.fetchone()
    conn.close()
    if row:
        data = dict(row)
        data['messages'] = json.loads(data['messages'])
        
        # Parse pending_context JSON
        p_ctx = data.get('pending_context')
        try:
            data['pending_context'] = json.loads(p_ctx) if p_ctx else {}
        except:
            data['pending_context'] = {}
            
        return data
    return None

def update_mentor_session_pending_context(session_id: str, pending_context: dict):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "UPDATE mentor_sessions SET pending_context = ?, updated_at = CURRENT_TIMESTAMP WHERE session_id = ?",
        (json.dumps(pending_context), session_id)
    )
    conn.commit()
    conn.close()


def update_mentor_session_messages(session_id: str, messages: list, title: str = None):
    conn = get_connection()
    c = conn.cursor()
    messages_json = json.dumps(messages)
    
    if title:
        c.execute("""
            UPDATE mentor_sessions 
            SET messages = ?, title = ?, updated_at = CURRENT_TIMESTAMP 
            WHERE session_id = ?
        """, (messages_json, title, session_id))
    else:
        c.execute("""
            UPDATE mentor_sessions 
            SET messages = ?, updated_at = CURRENT_TIMESTAMP 
            WHERE session_id = ?
        """, (messages_json, session_id))
        
    conn.commit()
    conn.close()

def update_mentor_session_title(session_id: str, title: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE mentor_sessions SET title = ? WHERE session_id = ?", (title, session_id))
    conn.commit()
    conn.close()

def prune_mentor_sessions(username: str, keep_latest: int = 20):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT session_id FROM mentor_sessions 
        WHERE username = ? 
        ORDER BY updated_at DESC 
        LIMIT -1 OFFSET ?
    """, (username, keep_latest))
    rows_to_delete = c.fetchall()
    
    for row in rows_to_delete:
        c.execute("DELETE FROM mentor_sessions WHERE session_id = ?", (row['session_id'],))
        
    conn.commit()
    conn.close()

def update_goal_status(goal_id, username, status):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE student_goals SET status = ? WHERE id = ? AND username = ?", (status, goal_id, username))
    conn.commit()
    conn.close()

def save_study_plan(username, plan_json):
    conn = get_connection()
    c = conn.cursor()
    if isinstance(plan_json, (dict, list)):
        plan_json = json.dumps(plan_json)
        
    c.execute("INSERT INTO study_plans (username, generated_plan) VALUES (?, ?)", (username, plan_json))
    conn.commit()
    conn.close()

def get_latest_study_plan(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM study_plans WHERE username = ? ORDER BY created_at DESC LIMIT 1", (username,))
    row = c.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None
