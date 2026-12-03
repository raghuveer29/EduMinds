import os
from flask_socketio import SocketIO

import sys

# Load allowed origins securely from env, fallback to localhost for dev
origins = os.environ.get('ALLOWED_ORIGINS', 'http://127.0.0.1:5000,http://localhost:5000').split(',')

async_mode = 'threading' if sys.platform == 'win32' else 'eventlet'
socketio = SocketIO(cors_allowed_origins=origins, async_mode=async_mode)

def init_sockets(app):
    socketio.init_app(app)
    
    # Import event modules so handlers get registered
    from . import presence_events
    from . import chat_events
    from . import live_session_events
