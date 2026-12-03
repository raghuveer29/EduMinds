"""
EduMinds AI - Live Mentor Session Socket Events
Handles signaling for WebRTC video, audio, screen sharing, and live text chat.
"""
from datetime import datetime
from flask import session, request
from flask_socketio import join_room, leave_room, emit
from . import socketio
import database_manager

# In-memory presence tracking for live sessions
# Format: meeting_id -> { sid -> { username, full_name, role, socket_id } }
live_session_presence = {}
sid_to_session = {}

def get_session_participants_list(meeting_id):
    if meeting_id not in live_session_presence:
        return []
    return list(live_session_presence[meeting_id].values())

def broadcast_participant_list(meeting_id):
    room_name = f"session_{meeting_id}"
    participants = get_session_participants_list(meeting_id)
    socketio.emit('participant_list_update', {
        'participants': participants
    }, room=room_name)

@socketio.on('join_live_session')
def handle_join_live_session(data):
    """
    data: {
        'meeting_id': str
    }
    """
    username = session.get('username')
    meeting_id = data.get('meeting_id')
    if not username or not meeting_id:
        return

    session_data = database_manager.get_live_session_by_meeting_id(meeting_id)
    if not session_data or session_data['status'] == 'completed':
        return

    # Check permission
    is_host = session_data['mentor_username'] == username
    is_invited = False
    if not is_host:
        participant = database_manager.get_session_participant(session_data['id'], username)
        if participant:
            is_invited = True

    if not is_host and not is_invited:
        return # Block unauthorized connections

    room_name = f"session_{meeting_id}"
    join_room(room_name)

    # Track presence in memory
    if meeting_id not in live_session_presence:
        live_session_presence[meeting_id] = {}
        
    live_session_presence[meeting_id][request.sid] = {
        'username': username,
        'full_name': session.get('full_name', username),
        'role': session.get('role', 'Student'),
        'socket_id': request.sid
    }
    sid_to_session[request.sid] = meeting_id

    # Broadcast to other peers in the room that a new peer has joined
    emit('peer_joined', {
        'username': username,
        'full_name': session.get('full_name', username),
        'socket_id': request.sid,
        'role': session.get('role', 'Student')
    }, room=room_name, include_self=False)

    # Broadcast updated participant list to the room
    broadcast_participant_list(meeting_id)


@socketio.on('leave_live_session')
def handle_leave_live_session(data):
    meeting_id = data.get('meeting_id')
    username = session.get('username')
    if username and meeting_id:
        room_name = f"session_{meeting_id}"
        leave_room(room_name)
        
        # Remove from presence
        if meeting_id in live_session_presence and request.sid in live_session_presence[meeting_id]:
            del live_session_presence[meeting_id][request.sid]
        if request.sid in sid_to_session:
            del sid_to_session[request.sid]
            
        emit('peer_left', {
            'username': username,
            'socket_id': request.sid
        }, room=room_name, include_self=False)

        # Broadcast updated participant list
        broadcast_participant_list(meeting_id)


def cleanup_live_session_presence(sid):
    if sid in sid_to_session:
        meeting_id = sid_to_session[sid]
        username = session.get('username', 'Unknown')
        
        # Remove from presence
        if meeting_id in live_session_presence and sid in live_session_presence[meeting_id]:
            del live_session_presence[meeting_id][sid]
        del sid_to_session[sid]
        
        room_name = f"session_{meeting_id}"
        socketio.emit('peer_left', {
            'username': username,
            'socket_id': sid
        }, room=room_name)
        
        broadcast_participant_list(meeting_id)


@socketio.on('webrtc_signal')
def handle_webrtc_signal(data):
    """
    data: {
        'meeting_id': str,
        'target_socket_id': str,
        'signal': dict (SDP offer/answer or ICE candidate)
    }
    """
    username = session.get('username')
    meeting_id = data.get('meeting_id')
    target_socket_id = data.get('target_socket_id')
    signal = data.get('signal')

    if not username or not meeting_id or not target_socket_id or not signal:
        return

    # Forward the WebRTC signal to the target socket specifically
    emit('webrtc_signal', {
        'sender_username': username,
        'sender_full_name': session.get('full_name', username),
        'sender_socket_id': request.sid,
        'signal': signal
    }, room=target_socket_id)


@socketio.on('send_live_chat_message')
def handle_send_live_chat_message(data):
    """
    data: {
        'meeting_id': str,
        'content': str
    }
    """
    username = session.get('username')
    meeting_id = data.get('meeting_id')
    content = (data.get('content') or '').strip()

    if not username or not meeting_id or not content:
        return

    session_data = database_manager.get_live_session_by_meeting_id(meeting_id)
    if not session_data or session_data['status'] == 'completed':
        return

    # Save to database
    database_manager.save_live_session_message(session_data['id'], username, content)

    # Broadcast to room
    room_name = f"session_{meeting_id}"
    emit('new_live_chat_message', {
        'sender_username': username,
        'sender_name': session.get('full_name', username),
        'sender_role': session.get('role', 'Student'),
        'content': content,
        'created_at': datetime.now().strftime("%I:%M %p")
    }, room=room_name)


@socketio.on('screen_share_start')
def handle_screen_share_start(data):
    """
    data: {
        'meeting_id': str
    }
    """
    username = session.get('username')
    meeting_id = data.get('meeting_id')
    if username and meeting_id:
        room_name = f"session_{meeting_id}"
        emit('screen_share_started', {
            'username': username,
            'full_name': session.get('full_name', username),
            'socket_id': request.sid
        }, room=room_name, include_self=False)


@socketio.on('screen_share_stop')
def handle_screen_share_stop(data):
    """
    data: {
        'meeting_id': str
    }
    """
    username = session.get('username')
    meeting_id = data.get('meeting_id')
    if username and meeting_id:
        room_name = f"session_{meeting_id}"
        emit('screen_share_stopped', {
            'username': username,
            'socket_id': request.sid
        }, room=room_name, include_self=False)


@socketio.on('mentor_stop_share')
def handle_mentor_stop_share(data):
    """
    data: {
        'meeting_id': str,
        'target_socket_id': str
    }
    """
    username = session.get('username')
    meeting_id = data.get('meeting_id')
    target_socket_id = data.get('target_socket_id')
    if not username or not meeting_id or not target_socket_id:
        return

    session_data = database_manager.get_live_session_by_meeting_id(meeting_id)
    if not session_data or session_data['mentor_username'] != username:
        return # Only the host mentor can force stop shares

    room_name = f"session_{meeting_id}"
    emit('force_stop_share', {}, room=target_socket_id)
