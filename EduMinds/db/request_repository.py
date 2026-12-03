from .core import get_connection

def create_counselor_request(student_username, reason="", is_anonymous=False, ai_summary="", ai_support_level=""):
    """Legacy: creates a generic request to any available counselor."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT id FROM counselor_requests
                 WHERE student_username=? AND status IN ('pending','accepted')""",
              (student_username,))
    existing = c.fetchone()
    if existing:
        conn.close()
        return existing["id"]
    c.execute("""INSERT INTO counselor_requests (student_username,reason,is_anonymous,status,ai_summary,ai_support_level)
                 VALUES (?,?,?,'pending',?,?)""", (student_username, reason, 1 if is_anonymous else 0, ai_summary, ai_support_level))
    req_id = c.lastrowid
    conn.commit()
    conn.close()
    return req_id

def create_counselor_request_to(student_username, counselor_username, reason="", is_anonymous=False, ai_summary="", ai_support_level=""):
    """Create a request to a specific counselor; prevents duplicate pending/accepted requests."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT id, status FROM counselor_requests
                 WHERE student_username=? AND counselor_username=?
                   AND status IN ('pending','accepted')""",
              (student_username, counselor_username))
    existing = c.fetchone()
    if existing:
        conn.close()
        return {"id": existing["id"], "status": existing["status"], "created": False}
    c.execute("""INSERT INTO counselor_requests
                    (student_username, counselor_username, reason, is_anonymous, status, ai_summary, ai_support_level)
                 VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
              (student_username, counselor_username, reason, 1 if is_anonymous else 0, ai_summary, ai_support_level))
    req_id = c.lastrowid
    conn.commit()
    conn.close()
    return {"id": req_id, "status": "pending", "created": True}

def get_pending_requests():
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT cr.*, u.full_name FROM counselor_requests cr
                 JOIN users u ON cr.student_username=u.username
                 WHERE cr.status='pending' ORDER BY cr.created_at DESC""")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_counselor_requests(counselor_username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT cr.*, u.full_name FROM counselor_requests cr
                 JOIN users u ON cr.student_username=u.username
                 WHERE cr.counselor_username=? AND cr.status='accepted'
                 ORDER BY cr.updated_at DESC""", (counselor_username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def accept_request(request_id, counselor_username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""UPDATE counselor_requests SET status='accepted', counselor_username=?, updated_at=CURRENT_TIMESTAMP
                 WHERE id=?""", (counselor_username, request_id))
    conn.commit()
    conn.close()

def reject_request(request_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE counselor_requests SET status='rejected', updated_at=CURRENT_TIMESTAMP WHERE id=?",
              (request_id,))
    conn.commit()
    conn.close()

def get_student_request_status(student_username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT id, status, counselor_username FROM counselor_requests
                 WHERE student_username=? ORDER BY created_at DESC LIMIT 1""", (student_username,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_student_requests_all(student_username):
    """Return all (active) requests from this student, keyed by counselor_username for fast lookup."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT id, status, counselor_username FROM counselor_requests
                 WHERE student_username=? AND status IN ('pending','accepted')
                 ORDER BY created_at DESC""", (student_username,))
    rows = c.fetchall()
    conn.close()
    # Build a dict: counselor_username -> {id, status}
    return {r['counselor_username']: {'id': r['id'], 'status': r['status']} for r in rows if r['counselor_username']}

def get_request_by_id(request_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM counselor_requests WHERE id=?", (request_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None
