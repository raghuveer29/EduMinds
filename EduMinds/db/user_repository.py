import hmac
import secrets
import hashlib
from datetime import datetime, timedelta
from werkzeug.security import check_password_hash, generate_password_hash
from .core import get_connection, hash_password, legacy_hash_password

PROTECTED_SYSTEM_USERNAMES = ("SYSTEM_EMERGENCY",)
PROTECTED_SYSTEM_ROLES = ("system/emergency",)


def _is_protected_system_account(username, role=None):
    """Return True if username or role identifies a protected internal system account."""
    return (username in PROTECTED_SYSTEM_USERNAMES) or (role in PROTECTED_SYSTEM_ROLES)

def register_user(username, password, role="Student", full_name="", email=""):
    conn = get_connection()
    c = conn.cursor()
    try:
        role_raw = (role or "Student").strip()
        role_map = {
            "counselor": "Counselor",
            "mentor": "Mentor",
            "student": "Student",
        }
        role_clean = role_map.get(role_raw.lower(), role_raw.capitalize())

        if role_clean in ('Counselor', 'Mentor'):
            is_active = 0
            approval_status = 'pending'
        else:
            is_active = 1
            approval_status = 'approved'

        c.execute(
            "INSERT INTO users (username,password,role,full_name,email,is_active,approval_status) VALUES (?,?,?,?,?,?,?)",
            (username, hash_password(password), role_clean, full_name, email, is_active, approval_status)
        )
        c.execute("INSERT OR IGNORE INTO profiles (username,name) VALUES (?,?)", (username, full_name or username))
        
        if role_clean == 'Mentor':
            c.execute("INSERT OR IGNORE INTO mentor_profiles (username, expertise_areas, bio) VALUES (?, '', '')", (username,))
        elif role_clean == 'Counselor':
            c.execute("INSERT OR IGNORE INTO counselor_profiles (username, qualifications, bio) VALUES (?, '', '')", (username,))
            
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()

def verify_user(username, password):
    """
    Verifies user credentials and approval status.
    Password MUST be verified before checking approval/active status.

    Returns a tuple: (role_or_none, status_code)
      - status_code: "SUCCESS", "PENDING", "REJECTED", "DISABLED", "INVALID"
      - role_or_none: string role ONLY if status_code == "SUCCESS", else None.
    """
    if not username or not password:
        return (None, "INVALID")
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "SELECT password, role, is_active, COALESCE(approval_status, 'approved') AS approval_status FROM users WHERE username=?",
            (username,)
        )
        row = c.fetchone()
        if not row:
            return (None, "INVALID")

        stored_hash = row["password"] or ""
        role = row["role"]
        is_active = row["is_active"]
        approval_status = row["approval_status"]
        authenticated = False
        needs_upgrade = False

        # 1. First attempt Werkzeug password hash verification
        try:
            if check_password_hash(stored_hash, password):
                authenticated = True
        except Exception:
            authenticated = False

        # 2. If Werkzeug check failed, check legacy SHA-256 hash using constant-time comparison
        if not authenticated and stored_hash and len(stored_hash) == 64:
            legacy_hash = legacy_hash_password(password)
            if hmac.compare_digest(stored_hash, legacy_hash):
                authenticated = True
                needs_upgrade = True

        if not authenticated:
            return (None, "INVALID")

        # Password IS verified now. Now check status:
        status_clean = (approval_status or "").strip().lower()
        if status_clean == "pending":
            return (None, "PENDING")
        if status_clean == "rejected":
            return (None, "REJECTED")
        if not is_active:
            return (None, "DISABLED")

        if needs_upgrade:
            try:
                new_hash = generate_password_hash(password)
                c.execute("UPDATE users SET password=? WHERE username=?", (new_hash, username))
                conn.commit()
            except Exception:
                pass

        return (role, "SUCCESS")
    except Exception:
        return (None, "INVALID")
    finally:
        conn.close()

def get_user_approval_status(username):
    if not username:
        return None
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "SELECT role, is_active, COALESCE(approval_status, 'approved') AS approval_status FROM users WHERE username=?",
            (username,)
        )
        row = c.fetchone()
        if not row:
            return None
        return dict(row)
    except Exception:
        return None
    finally:
        conn.close()

def get_all_users(include_system=True):
    conn = get_connection()
    c = conn.cursor()
    query = (
        "SELECT id,username,full_name,role,email,is_active,"
        "COALESCE(approval_status, 'approved') AS approval_status,created_at "
        "FROM users"
    )
    params = ()
    if not include_system:
        user_placeholders = ",".join("?" for _ in PROTECTED_SYSTEM_USERNAMES)
        role_placeholders = ",".join("?" for _ in PROTECTED_SYSTEM_ROLES)
        query += (
            f" WHERE username NOT IN ({user_placeholders})"
            f" AND COALESCE(role, '') NOT IN ({role_placeholders})"
        )
        params = PROTECTED_SYSTEM_USERNAMES + PROTECTED_SYSTEM_ROLES
    query += " ORDER BY role,username"
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def approve_user(username):
    if not username:
        return False
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT role FROM users WHERE username=?", (username,))
        row = c.fetchone()
        if not row or row["role"] not in ('Counselor', 'Mentor'):
            return False

        c.execute(
            "UPDATE users SET approval_status = 'approved', is_active = 1 WHERE username=?",
            (username,)
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()

def reject_user(username):
    if not username:
        return False
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT role FROM users WHERE username=?", (username,))
        row = c.fetchone()
        if not row or row["role"] not in ('Counselor', 'Mentor'):
            return False

        c.execute(
            "UPDATE users SET approval_status = 'rejected', is_active = 0 WHERE username=?",
            (username,)
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()

def toggle_user_active(username):
    if not username or username in PROTECTED_SYSTEM_USERNAMES:
        return False
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT username, role FROM users WHERE username=?", (username,))
        row = c.fetchone()
        if not row or _is_protected_system_account(row["username"], row["role"]):
            return False

        c.execute("UPDATE users SET is_active = 1 - is_active WHERE username=?", (username,))
        conn.commit()
        return c.rowcount > 0
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()

def delete_user(username):
    if not username or username in PROTECTED_SYSTEM_USERNAMES:
        return False
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT username, role FROM users WHERE username=?", (username,))
        row = c.fetchone()
        if (
            not row
            or _is_protected_system_account(row["username"], row["role"])
            or row["role"] in ('Admin', 'Counselor', 'Mentor')
        ):
            return False
        
        c.execute("DELETE FROM profiles WHERE username=?", (username,))
        c.execute("DELETE FROM users WHERE username=?", (username,))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()

def get_dashboard_counts(conn):
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE LOWER(role) LIKE '%student%'")
    students = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM users WHERE LOWER(role) LIKE '%counselor%'")
    counselors = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM ai_chats")
    ai_chats = cursor.fetchone()[0]
    return total_users, students, counselors, ai_chats

def get_admin_stats():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users"); total_users = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE LOWER(role) LIKE '%student%'"); students = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE LOWER(role) LIKE '%counselor%'"); counselors = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE TRIM(role) = 'Mentor'"); mentors = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM ai_chats"); chats = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM mood_logs"); moods = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM counselor_requests WHERE status='accepted'"); sessions = c.fetchone()[0]
    c.execute("SELECT AVG(mood) FROM mood_logs"); avg_mood = c.fetchone()[0] or 5

    # ── Real Risk Distribution ──────────────────────────────────────────
    # Bucket each Student by their average mood over the last 14 days.
    # LOW  = avg mood >= 7   |  MEDIUM = avg 4-6.99  |  HIGH = avg < 4
    # Students with no mood logs are counted in MEDIUM (unknown / disengaged).
    c.execute("SELECT username FROM users WHERE TRIM(role) = 'Student' AND is_active = 1")
    student_rows = c.fetchall()
    risk_low = 0; risk_medium = 0; risk_high = 0
    for row in student_rows:
        uname = row[0]
        c.execute(
            "SELECT AVG(mood) FROM mood_logs WHERE username = ? AND "
            "timestamp >= datetime('now', '-14 days')",
            (uname,)
        )
        avg = c.fetchone()[0]
        if avg is None:
            risk_medium += 1          # no logs = disengaged → medium
        elif avg >= 7:
            risk_low += 1
        elif avg >= 4:
            risk_medium += 1
        else:
            risk_high += 1

    # ── Real Recent Activity ─────────────────────────────────────────────
    # Pull the 8 most-recent timestamped events across 3 tables.
    activity_rows = []

    # New user registrations
    c.execute("""
        SELECT 'user' AS etype, full_name, role, created_at
        FROM users
        WHERE TRIM(role) != 'Admin'
        ORDER BY created_at DESC LIMIT 4
    """)
    for r in c.fetchall():
        activity_rows.append({
            "type": "request",
            "description": f"{r[1] or r[0]} registered as {r[2]}",
            "timestamp": r[3],
        })

    # Appointment bookings
    c.execute("""
        SELECT a.created_at, s.full_name AS sname, p.full_name AS pname, a.provider_type
        FROM appointments a
        JOIN users s ON a.student_username = s.username
        JOIN users p ON a.provider_username = p.username
        ORDER BY a.created_at DESC LIMIT 4
    """)
    for r in c.fetchall():
        activity_rows.append({
            "type": "request",
            "description": f"Appointment booked: {r[1]} → {r[2]} ({r[3]})",
            "timestamp": r[0],
        })

    # Live sessions created
    c.execute("""
        SELECT ls.created_at, u.full_name, ls.title
        FROM live_sessions ls
        JOIN users u ON ls.mentor_username = u.username
        ORDER BY ls.created_at DESC LIMIT 4
    """)
    for r in c.fetchall():
        activity_rows.append({
            "type": "chat",
            "description": f"Live session created: \"{r[2]}\" by {r[1]}",
            "timestamp": r[0],
        })

    # AI chat activity (most recent unique users)
    c.execute("""
        SELECT MAX(timestamp) AS ts, username
        FROM ai_chats
        GROUP BY username
        ORDER BY ts DESC LIMIT 4
    """)
    for r in c.fetchall():
        activity_rows.append({
            "type": "chat",
            "description": f"AI Counselor session: {r[1]}",
            "timestamp": r[0],
        })

    # Sort all combined events by timestamp, newest first, keep top 8
    activity_rows.sort(key=lambda x: x["timestamp"] or "", reverse=True)
    recent_activity = activity_rows[:8]

    conn.close()
    return {
        "total_users":     total_users,
        "students":        students,
        "counselors":      counselors,
        "total_mentors":   mentors,
        "ai_chats":        chats,
        "mood_logs":       moods,
        "sessions":        sessions,
        "avg_mood":        round(avg_mood, 1),
        "risk_low":        risk_low,
        "risk_medium":     risk_medium,
        "risk_high":       risk_high,
        "recent_activity": recent_activity,
    }

def clean_role_data():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET role = TRIM(role)")
    conn.commit()
    conn.close()

def get_all_counselors():
    """Return all active Counselor users joined with their profile data."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT u.username, u.full_name, u.email, u.created_at,
               COALESCE(p.name, u.full_name, u.username) AS display_name,
               COALESCE(p.skill, '') AS specialization,
               COALESCE(p.bio, '') AS bio,
               COALESCE(p.department, '') AS department
        FROM users u
        LEFT JOIN profiles p ON u.username = p.username
        WHERE TRIM(u.role) = 'Counselor'
          AND u.is_active = 1
        ORDER BY u.full_name
    """)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def is_emergency_responder(username: str) -> bool:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT role FROM users WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    if row and row['role'] == 'EmergencyCounselor':
        return True
    return False

def get_user_by_email(email: str):
    """Find active user account by email address (case-insensitive)."""
    if not email or not email.strip():
        return None
    email_clean = email.strip().lower()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "SELECT username, email, role, is_active FROM users WHERE LOWER(email) = ? AND is_active = 1",
            (email_clean,)
        )
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def verify_user_for_reset(username: str, email: str):
    """
    Verifies user account for password reset.
    Returns tuple: (status_code, user_dict_or_error_msg)
    """
    if not username or not username.strip():
        return ("USER_NOT_FOUND", "Username is required.")
    if not email or not email.strip():
        return ("EMAIL_MISMATCH", "Email address is required.")

    username_clean = username.strip()
    email_clean = email.strip().lower()

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "SELECT username, email, role, is_active FROM users WHERE username = ?",
            (username_clean,)
        )
        row = c.fetchone()
        if not row:
            return ("USER_NOT_FOUND", "Username not found.")

        user_dict = dict(row)
        user_email = (user_dict.get("email") or "").strip().lower()

        if user_email != email_clean:
            return ("EMAIL_MISMATCH", "Username and email do not match.")

        if not user_dict.get("is_active"):
            return ("ACCOUNT_INACTIVE", "Account is inactive. Please contact support.")

        return ("OK", user_dict)
    finally:
        conn.close()


def create_password_reset(username: str) -> str:
    """
    Invalidates existing unused reset tokens for username, generates a new raw_token,
    stores token_hash and expiration (15 mins) in database, and returns the raw_token.
    """
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = (datetime.utcnow() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("UPDATE password_resets SET used = 1 WHERE username = ? AND used = 0", (username,))
        c.execute(
            "INSERT INTO password_resets (username, token_hash, expires_at, used) VALUES (?, ?, ?, 0)",
            (username, token_hash, expires_at)
        )
        conn.commit()
        return raw_token
    finally:
        conn.close()

def verify_password_reset_token(raw_token: str):
    """
    Verifies raw_token by checking SHA-256 hash in password_resets table.
    Returns username if token is valid, unexpired, and unused; otherwise None.
    """
    if not raw_token or not raw_token.strip():
        return None
    token_hash = hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()
    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "SELECT username, expires_at, used FROM password_resets WHERE token_hash = ?",
            (token_hash,)
        )
        row = c.fetchone()
        if not row:
            return None
        if row["used"] == 1:
            return None
        if row["expires_at"] < now_str:
            return None
        return row["username"]
    finally:
        conn.close()

def reset_user_password(raw_token: str, new_password: str) -> bool:
    """
    Verifies token, updates password for the user using existing Werkzeug hashing,
    and marks all reset tokens for that user as used.
    """
    username = verify_password_reset_token(raw_token)
    if not username:
        return False

    new_hash = generate_password_hash(new_password)

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("UPDATE users SET password = ? WHERE username = ?", (new_hash, username))
        c.execute("UPDATE password_resets SET used = 1 WHERE username = ?", (username,))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()


# ============================================================
# STAGE 2 — EMAIL OTP PASSWORD RESET REPOSITORY FUNCTIONS
# ============================================================

def create_password_reset_otp(username: str, email: str):
    """
    Checks 60s resend cooldown, invalidates prior unused OTPs, generates a 6-digit CSPRNG OTP
    and a reset_session_token, stores OTP SHA-256 hash in DB with 5-minute TTL, and returns (status, otp_code, session_token).
    """
    conn = get_connection()
    c = conn.cursor()
    try:
        # Check resend cooldown (60 seconds)
        c.execute(
            "SELECT created_at FROM password_reset_otps WHERE username = ? ORDER BY id DESC LIMIT 1",
            (username,)
        )
        row = c.fetchone()
        if row and row["created_at"]:
            try:
                created_dt = datetime.strptime(str(row["created_at"]).split(".")[0], "%Y-%m-%d %H:%M:%S")
                if (datetime.utcnow() - created_dt).total_seconds() < 60:
                    return ("COOLDOWN", None, None)
            except Exception:
                pass

        # Invalidate previous unused OTPs for this account
        c.execute("UPDATE password_reset_otps SET used = 1 WHERE username = ? AND used = 0", (username,))

        # Generate 6-digit CSPRNG OTP
        otp_code = f"{secrets.randbelow(1000000):06d}"
        otp_hash = hashlib.sha256(otp_code.encode("utf-8")).hexdigest()
        reset_session_token = secrets.token_urlsafe(32)
        expires_at = (datetime.utcnow() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")

        c.execute(
            """INSERT INTO password_reset_otps 
               (username, email, otp_hash, reset_session_token, expires_at, attempts, used)
               VALUES (?, ?, ?, ?, ?, 0, 0)""",
            (username, email, otp_hash, reset_session_token, expires_at)
        )
        conn.commit()
        return ("OK", otp_code, reset_session_token)
    finally:
        conn.close()


def verify_password_reset_otp(reset_session_token: str, submitted_otp: str):
    """
    Verifies submitted 6-digit OTP against reset_session_token.
    Enforces 5-minute expiry and max 5 attempts limit.
    Returns (status, message_or_username).
    """
    if not reset_session_token or not submitted_otp:
        return ("INVALID", "Invalid or missing parameters.")

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            """SELECT id, username, otp_hash, expires_at, attempts, used 
               FROM password_reset_otps 
               WHERE reset_session_token = ? AND used = 0 
               ORDER BY id DESC LIMIT 1""",
            (reset_session_token,)
        )
        row = c.fetchone()
        if not row:
            return ("INVALID", "Invalid or expired session. Please request a new OTP.")

        if row["attempts"] >= 5:
            return ("LOCKED", "Too many incorrect attempts. This OTP has been locked. Please request a new one.")

        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        if row["expires_at"] < now_str:
            return ("EXPIRED", "This OTP has expired (valid for 5 minutes). Please request a new one.")

        submitted_hash = hashlib.sha256(submitted_otp.strip().encode("utf-8")).hexdigest()
        if submitted_hash == row["otp_hash"]:
            return ("SUCCESS", row["username"])
        else:
            new_attempts = row["attempts"] + 1
            c.execute("UPDATE password_reset_otps SET attempts = ? WHERE id = ?", (new_attempts, row["id"]))
            conn.commit()
            if new_attempts >= 5:
                return ("LOCKED", "Too many incorrect attempts. This OTP has been locked. Please request a new one.")
            remaining = 5 - new_attempts
            return ("INCORRECT", f"Invalid OTP code. {remaining} attempt(s) remaining.")
    finally:
        conn.close()


def reset_password_with_otp_session(reset_session_token: str, new_password: str) -> bool:
    """
    Verifies reset_session_token, updates password using Werkzeug hashing, and marks OTP as used.
    """
    if not reset_session_token or not new_password:
        return False

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            """SELECT id, username, expires_at, attempts, used 
               FROM password_reset_otps 
               WHERE reset_session_token = ? AND used = 0 
               ORDER BY id DESC LIMIT 1""",
            (reset_session_token,)
        )
        row = c.fetchone()
        if not row or row["attempts"] >= 5:
            return False

        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        if row["expires_at"] < now_str:
            return False

        username = row["username"]
        new_hash = generate_password_hash(new_password)

        c.execute("UPDATE users SET password = ? WHERE username = ?", (new_hash, username))
        c.execute("UPDATE password_reset_otps SET used = 1 WHERE username = ?", (username,))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()


# ============================================================
# STAGE 3 — LOGIN PROTECTION REPOSITORY FUNCTIONS
# ============================================================

def check_login_lockout(username: str, ip_address: str) -> bool:
    """
    Checks if username + IP address is currently locked out.
    Locks out if 5 or more failed attempts (success = 0) occurred in the last 15 minutes.
    """
    if not username:
        return False

    conn = get_connection()
    c = conn.cursor()
    try:
        fifteen_mins_ago = (datetime.utcnow() - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        c.execute(
            """SELECT COUNT(*) FROM login_attempts 
               WHERE username = ? AND ip_address = ? AND success = 0 AND attempted_at >= ?""",
            (username.strip(), ip_address or "", fifteen_mins_ago)
        )
        count = c.fetchone()[0]
        return count >= 5
    finally:
        conn.close()


def record_login_attempt(username: str, ip_address: str, success: bool):
    """
    Records a login attempt (success = 1 or 0).
    """
    if not username:
        return

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "INSERT INTO login_attempts (username, ip_address, success) VALUES (?, ?, ?)",
            (username.strip(), ip_address or "", 1 if success else 0)
        )
        conn.commit()
    finally:
        conn.close()


def clear_failed_login_attempts(username: str, ip_address: str):
    """
    Clears failed login attempts for username + IP address upon successful authentication.
    """
    if not username:
        return

    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "DELETE FROM login_attempts WHERE username = ? AND ip_address = ?",
            (username.strip(), ip_address or "")
        )
        conn.commit()
    finally:
        conn.close()



