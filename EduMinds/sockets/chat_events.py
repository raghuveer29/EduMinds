"""
EduMinds AI - Chat Socket Events
Handles real-time messaging events.
All messages saved via save_message are encrypted at rest before SQLite persistence.
"""
import time
import logging
from flask import session, request
from flask_socketio import emit
from . import socketio
from controllers.chat_service import save_message, get_recipient_username, mark_messages_read, get_presence
from controllers.notification_service import create_notification
from flask_socketio import join_room, leave_room
from db import chat_repository as repo

logger = logging.getLogger(__name__)

socket_throttle = {}

@socketio.on('join_appointment_room')
def handle_join_appointment_room(data):
    username = session.get('username')
    conv_id = data.get('conversation_id')
    if not username or not conv_id: return
    
    conv = repo.get_conversation_by_id(conv_id)
    if not conv: return
    
    appt_id = conv.get('appointment_id')
    if appt_id:
        from db.appointment_repository import get_appointment_by_id
        appt = get_appointment_by_id(appt_id)
        if not appt: return
        user_lower = username.lower()
        if user_lower in (appt['student_username'].lower(), appt['provider_username'].lower()):
            join_room(f"appt_{appt_id}")
    else:
        user_lower = username.lower()
        allowed = [conv['student_username'].lower(), conv['provider_username'].lower()]
        # Also allow the assigned emergency responder
        responder = (conv.get('emergency_responder_username') or '')
        if responder:
            allowed.append(responder.lower())
        if user_lower in allowed:
            join_room(username)

@socketio.on('leave_appointment_room')
def handle_leave_appointment_room(data):
    username = session.get('username')
    conv_id = data.get('conversation_id')
    if not username or not conv_id: return
    
    conv = repo.get_conversation_by_id(conv_id)
    if not conv: return
    
    appt_id = conv.get('appointment_id')
    if appt_id:
        from db.appointment_repository import get_appointment_by_id
        appt = get_appointment_by_id(appt_id)
        if not appt: return
        user_lower = username.lower()
        if user_lower in (appt['student_username'].lower(), appt['provider_username'].lower()):
            leave_room(f"appt_{appt_id}")
    else:
        user_lower = username.lower()
        allowed = [conv['student_username'].lower(), conv['provider_username'].lower()]
        responder = (conv.get('emergency_responder_username') or '')
        if responder:
            allowed.append(responder.lower())
        if user_lower in allowed:
            leave_room(username)

@socketio.on('send_message')
def handle_send_message(data):
    """
    data: {
        'conversation_id': int,
        'content': str,
        'message_type': 'text' | 'file'
    }
    """
    sender_username = session.get('username')
    if not sender_username:
        return
        
    # Rate Limiting: max 5 messages per 3 seconds
    user_throttle = socket_throttle.setdefault(sender_username, [])
    now = time.time()
    user_throttle = [t for t in user_throttle if now - t < 3]
    if len(user_throttle) >= 5:
        logger.warning(f"Socket rate limit exceeded for sending messages by {sender_username}")
        return # Drop message
    user_throttle.append(now)
    socket_throttle[sender_username] = user_throttle
        
    conv_id = data.get('conversation_id')
    content = data.get('content') or data.get('message')
    msg_type = data.get('message_type', 'text')
    temp_id = data.get('temp_id')
    
    if not conv_id or not content:
        return
        
    result = save_message(conv_id, sender_username, content, msg_type)
    if result.get('success'):
        # Determine the recipient
        conv = repo.get_conversation_by_id(conv_id)
        recipient = get_recipient_username(conv_id, sender_username)
        if recipient and conv:
            # Mask identity if anonymous and sender is student
            display_sender_username = sender_username
            if conv.get('is_anonymous') and sender_username == conv['student_username']:
                display_sender_username = conv.get('anonymous_id', 'Anonymous Student')

            # Check presence and trigger offline notification
            presence = get_presence(recipient)
            if not presence or presence.get('status') != 'online':
                create_notification(
                    recipient_username=recipient,
                    title='New Message',
                    message=f"You received a new message from {display_sender_username}.",
                    notification_type='new_message',
                    sender_username=sender_username,
                    reference_id=conv_id,
                    action_url=f"/chat/redirect/{conv_id}"
                )
                logger.info(f"Generated offline notification for {recipient} from {sender_username}")

            # Emit to recipient's room
            # For emergency sessions, the recipient is the responder or the student;
            # both join using their own username as the room key.
            emit_room = f"appt_{conv['appointment_id']}" if conv.get('appointment_id') else recipient
            emit('new_message', {
                'id': result['message_id'],
                'conversation_id': conv_id,
                'sender_username': display_sender_username,
                'content': content,
                'message_type': msg_type,
                'status': 'delivered'
            }, room=emit_room, skip_sid=request.sid)
            
            # Emit back to sender (to confirm sent/delivered status sync across sender tabs)
            emit('message_sent', {
                'id': result['message_id'],
                'conversation_id': conv_id,
                'status': 'sent'
            }, room=sender_username)
    else:
        # Time lock or other save failure
        error_msg = result.get('error', 'Message could not be sent because the session is not active.')
        emit('error', {'message': error_msg, 'temp_id': temp_id}, room=sender_username)

@socketio.on('typing_start')
def handle_typing_start(data):
    sender_username = session.get('username')
    
    # Rate Limiting: max 5 typing events per 3 seconds
    if sender_username:
        user_throttle = socket_throttle.setdefault(sender_username + "_typing", [])
        now = time.time()
        user_throttle = [t for t in user_throttle if now - t < 3]
        if len(user_throttle) >= 5:
            return # Drop typing event
        user_throttle.append(now)
        socket_throttle[sender_username + "_typing"] = user_throttle
        
    conv_id = data.get('conversation_id')
    if sender_username and conv_id:
        recipient = get_recipient_username(conv_id, sender_username)
        if recipient:
            emit('typing', {'conversation_id': conv_id, 'username': sender_username}, room=recipient)

@socketio.on('typing_stop')
def handle_typing_stop(data):
    sender_username = session.get('username')
    conv_id = data.get('conversation_id')
    if sender_username and conv_id:
        recipient = get_recipient_username(conv_id, sender_username)
        if recipient:
            emit('typing_stop', {'conversation_id': conv_id, 'username': sender_username}, room=recipient)

@socketio.on('mark_read')
def handle_mark_read(data):
    sender_username = session.get('username')
    conv_id = data.get('conversation_id')
    if sender_username and conv_id:
        mark_messages_read(conv_id, sender_username)
        recipient = get_recipient_username(conv_id, sender_username)
        if recipient:
            emit('message_read', {'conversation_id': conv_id}, room=recipient)
