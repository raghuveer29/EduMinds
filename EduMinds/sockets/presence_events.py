"""
EduMinds AI - Presence Socket Events
Handles socket connections, disconnections, and online presence tracking.
"""
from flask import session, request
from flask_socketio import join_room, leave_room, disconnect
from . import socketio
from controllers.chat_service import update_presence

@socketio.on('connect')
def handle_connect():
    username = session.get('username')
    if not username:
        disconnect()
        return
        
    # Join a room uniquely identified by the user's username
    # This allows broadcasting to all tabs the user has open
    join_room(username)
    
    update_presence(username, 'online', request.sid)
    
    # Optional: Broadcast to all friends/active chats that this user is online
    # socketio.emit('presence_update', {'username': username, 'status': 'online'}, broadcast=True)

@socketio.on('disconnect')
def handle_disconnect():
    username = session.get('username')
    if username:
        leave_room(username)
        update_presence(username, 'offline')
    try:
        from .live_session_events import cleanup_live_session_presence
        cleanup_live_session_presence(request.sid)
    except Exception:
        pass
        
@socketio.on('set_away')
def handle_set_away():
    username = session.get('username')
    if username:
        update_presence(username, 'away', request.sid)
