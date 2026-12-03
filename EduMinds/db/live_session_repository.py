"""
EduMinds AI - Live Session Database Repository
Handles CRUD operations for live mentoring rooms, participant status, and session messaging.
"""
from datetime import datetime
from .core import get_connection

def create_live_session(meeting_id, mentor_username, title, topic, description, academic_category, session_date, start_time, end_time_or_duration, participant_limit):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO live_sessions (
                meeting_id, mentor_username, title, topic, description, 
                academic_category, session_date, start_time, end_time_or_duration, participant_limit
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (meeting_id, mentor_username, title, topic, description, 
              academic_category, session_date, start_time, end_time_or_duration, participant_limit))
        conn.commit()
        return c.lastrowid
    except Exception as e:
        print(f"Error creating live session: {e}")
        return None
    finally:
        conn.close()

def get_live_session_by_meeting_id(meeting_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM live_sessions WHERE meeting_id = ?", (meeting_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_live_session_by_id(session_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM live_sessions WHERE id = ?", (session_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def update_live_session_status(meeting_id, status):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("UPDATE live_sessions SET status = ? WHERE meeting_id = ?", (status, meeting_id))
        conn.commit()
        return True
    except Exception as e:
        print(f"Error updating live session status: {e}")
        return False
    finally:
        conn.close()

def add_session_participant(session_id, student_username, status='invited'):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("""
            INSERT OR IGNORE INTO live_session_participants (
                session_id, student_username, invitation_status
            ) VALUES (?, ?, ?)
        """, (session_id, student_username, status))
        conn.commit()
        return True
    except Exception as e:
        print(f"Error adding participant: {e}")
        return False
    finally:
        conn.close()

def update_participant_status(session_id, student_username, status, joined_at=None):
    conn = get_connection()
    c = conn.cursor()
    try:
        if joined_at:
            c.execute("""
                UPDATE live_session_participants 
                SET invitation_status = ?, joined_at = ? 
                WHERE session_id = ? AND student_username = ?
            """, (status, joined_at, session_id, student_username))
        else:
            c.execute("""
                UPDATE live_session_participants 
                SET invitation_status = ? 
                WHERE session_id = ? AND student_username = ?
            """, (status, session_id, student_username))
        conn.commit()
        return True
    except Exception as e:
        print(f"Error updating participant status: {e}")
        return False
    finally:
        conn.close()

def get_session_participants(session_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT p.*, u.full_name, u.email 
        FROM live_session_participants p
        JOIN users u ON p.student_username = u.username
        WHERE p.session_id = ?
    """, (session_id,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_session_participant(session_id, student_username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM live_session_participants 
        WHERE session_id = ? AND student_username = ?
    """, (session_id, student_username))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_student_invited_sessions(student_username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT s.*, u.full_name as mentor_name 
        FROM live_sessions s
        JOIN live_session_participants p ON s.id = p.session_id
        JOIN users u ON s.mentor_username = u.username
        WHERE p.student_username = ?
        ORDER BY s.session_date DESC, s.start_time DESC
    """, (student_username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_mentor_sessions(mentor_username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM live_sessions 
        WHERE mentor_username = ? 
        ORDER BY session_date DESC, start_time DESC
    """, (mentor_username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def save_live_session_message(session_id, sender_username, content):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("""
            INSERT INTO live_session_messages (session_id, sender_username, content)
            VALUES (?, ?, ?)
        """, (session_id, sender_username, content))
        conn.commit()
        return True
    except Exception as e:
        print(f"Error saving session message: {e}")
        return False
    finally:
        conn.close()

def get_live_session_messages(session_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT m.*, u.full_name as sender_name, u.role as sender_role 
        FROM live_session_messages m
        JOIN users u ON m.sender_username = u.username
        WHERE m.session_id = ?
        ORDER BY m.created_at ASC
    """, (session_id,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_live_sessions(filters: dict = None):
    """
    Fetch all live sessions with optional filters for Admin panel.
    Returns mentor display name, invited count, and joined count per session.
    """
    conn = get_connection()
    c = conn.cursor()

    query = """
        SELECT
            s.*,
            u.full_name AS mentor_name,
            (SELECT COUNT(*) FROM live_session_participants p WHERE p.session_id = s.id) AS invited_count,
            (SELECT COUNT(*) FROM live_session_participants p WHERE p.session_id = s.id AND p.invitation_status IN ('joined', 'left')) AS joined_count
        FROM live_sessions s
        JOIN users u ON s.mentor_username = u.username
    """
    where_clauses = []
    params = []

    if filters:
        if filters.get('status') and filters['status'] != 'all':
            where_clauses.append("s.status = ?")
            params.append(filters['status'])

        if filters.get('mentor') and filters['mentor'] != 'all':
            where_clauses.append("s.mentor_username = ?")
            params.append(filters['mentor'])

        if filters.get('date_range') == 'upcoming':
            where_clauses.append("s.session_date >= date('now', 'localtime')")
        elif filters.get('date_range') == 'past':
            where_clauses.append("s.session_date < date('now', 'localtime')")

        if filters.get('search'):
            sp = f"%{filters['search']}%"
            where_clauses.append("(s.title LIKE ? OR s.topic LIKE ? OR u.full_name LIKE ? OR s.mentor_username LIKE ?)")
            params.extend([sp, sp, sp, sp])

    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)

    query += " ORDER BY s.session_date DESC, s.start_time DESC"

    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_mentor_usernames():
    """Return all distinct mentor usernames that have ever created a live session, for filter dropdown."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT DISTINCT s.mentor_username, u.full_name
        FROM live_sessions s
        JOIN users u ON s.mentor_username = u.username
        ORDER BY u.full_name
    """)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

