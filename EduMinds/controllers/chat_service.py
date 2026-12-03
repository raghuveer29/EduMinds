"""
EduMinds AI - Chat Service
Handles business logic and authorization for real-time messaging.
"""
import logging
from config import encrypt_message, decrypt_message
from db import chat_repository as repo

logger = logging.getLogger(__name__)

def is_authorized(conv: dict, requesting_username: str, appt: dict = None) -> bool:
    student_user = appt['student_username'] if appt else conv.get('student_username')
    provider_user = appt['provider_username'] if appt else conv.get('provider_username')
    
    if requesting_username == student_user:
        return True
    # Normal provider authorization (block SYSTEM_EMERGENCY from acting directly)
    if requesting_username == provider_user and provider_user != 'SYSTEM_EMERGENCY':
        return True
        
    # Emergency responder authorization
    if conv.get('provider_type') == 'Emergency' and provider_user == 'SYSTEM_EMERGENCY':
        responder = conv.get('emergency_responder_username')
        if responder and requesting_username == responder:
            from db.user_repository import is_emergency_responder
            if is_emergency_responder(requesting_username):
                return True
                
    return False

def get_or_create_conversation(student_username: str, provider_username: str, provider_type: str, requesting_username: str, appointment_id: int = None, is_anonymous: int = 0, save_preference: str = 'saved', anonymous_id: str = None) -> dict:
    if requesting_username not in (student_username, provider_username) and not (provider_type == 'Emergency' and requesting_username == student_username):
        return {"success": False, "error": "Unauthorized"}
        
    try:
        conv_id = repo.get_or_create_conversation(student_username, provider_username, provider_type, appointment_id, is_anonymous, save_preference, anonymous_id)
        return {"success": True, "conversation_id": conv_id}
    except Exception as e:
        logger.error(f"Error creating conversation: {e}")
        return {"success": False, "error": "Internal server error"}

def get_user_conversations(username: str) -> list:
    convs = repo.get_conversations_for_user(username)
    safe_convs = []
    for conv in convs:
        # Create safe conversation object for response
        safe_conv = {
            "id": conv["id"],
            "provider_type": conv.get("provider_type"),
            "appointment_id": conv.get("appointment_id"),
            "is_anonymous": conv.get("is_anonymous"),
            "anonymous_id": conv.get("anonymous_id"),
            "save_preference": conv.get("save_preference"),
            "session_ended": conv.get("session_ended"),
            "last_message_at": conv.get("last_message_at"),
            "created_at": conv.get("created_at")
        }

        # Add safe identities
        if username == conv['student_username']:
            safe_conv["student_username"] = conv["student_username"]
            safe_conv["student_name"] = conv.get("student_name")
            safe_conv["provider_username"] = conv["provider_username"]
            safe_conv["provider_name"] = conv.get("provider_name")
        else:
            # Counselor view
            safe_conv["provider_username"] = conv["provider_username"]
            safe_conv["provider_name"] = conv.get("provider_name")
            if conv.get("is_anonymous"):
                safe_conv["display_name"] = conv.get("anonymous_id", "Anonymous Student")
            else:
                safe_conv["student_username"] = conv["student_username"]
                safe_conv["student_name"] = conv.get("student_name")
        
        safe_convs.append(safe_conv)
        
    return safe_convs

def get_messages(conversation_id: int, requesting_username: str, limit: int = 50, offset: int = 0) -> dict:
    conv = repo.get_conversation_by_id(conversation_id)
    if not conv:
        return {"success": False, "error": "Conversation not found"}
        
    student_user = conv.get('student_username')
    provider_user = conv.get('provider_username')
    is_anon = conv.get('is_anonymous', 0)
    appt = None  # default; only set when conversation is appointment-bound
    
    # Step 1 & 2: Authorize using authoritative appointment if appointment-bound
    if conv.get('appointment_id'):
        from db.appointment_repository import get_appointment_by_id
        appt = get_appointment_by_id(conv['appointment_id'])
        if not appt:
            return {"success": False, "error": "Appointment not found"}
        student_user = appt['student_username']
        provider_user = appt['provider_username']
        if appt.get('is_anonymous') is not None:
            is_anon = appt.get('is_anonymous')
        
    if not is_authorized(conv, requesting_username, appt):
        logger.warning(f"IDOR attempt: {requesting_username} tried to read conversation {conversation_id}")
        return {"success": False, "error": "Unauthorized"}
        
    # Step 3: Retrieve Ciphertext
    messages = repo.get_messages(conversation_id, limit, offset)
    
    # Step 4 & 5: Decrypt only AFTER authorization check
    for msg in messages:
        if 'content' in msg and msg['content']:
            msg['content'] = decrypt_message(msg['content'])
            
        # Mask identity if anonymous and requester is not the student
        if is_anon and requesting_username != student_user:
            if msg['sender_username'] == student_user:
                msg['sender_username'] = conv.get('anonymous_id') or 'Anonymous Student'
                msg['sender_name'] = 'Anonymous Student'
            
        if msg['message_type'] == 'file':
            attachment = repo.get_attachment(msg['id'])
            if attachment:
                # Add attachment info (don't expose raw path)
                msg['attachment'] = {
                    'id': msg['id'],
                    'file_name': attachment['file_name'],
                    'file_size': attachment['file_size'],
                    'mime_type': attachment['mime_type']
                }
    # Step 6: Create safe conversation object for response
    safe_conv = {
        "id": conv["id"],
        "provider_type": conv.get("provider_type"),
        "appointment_id": conv.get("appointment_id"),
        "is_anonymous": is_anon,
        "anonymous_id": conv.get("anonymous_id"),
        "save_preference": conv.get("save_preference"),
        "session_ended": conv.get("session_ended"),
        "last_message_at": conv.get("last_message_at"),
        "created_at": conv.get("created_at")
    }

    # Add safe identities
    if requesting_username == student_user:
        safe_conv["student_username"] = student_user
        safe_conv["student_name"] = conv.get("student_name") or student_user
        safe_conv["provider_username"] = provider_user
        safe_conv["provider_name"] = conv.get("provider_name") or provider_user
    else:
        # Provider / Responder view
        safe_conv["provider_username"] = provider_user
        safe_conv["provider_name"] = conv.get("provider_name") or provider_user
        if is_anon:
            safe_conv["display_name"] = conv.get("anonymous_id", "Anonymous Student")
        else:
            safe_conv["student_username"] = student_user
            safe_conv["student_name"] = conv.get("student_name") or student_user
                
    return {"success": True, "messages": messages, "conversation": safe_conv}

def get_secure_attachment(message_id: int, requesting_username: str) -> dict:
    msg = repo.get_message_by_id(message_id)
    if not msg:
        return {"success": False, "error": "Message not found"}
        
    conv = repo.get_conversation_by_id(msg['conversation_id'])
    if not conv:
        return {"success": False, "error": "Conversation not found"}
        
    student_user = conv.get('student_username')
    provider_user = conv.get('provider_username')
    appt = None  # default; only set when conversation is appointment-bound
    if conv.get('appointment_id'):
        from db.appointment_repository import get_appointment_by_id
        appt = get_appointment_by_id(conv['appointment_id'])
        if appt:
            student_user = appt['student_username']
            provider_user = appt['provider_username']
            
    if not is_authorized(conv, requesting_username, appt):
        logger.warning(f"Unauthorized file download attempt by {requesting_username} for message {message_id}")
        return {"success": False, "error": "Unauthorized"}
        
    attachment = repo.get_attachment(message_id)
    if not attachment:
        return {"success": False, "error": "Attachment not found"}
        
    return {"success": True, "file_path": attachment['file_path'], "file_name": attachment['file_name']}

def save_message(conversation_id: int, sender_username: str, content: str, message_type: str = 'text') -> dict:
    conv = repo.get_conversation_by_id(conversation_id)
    if not conv:
        return {"success": False, "error": "Conversation not found"}
        
    student_user = conv.get('student_username')
    provider_user = conv.get('provider_username')
    appt = None
    
    if conv.get('appointment_id'):
        from db.appointment_repository import get_appointment_by_id
        appt = get_appointment_by_id(conv['appointment_id'])
        if not appt:
            return {"success": False, "error": "Appointment not found"}
        student_user = appt['student_username']
        provider_user = appt['provider_username']
        
    if not is_authorized(conv, sender_username, appt):
        return {"success": False, "error": "Unauthorized"}
        
    if conv.get('session_ended'):
        return {"success": False, "error": "This session has ended. You can view the conversation history, but new messages cannot be sent."}
        
    # Time lock for counselor and mentor appointments
    if conv.get('appointment_id') and (conv.get('provider_type') or (appt and appt.get('provider_type')) or '').strip().lower() in ('counselor', 'mentor'):
        from controllers.appointment_service import get_kolkata_now, get_effective_end_time
        import datetime
        if not appt:
            return {"success": False, "error": "Appointment not found"}
        if appt['status'] != 'accepted':
            return {"success": False, "error": "Appointment is not active"}
        now = get_kolkata_now().replace(tzinfo=None)
        appt_date = datetime.datetime.strptime(appt['appointment_date'], '%Y-%m-%d').date()
        try:
            eff_end_str = get_effective_end_time(appt)
            start_t = datetime.datetime.strptime(appt['start_time'], '%H:%M').time()
            end_t = datetime.datetime.strptime(eff_end_str, '%H:%M').time()
            start_dt = datetime.datetime.combine(appt_date, start_t)
            end_dt = datetime.datetime.combine(appt_date, end_t)
            if now < start_dt or now >= end_dt:
                return {"success": False, "error": "Messaging is available only during the scheduled appointment time."}
        except Exception as e:
            logger.error(f"Time parsing error: {e}")
            pass
        
    # Rate limit/length check
    if len(content) > 4000:
        return {"success": False, "error": "Message too long"}
        
    try:
        # Encrypt content BEFORE storing in SQLite database
        encrypted_content = encrypt_message(content)
        msg_id = repo.save_message(conversation_id, sender_username, encrypted_content, message_type)
        return {"success": True, "message_id": msg_id, "conversation": conv}
    except Exception as e:
        logger.error(f"Error saving message: {e}")
        return {"success": False, "error": "Internal server error"}

EMERGENCY_ACCEPTANCE_MESSAGE = "Your emergency counselor is now available. You can start your conversation."

def accept_emergency_session(conversation_id: int, responder_username: str, acceptance_message: str = EMERGENCY_ACCEPTANCE_MESSAGE) -> dict:
    """Assign an emergency responder and atomically persist the encrypted system acceptance message."""
    if not responder_username:
        return {"success": False, "error": "Unauthorized"}

    from db.user_repository import is_emergency_responder
    if not is_emergency_responder(responder_username):
        return {"success": False, "error": "Unauthorized"}

    try:
        encrypted_content = encrypt_message(acceptance_message)
        result = repo.accept_emergency_session_with_message(conversation_id, responder_username, encrypted_content)
        if not result.get("accepted"):
            return {"success": False, "error": "Session is no longer available or not an emergency session."}
        return {
            "success": True,
            "message_id": result.get("message_id"),
            "student_username": result.get("student_username"),
            "content": acceptance_message,
        }
    except Exception as e:
        logger.error(f"Error accepting emergency session {conversation_id}: {e}")
        return {"success": False, "error": "Internal server error"}

def mark_messages_read(conversation_id: int, requesting_username: str) -> dict:
    conv = repo.get_conversation_by_id(conversation_id)
    if not conv:
        return {"success": False, "error": "Conversation not found"}
        
    if not is_authorized(conv, requesting_username):
        return {"success": False, "error": "Unauthorized"}
        
    repo.mark_messages_read(conversation_id, requesting_username)
    return {"success": True}

def get_recipient_username(conversation_id: int, sender_username: str) -> str:
    conv = repo.get_conversation_by_id(conversation_id)
    if not conv:
        return None
    if sender_username == conv['student_username']:
        if conv.get('provider_type') == 'Emergency':
            return conv.get('emergency_responder_username') or conv['provider_username']
        return conv['provider_username']
    return conv['student_username']

def end_session(conversation_id: int, requesting_username: str) -> dict:
    from db.core import get_connection
    conv = repo.get_conversation_by_id(conversation_id)
    if not conv:
        return {"success": False, "error": "Conversation not found"}
        
    if requesting_username != conv['provider_username']:
        if not (conv.get('provider_type') == 'Emergency' and requesting_username == conv.get('emergency_responder_username')):
            return {"success": False, "error": "Unauthorized. Only the provider or assigned responder can end the session."}

    # Pre-start validation for appointment-bound sessions
    if conv.get('appointment_id'):
        from db.appointment_repository import get_appointment_by_id
        from controllers.appointment_service import get_kolkata_now
        import datetime
        appt = get_appointment_by_id(conv['appointment_id'])
        if appt and appt.get('appointment_date') and appt.get('start_time'):
            now = get_kolkata_now().replace(tzinfo=None)
            try:
                appt_date = datetime.datetime.strptime(appt["appointment_date"], "%Y-%m-%d").date()
                start_t = datetime.datetime.strptime(appt["start_time"], "%H:%M").time()
                start_dt = datetime.datetime.combine(appt_date, start_t)
                if now < start_dt:
                    return {
                        "success": False,
                        "error": "Session has not started yet. You cannot end the session before the scheduled start time."
                    }
            except Exception as e:
                logger.error(f"Error parsing appointment start datetime in end_session: {e}")
        
    conn = get_connection()
    c = conn.cursor()
    
    # Mark conversation ended
    c.execute("UPDATE conversations SET session_ended = 1 WHERE id = ?", (conversation_id,))
    
    # Mark appointment completed
    if conv.get('appointment_id'):
        c.execute("UPDATE appointments SET status = 'completed' WHERE id = ?", (conv['appointment_id'],))
        prov_type = (conv.get('provider_type') or '').lower()
        if prov_type == 'counselor':
            c.execute("""
                UPDATE counselor_requests 
                SET status = 'completed', updated_at = CURRENT_TIMESTAMP 
                WHERE student_username = ? AND counselor_username = ? AND status IN ('pending', 'accepted')
            """, (conv['student_username'], conv['provider_username']))
        elif prov_type == 'mentor':
            c.execute("""
                UPDATE mentor_requests 
                SET status = 'completed', updated_at = CURRENT_TIMESTAMP 
                WHERE student_username = ? AND mentor_username = ? AND status IN ('pending', 'accepted')
            """, (conv['student_username'], conv['provider_username']))
        
    # Temporary cleanup
    if conv.get('save_preference') == 'temporary':
        c.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        c.execute("DELETE FROM message_attachments WHERE message_id NOT IN (SELECT id FROM messages)")
        
    conn.commit()
    conn.close()
    
    return {"success": True, "conversation": conv}

# Presence
def update_presence(username: str, status: str, socket_id: str = None):
    valid_statuses = ['online', 'offline', 'away']
    if status in valid_statuses:
        repo.update_user_presence(username, status, socket_id)

def get_presence(username: str) -> dict:
    return repo.get_user_presence(username)

# Emergency Session History Helpers
def _format_date(ts):
    if not ts:
        return 'Unknown Date'
    from datetime import datetime
    try:
        ts_str = str(ts).replace('T', ' ')
        dt = datetime.strptime(ts_str.split('.')[0], '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%d %b %Y')
    except Exception:
        try:
            dt = datetime.strptime(str(ts)[:10], '%Y-%m-%d')
            return dt.strftime('%d %b %Y')
        except Exception:
            return str(ts)[:10]

def _format_time(ts):
    if not ts:
        return ''
    from datetime import datetime
    try:
        ts_str = str(ts).replace('T', ' ')
        dt = datetime.strptime(ts_str.split('.')[0], '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%I:%M %p')
    except Exception:
        return ''

def get_student_saved_emergency_count(student_username: str) -> int:
    conn = repo.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT COUNT(*) as cnt
        FROM conversations
        WHERE student_username = ?
          AND (provider_type = 'Emergency' OR provider_username = 'SYSTEM_EMERGENCY')
          AND save_preference = 'saved'
          AND session_ended = 1
    """, (student_username,))
    row = c.fetchone()
    conn.close()
    return row['cnt'] if row else 0

def get_student_emergency_history(student_username: str) -> list:
    conn = repo.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT id, created_at, is_anonymous, session_ended, emergency_responder_username
        FROM conversations
        WHERE student_username = ?
          AND (provider_type = 'Emergency' OR provider_username = 'SYSTEM_EMERGENCY')
          AND save_preference = 'saved'
          AND session_ended = 1
        ORDER BY created_at DESC, id DESC
    """, (student_username,))
    rows = c.fetchall()
    conn.close()

    history = []
    date_counts = {}
    for r in rows:
        d_str = _format_date(r['created_at'])
        date_counts[d_str] = date_counts.get(d_str, 0) + 1

    date_seen = {}
    for r in rows:
        d_str = _format_date(r['created_at'])
        time_str = _format_time(r['created_at'])
        date_seen[d_str] = date_seen.get(d_str, 0) + 1
        
        if date_counts[d_str] > 1:
            label = f"{d_str} — Session {date_seen[d_str]}"
        else:
            label = d_str

        history.append({
            "id": r["id"],
            "date": d_str,
            "time": time_str,
            "display_label": label,
            "created_at": r["created_at"],
            "is_anonymous": bool(r["is_anonymous"]),
            "session_ended": bool(r["session_ended"])
        })
    return history

def get_student_emergency_history_grouped(student_username: str) -> list:
    history = get_student_emergency_history(student_username)
    grouped_map = {}
    for item in history:
        d = item["date"]
        if d not in grouped_map:
            grouped_map[d] = []
        grouped_map[d].append(item)
    
    result = []
    for d, sessions in grouped_map.items():
        result.append({
            "date": d,
            "sessions": sessions
        })
    return result

def get_counselor_emergency_history(responder_username: str) -> list:
    conn = repo.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT c.id, c.created_at, c.is_anonymous, c.anonymous_id, c.student_username, c.session_ended,
               COALESCE(u.full_name, c.student_username) as student_full_name
        FROM conversations c
        LEFT JOIN users u ON c.student_username = u.username
        WHERE (c.provider_type = 'Emergency' OR c.provider_username = 'SYSTEM_EMERGENCY')
          AND c.emergency_responder_username = ?
          AND c.save_preference = 'saved'
          AND c.session_ended = 1
        ORDER BY c.created_at DESC, c.id DESC
    """, (responder_username,))
    rows = c.fetchall()
    conn.close()

    history = []
    for r in rows:
        d_str = _format_date(r['created_at'])
        time_str = _format_time(r['created_at'])
        
        display_student = (r['anonymous_id'] or 'Anonymous Student') if r['is_anonymous'] else (r['student_full_name'] or r['student_username'])
        
        history.append({
            "id": r["id"],
            "date": d_str,
            "time": time_str,
            "display_student": display_student,
            "is_anonymous": bool(r["is_anonymous"]),
            "session_ended": bool(r["session_ended"]),
            "created_at": r["created_at"]
        })
    return history

