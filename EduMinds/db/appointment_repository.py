"""
EduMinds AI – Appointment Repository
Handles all database operations for human mentoring and counseling appointments.
"""
from db.core import get_connection

def get_providers(provider_type: str):
    """Fetch all providers of a specific type ('mentor' or 'counselor')."""
    conn = get_connection()
    c = conn.cursor()
    table = "mentor_profiles" if provider_type == "mentor" else "counselor_profiles"
    query = f"""
        SELECT u.username, u.full_name, u.email, p.*
        FROM users u
        JOIN {table} p ON u.username = p.username
        WHERE u.role = ? AND u.is_active = 1
        GROUP BY u.username
    """
    role_name = "Mentor" if provider_type == "mentor" else "Counselor"
    c.execute(query, (role_name,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_provider_profile(username: str, provider_type: str):
    conn = get_connection()
    c = conn.cursor()
    table = "mentor_profiles" if provider_type == "mentor" else "counselor_profiles"
    query = f"""
        SELECT u.username, u.full_name, u.email, p.*
        FROM users u
        JOIN {table} p ON u.username = p.username
        WHERE u.username = ?
    """
    c.execute(query, (username,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_provider_availability(username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM provider_availability
        WHERE provider_username = ? AND is_active = 1
        ORDER BY day_of_week, start_time
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def set_provider_availability(username: str, slots: list):
    """Slots should be dicts: {'day_of_week': int, 'start_time': str, 'end_time': str}"""
    conn = get_connection()
    c = conn.cursor()
    # First clear existing availability
    c.execute("DELETE FROM provider_availability WHERE provider_username = ?", (username,))
    for slot in slots:
        c.execute("""
            INSERT INTO provider_availability (provider_username, day_of_week, start_time, end_time)
            VALUES (?, ?, ?, ?)
        """, (username, slot['day_of_week'], slot['start_time'], slot['end_time']))
    conn.commit()
    conn.close()

def book_appointment(student_username, provider_username, provider_type, appointment_date, start_time, end_time, save_preference='saved', is_anonymous=0):
    import sqlite3
    conn = get_connection()
    c = conn.cursor()
    try:
        # Enforce EXCLUSIVE lock to serialize concurrent requests
        c.execute("BEGIN EXCLUSIVE")
        
        # Range-overlap check: existing.start_time < requested.end_time AND existing.end_time > requested.start_time
        # Active blocking statuses: pending, accepted (status NOT IN ('cancelled', 'rejected'))
        c.execute("""
            SELECT id FROM appointments
            WHERE provider_username = ? AND appointment_date = ? 
              AND status NOT IN ('cancelled', 'rejected')
              AND start_time < ? AND end_time > ?
        """, (provider_username, appointment_date, end_time, start_time))
        
        if c.fetchone() is not None:
            conn.rollback()
            raise ValueError("This slot has already been booked. Please select another time.")
            
        c.execute("""
            INSERT INTO appointments 
            (student_username, provider_username, provider_type, appointment_date, start_time, end_time, status, save_preference, is_anonymous)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)
        """, (student_username, provider_username, provider_type, appointment_date, start_time, end_time, save_preference, is_anonymous))
        appt_id = c.lastrowid
        conn.commit()
        return appt_id
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ValueError("This slot has already been booked. Please select another time.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def update_appointment_status(appointment_id: int, status: str, meeting_link: str = "", internal_notes: str = ""):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        UPDATE appointments 
        SET status = ?, meeting_link = COALESCE(?, meeting_link), internal_notes = COALESCE(?, internal_notes)
        WHERE id = ?
    """, (status, meeting_link or None, internal_notes or None, appointment_id))
    conn.commit()
    conn.close()

def update_extended_end_time(appointment_id: int, extended_end_time: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        UPDATE appointments 
        SET extended_end_time = ?
        WHERE id = ?
    """, (extended_end_time, appointment_id))
    conn.commit()
    conn.close()

def get_next_blocking_appointment_start(provider_username: str, appointment_date: str, current_start_time: str, current_appt_id: int):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT start_time FROM appointments
        WHERE provider_username = ? 
          AND appointment_date = ? 
          AND status IN ('pending', 'accepted')
          AND start_time >= ? 
          AND id != ?
        ORDER BY start_time ASC
        LIMIT 1
    """, (provider_username, appointment_date, current_start_time, current_appt_id))
    row = c.fetchone()
    conn.close()
    return row['start_time'] if row else None

def get_appointments_for_student(username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT a.*, u.full_name as provider_name
        FROM appointments a
        JOIN users u ON a.provider_username = u.username
        WHERE a.student_username = ?
        ORDER BY a.appointment_date DESC, a.start_time DESC
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_appointments_for_provider(username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT a.*, u.full_name as student_name
        FROM appointments a
        JOIN users u ON a.student_username = u.username
        WHERE a.provider_username = ?
        ORDER BY a.appointment_date ASC, a.start_time ASC
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_appointment_by_id(appointment_id: int):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_appointments_for_provider_by_date(username: str, date: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM appointments 
        WHERE provider_username = ? AND appointment_date = ? AND status != 'rejected' AND status != 'cancelled'
    """, (username, date))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def add_feedback(appointment_id: int, rating: int, comments: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO appointment_feedback (appointment_id, rating, comments)
        VALUES (?, ?, ?)
    """, (appointment_id, rating, comments))
    conn.commit()
    conn.close()


def get_all_appointments(filters: dict = None):
    """
    Fetch all appointments with optional filters for Admin panel.
    Returns student name, provider name, and feedback rating/comments where available.
    """
    conn = get_connection()
    c = conn.cursor()
    
    query = """
        SELECT a.*, 
               s.full_name AS student_name, 
               p.full_name AS provider_name,
               f.rating AS feedback_rating,
               f.comments AS feedback_comments
        FROM appointments a
        JOIN users s ON a.student_username = s.username
        JOIN users p ON a.provider_username = p.username
        LEFT JOIN appointment_feedback f ON a.id = f.appointment_id
    """
    where_clauses = []
    params = []
    
    if filters:
        if filters.get('provider_type') and filters.get('provider_type') != 'all':
            where_clauses.append("a.provider_type = ?")
            params.append(filters['provider_type'])
            
        if filters.get('status') and filters.get('status') != 'all':
            where_clauses.append("a.status = ?")
            params.append(filters['status'])
            
        if filters.get('date_range') == 'upcoming':
            # Today or future
            where_clauses.append("a.appointment_date >= date('now', 'localtime')")
        elif filters.get('date_range') == 'past':
            # Strictly past
            where_clauses.append("a.appointment_date < date('now', 'localtime')")
            
        if filters.get('search'):
            search_pattern = f"%{filters['search']}%"
            where_clauses.append("(s.full_name LIKE ? OR s.username LIKE ? OR p.full_name LIKE ? OR p.username LIKE ?)")
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern])
            
    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)
        
    query += " ORDER BY a.appointment_date DESC, a.start_time DESC"
    
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]
