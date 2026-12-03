"""
EduMinds AI - Chat Repository
Handles raw SQLite operations for conversations and messages.
"""
from .core import get_connection

def get_or_create_conversation(student_username: str, provider_username: str, provider_type: str, appointment_id: int = None, is_anonymous: int = 0, save_preference: str = 'saved', anonymous_id: str = None) -> int:
    conn = get_connection()
    c = conn.cursor()
    
    if provider_type == 'Emergency' or provider_username == 'SYSTEM_EMERGENCY':
        c.execute("""
            INSERT INTO conversations (student_username, provider_username, provider_type, appointment_id, is_anonymous, save_preference, anonymous_id)
            VALUES (?, 'SYSTEM_EMERGENCY', 'Emergency', NULL, ?, ?, ?)
        """, (student_username, is_anonymous, save_preference, anonymous_id))
        conv_id = c.lastrowid
        conn.commit()
        conn.close()
        return conv_id

    if appointment_id:
        c.execute("""
            SELECT id FROM conversations
            WHERE appointment_id = ?
        """, (appointment_id,))
    else:
        # Legacy fallback
        c.execute("""
            SELECT id FROM conversations
            WHERE student_username = ? AND provider_username = ? AND provider_type = ? AND appointment_id IS NULL
        """, (student_username, provider_username, provider_type))
        
    row = c.fetchone()
    if row:
        conv_id = row['id']
        if appointment_id:
            c.execute("""
                UPDATE conversations
                SET student_username = ?,
                    provider_username = ?,
                    provider_type = ?,
                    is_anonymous = ?,
                    save_preference = ?,
                    anonymous_id = COALESCE(?, anonymous_id)
                WHERE id = ?
            """, (student_username, provider_username, provider_type, is_anonymous, save_preference, anonymous_id, conv_id))
    else:
        c.execute("""
            INSERT INTO conversations (student_username, provider_username, provider_type, appointment_id, is_anonymous, save_preference, anonymous_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (student_username, provider_username, provider_type, appointment_id, is_anonymous, save_preference, anonymous_id))
        conv_id = c.lastrowid
    conn.commit()
    conn.close()
    return conv_id

def get_conversation_by_id(conversation_id: int) -> dict:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_conversation_by_appointment_id(appointment_id: int) -> dict:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM conversations WHERE appointment_id = ?", (appointment_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_conversations_for_user(username: str) -> list:
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT c.*,
               u1.full_name as student_name,
               COALESCE(u2.full_name, c.provider_username) as provider_name
        FROM conversations c
        JOIN users u1 ON c.student_username = u1.username
        LEFT JOIN users u2 ON c.provider_username = u2.username
        WHERE c.student_username = ? OR c.provider_username = ?
        ORDER BY c.last_message_at DESC
    """, (username, username))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_message_by_id(message_id: int) -> dict:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM messages WHERE id = ?", (message_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def save_message(conversation_id: int, sender_username: str, content: str, message_type: str = 'text') -> int:
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO messages (conversation_id, sender_username, content, message_type, status)
        VALUES (?, ?, ?, ?, 'sent')
    """, (conversation_id, sender_username, content, message_type))
    msg_id = c.lastrowid
    
    # Update conversation last_message_at
    c.execute("""
        UPDATE conversations SET last_message_at = CURRENT_TIMESTAMP WHERE id = ?
    """, (conversation_id,))
    conn.commit()
    conn.close()
    return msg_id

def get_messages(conversation_id: int, limit: int = 50, offset: int = 0) -> list:
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT m.*, COALESCE(u.full_name, m.sender_username) as sender_name 
        FROM messages m
        LEFT JOIN users u ON m.sender_username = u.username
        WHERE conversation_id = ?
        ORDER BY m.created_at DESC
        LIMIT ? OFFSET ?
    """, (conversation_id, limit, offset))
    rows = c.fetchall()
    conn.close()
    # Reverse so oldest is first when displayed
    return [dict(r) for r in reversed(rows)]

def mark_messages_read(conversation_id: int, recipient_username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        UPDATE messages 
        SET status = 'read'
        WHERE conversation_id = ? AND sender_username != ? AND status != 'read'
    """, (conversation_id, recipient_username))
    conn.commit()
    conn.close()

def save_attachment(message_id: int, file_name: str, file_path: str, file_size: int, mime_type: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO message_attachments (message_id, file_name, file_path, file_size, mime_type)
        VALUES (?, ?, ?, ?, ?)
    """, (message_id, file_name, file_path, file_size, mime_type))
    conn.commit()
    conn.close()

def get_attachment(message_id: int) -> dict:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM message_attachments WHERE message_id = ?", (message_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

# Presence methods
def update_user_presence(username: str, status: str, socket_id: str = None):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO user_presence (username, status, socket_id, last_seen)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(username) DO UPDATE SET
            status = excluded.status,
            socket_id = excluded.socket_id,
            last_seen = CURRENT_TIMESTAMP
    """, (username, status, socket_id))
    conn.commit()
    conn.close()

def get_user_presence(username: str) -> dict:
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM user_presence WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

# =====================================================================
# LEGACY PHASE 1 COMPATIBILITY WRAPPERS
# Restoring the functions required by database_manager.py for AI/Legacy features
# =====================================================================

def save_ai_chat(username: str, role: str, message: str, chat_type: str = 'counselor', save_history: bool = True, session_id: str = None):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO ai_chats (username, role, message, chat_type, save_history, session_id)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (username, role, message, chat_type, 1 if save_history else 0, session_id))
    conn.commit()
    conn.close()

def get_ai_chat_history(username: str, chat_type: str = 'counselor', limit: int = 50):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT role, message, timestamp FROM ai_chats
        WHERE username = ? AND chat_type = ? AND save_history = 1
        ORDER BY timestamp DESC, id DESC LIMIT ?
    """, (username, chat_type, limit))
    rows = c.fetchall()
    conn.close()
    return list(reversed([{"role": r["role"], "message": r["message"], "timestamp": r["timestamp"]} for r in rows]))

def clear_ai_chat_history(username: str, chat_type: str = 'counselor'):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        DELETE FROM ai_chats WHERE username = ? AND chat_type = ?
    """, (username, chat_type))
    conn.commit()
    conn.close()

def get_ai_tutor_sessions(username: str):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT 
            substr(timestamp, 1, 10) as date,
            session_id,
            count(*) as message_count,
            min(timestamp) as first_timestamp
        FROM ai_chats 
        WHERE username = ? AND chat_type = 'tutor' AND save_history = 1 AND session_id IS NOT NULL
        GROUP BY date, session_id
        ORDER BY date DESC, first_timestamp DESC
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [{"date": r["date"], "session_id": r["session_id"], "message_count": r["message_count"], "first_timestamp": r["first_timestamp"]} for r in rows]

def get_ai_chat_by_session(username: str, session_id: str, chat_type: str = 'tutor'):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT role, message, timestamp 
        FROM ai_chats 
        WHERE username = ? AND chat_type = ? AND session_id = ? AND save_history = 1
        ORDER BY timestamp ASC, id ASC
    """, (username, chat_type, session_id))
    rows = c.fetchall()
    conn.close()
    return [{"role": r["role"], "message": r["message"], "timestamp": r["timestamp"]} for r in rows]

def send_human_chat(request_id: int, sender: str, message: str):
    from config import encrypt_message
    encrypted_msg = encrypt_message(message)
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO human_chats (request_id, sender, message)
        VALUES (?, ?, ?)
    """, (request_id, sender, encrypted_msg))
    conn.commit()
    conn.close()

def get_human_chat(request_id: int, limit: int = 200):
    from config import decrypt_message
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM human_chats WHERE request_id = ? ORDER BY timestamp DESC LIMIT ?
    """, (request_id, limit))
    rows = c.fetchall()
    conn.close()
    decrypted_rows = []
    for r in reversed(rows):
        d = dict(r)
        if 'message' in d and d['message']:
            d['message'] = decrypt_message(d['message'])
        decrypted_rows.append(d)
    return decrypted_rows

# =====================================================================
# EMERGENCY RESPONDER SYSTEM
# =====================================================================

def assign_emergency_responder(conversation_id: int, responder_username: str) -> bool:
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        UPDATE conversations
        SET emergency_responder_username = ?
        WHERE id = ? AND provider_username = 'SYSTEM_EMERGENCY' AND provider_type = 'Emergency' AND emergency_responder_username IS NULL
    """, (responder_username, conversation_id))
    success = c.rowcount > 0
    conn.commit()
    conn.close()
    return success

def accept_emergency_session_with_message(conversation_id: int, responder_username: str, encrypted_content: str) -> dict:
    """Atomically assign responder and persist a single SYSTEM_EMERGENCY confirmation message."""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("""
            UPDATE conversations
            SET emergency_responder_username = ?
            WHERE id = ?
              AND provider_username = 'SYSTEM_EMERGENCY'
              AND provider_type = 'Emergency'
              AND emergency_responder_username IS NULL
              AND COALESCE(session_ended, 0) != 1
        """, (responder_username, conversation_id))
        if c.rowcount == 0:
            conn.rollback()
            return {"accepted": False, "message_id": None, "student_username": None}

        c.execute("SELECT student_username FROM conversations WHERE id = ?", (conversation_id,))
        conv_row = c.fetchone()
        student_username = conv_row["student_username"] if conv_row else None

        c.execute("""
            SELECT id FROM messages
            WHERE conversation_id = ?
              AND sender_username = 'SYSTEM_EMERGENCY'
              AND message_type = 'system'
            LIMIT 1
        """, (conversation_id,))
        existing_sys = c.fetchone()

        msg_id = None
        if not existing_sys:
            c.execute("""
                INSERT INTO messages (conversation_id, sender_username, content, message_type, status)
                VALUES (?, 'SYSTEM_EMERGENCY', ?, 'system', 'sent')
            """, (conversation_id, encrypted_content))
            msg_id = c.lastrowid
            c.execute("""
                UPDATE conversations SET last_message_at = CURRENT_TIMESTAMP WHERE id = ?
            """, (conversation_id,))

        conn.commit()
        return {"accepted": True, "message_id": msg_id, "student_username": student_username}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_waiting_emergency_conversations() -> list:
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT c.*, COALESCE(u.full_name, c.student_username) as student_name
        FROM conversations c
        LEFT JOIN users u ON c.student_username = u.username
        WHERE c.provider_username = 'SYSTEM_EMERGENCY' 
          AND c.provider_type = 'Emergency' 
          AND c.emergency_responder_username IS NULL
          AND c.session_ended = 0
        ORDER BY c.created_at ASC
    """)
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_active_emergency_conversations(responder_username: str) -> list:
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT c.*, COALESCE(u.full_name, c.student_username) as student_name
        FROM conversations c
        LEFT JOIN users u ON c.student_username = u.username
        WHERE c.provider_username = 'SYSTEM_EMERGENCY' 
          AND c.provider_type = 'Emergency' 
          AND c.emergency_responder_username = ?
          AND c.session_ended = 0
        ORDER BY c.last_message_at DESC
    """, (responder_username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

