from .core import get_connection

def get_all_mentors():
    """Return all active Mentor users joined with their profile data."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT u.username, u.full_name, u.email, u.created_at,
               COALESCE(p.name, u.full_name, u.username) AS name,
               COALESCE(p.skill, '') AS expertise,
               COALESCE(p.bio, '') AS bio,
               COALESCE(p.department, '') AS department,
               COALESCE(u.email, '') AS contact,
               4.8 AS rating,
               12 AS sessions_done
        FROM users u
        LEFT JOIN profiles p ON u.username = p.username
        WHERE TRIM(u.role) = 'Mentor'
          AND u.is_active = 1
        ORDER BY u.full_name
    """)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def find_mentor(skill):
    """Return active mentors matching a skill/expertise search."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT u.username, u.full_name, u.email, u.created_at,
               COALESCE(p.name, u.full_name, u.username) AS name,
               COALESCE(p.skill, '') AS expertise,
               COALESCE(p.bio, '') AS bio,
               COALESCE(p.department, '') AS department,
               COALESCE(u.email, '') AS contact,
               4.8 AS rating,
               12 AS sessions_done
        FROM users u
        LEFT JOIN profiles p ON u.username = p.username
        WHERE TRIM(u.role) = 'Mentor'
          AND u.is_active = 1
          AND p.skill LIKE ?
        ORDER BY u.full_name
        LIMIT 3
    """, (f"%{skill}%",))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def seed_mentors():
    """No-op seed function kept for backwards compatibility."""
    pass

# ── MENTOR REQUESTS HANDLING ──

def create_mentor_request(student_username, mentor_username, reason=""):
    """Create a new pending mentoring request from a student to a mentor."""
    conn = get_connection()
    c = conn.cursor()
    # Check for existing pending or accepted request first
    c.execute("""
        SELECT id, status FROM mentor_requests
        WHERE student_username = ? AND mentor_username = ? AND status IN ('pending', 'accepted')
    """, (student_username, mentor_username))
    existing = c.fetchone()
    if existing:
        conn.close()
        return {"id": existing["id"], "status": existing["status"], "created": False}

    c.execute("""
        INSERT INTO mentor_requests (student_username, mentor_username, reason, status)
        VALUES (?, ?, ?, 'pending')
    """, (student_username, mentor_username, reason))
    req_id = c.lastrowid
    conn.commit()
    conn.close()
    return {"id": req_id, "status": "pending", "created": True}

def get_student_mentor_requests(student_username):
    """Return all active mentor requests from a student, keyed by mentor_username."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT id, status, mentor_username FROM mentor_requests
        WHERE student_username = ? AND status IN ('pending', 'accepted')
        ORDER BY created_at DESC
    """, (student_username,))
    rows = c.fetchall()
    conn.close()
    return {r['mentor_username']: {'id': r['id'], 'status': r['status']} for r in rows}

def get_pending_mentor_requests(mentor_username):
    """Fetch all pending mentoring requests for a mentor."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT mr.*, u.full_name FROM mentor_requests mr
        JOIN users u ON mr.student_username = u.username
        WHERE mr.mentor_username = ? AND mr.status = 'pending'
        ORDER BY mr.created_at DESC
    """, (mentor_username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_mentor_accepted_requests(mentor_username):
    """Fetch all accepted mentoring requests for a mentor."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT mr.*, u.full_name FROM mentor_requests mr
        JOIN users u ON mr.student_username = u.username
        WHERE mr.mentor_username = ? AND mr.status = 'accepted'
        ORDER BY mr.updated_at DESC
    """, (mentor_username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def accept_mentor_request(request_id):
    """Accept a mentoring request."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        UPDATE mentor_requests SET status = 'accepted', updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (request_id,))
    conn.commit()
    conn.close()

def reject_mentor_request(request_id):
    """Reject a mentoring request."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        UPDATE mentor_requests SET status = 'rejected', updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (request_id,))
    conn.commit()
    conn.close()

def get_mentor_request_by_id(request_id):
    """Get a mentoring request by its ID."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM mentor_requests WHERE id = ?", (request_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None
