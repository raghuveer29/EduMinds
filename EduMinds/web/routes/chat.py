"""
EduMinds AI - Chat HTTP Routes
Handles fetching history and file uploads.
"""
import time
import logging
import os
from flask import Blueprint, request, jsonify, session, send_file, redirect, url_for
from web.routes.auth import login_required
from controllers import chat_service, file_service

logger = logging.getLogger(__name__)

chat_bp = Blueprint('chat_bp', __name__)

upload_throttle = {}

@chat_bp.route('/chat/session/<int:appointment_id>')
@login_required()
def chat_session(appointment_id):
    from db.appointment_repository import get_appointment_by_id
    from flask import render_template, abort

    appt = get_appointment_by_id(appointment_id)
    if not appt:
        return abort(404, "Appointment not found")

    current_user = session['username']
    user_role = (session.get('role') or '').strip().lower()
    appt_provider_type = (appt.get('provider_type') or '').strip().lower()

    # Verify user is either assigned student or assigned provider
    if current_user not in (appt['student_username'], appt['provider_username']):
        return abort(403, "Unauthorized access to this appointment")

    # Admin is explicitly forbidden from reading private chat content
    if user_role == 'admin':
        return abort(403, "Admin access to private chat is forbidden")

    # Verify provider type context if provider
    if current_user == appt['provider_username']:
        if user_role != appt_provider_type:
            return abort(403, "Provider role mismatch")

    # Verify student role context if student
    if current_user == appt['student_username']:
        if user_role != 'student':
            return abort(403, "Role mismatch")

    # Safe template context
    context = {
        "appointment_id": appointment_id,
        "provider_type": appt['provider_type'],
        "appointment_date": appt['appointment_date'],
        "start_time": appt['start_time'],
        "end_time": appt['end_time'],
        "status": appt['status'],
        "chat_mode": appt['provider_type'].lower()
    }

    # Mask student username from Counselor if anonymous
    # To determine if it's anonymous, we can check the request if necessary
    # Or just rely on the API /chat/start to handle identity
    # The frontend only needs safe data.
    
    # Determine is_anonymous and save_preference safely for both roles
    is_anon = False
    save_pref = 'saved'
    
    if appt['provider_type'] == 'Counselor':
        is_anon = appt.get('is_anonymous') == 1
            
    # Retrieve the authoritative preference selected by the student during booking from the database
    save_pref = appt.get('save_preference', 'saved')

    context['is_anonymous'] = 1 if is_anon else 0
    context['save_preference'] = save_pref

    # Send display name of the other person safely
    if current_user == appt['student_username']:
        context['target_display'] = appt['provider_username']  # Or provider full name if available
        context['is_provider'] = False
    else:
        context['is_provider'] = True
        if appt['provider_type'] == 'Counselor':
            if is_anon:
                context['target_display'] = "Anonymous Student"
            else:
                context['target_display'] = appt['student_username']
        else:
            context['target_display'] = appt['student_username']

    return render_template("chat_hub.html", **context)


@chat_bp.route('/chat/redirect/<int:conversation_id>')
@login_required()
def chat_redirect(conversation_id):
    """
    Universal notification redirect handler.
    Resolves conversation_id to the correct role-specific chat route.
    """
    from db import chat_repository, request_repository, mentor_repository

    conv = chat_repository.get_conversation_by_id(conversation_id)
    if not conv:
        return redirect('/')

    current_user = session['username']
    
    # Phase 2 routing: if conversation has an appointment_id, route to session chat
    if conv.get('appointment_id'):
        return redirect(f"/chat/session/{conv['appointment_id']}")

    # Student: go to student human-chat view (Legacy)
    if current_user == conv['student_username']:
        if conv.get('provider_type') == 'Mentor':
            return redirect(f"/student/mentor_human_chat/{conv['provider_username']}")
        else:
            return redirect(f"/student/human_chat/{conv['provider_username']}")

    # Provider (Counselor or Mentor): look up the accepted request id, then redirect (Legacy)
    elif current_user == conv['provider_username']:
        if conv.get('provider_type') == 'Mentor':
            accepted_reqs = mentor_repository.get_mentor_accepted_requests(current_user)
            req = next(
                (r for r in accepted_reqs if r['student_username'] == conv['student_username']),
                None
            )
            if req:
                return redirect(f"/mentor/chat/{req['id']}")
        else:
            accepted_reqs = request_repository.get_counselor_requests(current_user)
            req = next(
                (r for r in accepted_reqs if r['student_username'] == conv['student_username']),
                None
            )
            if req:
                return redirect(f"/counselor/chat/{req['id']}")

    return redirect('/')

@chat_bp.route('/api/chat/start', methods=['POST'])
@login_required()
def start_chat():
    data = request.json or {}
    appointment_id = data.get('appointment_id')
    provider_username = data.get('provider_username')
    provider_type = data.get('provider_type')
    is_anonymous = data.get('is_anonymous', 0)
    save_preference = data.get('save_preference', 'saved')
    
    current_user = session['username']
    
    if appointment_id:
        from db.appointment_repository import get_appointment_by_id
        appt = get_appointment_by_id(appointment_id)
        if not appt:
            return jsonify({"success": False, "error": "Appointment not found"}), 404
            
        if current_user not in (appt['student_username'], appt['provider_username']):
            return jsonify({"success": False, "error": "Unauthorized"}), 403
            
        student_username = appt['student_username']
        provider_username = appt['provider_username']
        provider_type = appt['provider_type']
        is_anonymous = appt.get('is_anonymous', 0)
        save_preference = appt.get('save_preference', 'saved')
    else:
        student_username = current_user
        if not provider_username or not provider_type:
            return jsonify({"success": False, "error": "Missing parameters"}), 400

    anonymous_id = None
    if is_anonymous and (provider_type or '').strip().lower() == 'counselor':
        from db.core import get_connection
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT anonymous_counselor_id FROM users WHERE username = ?", (student_username,))
        row = c.fetchone()
        if row and row['anonymous_counselor_id']:
            anonymous_id = row['anonymous_counselor_id']
        else:
            import uuid
            anonymous_id = f"ANON-{str(uuid.uuid4())[:6].upper()}"
            c.execute("UPDATE users SET anonymous_counselor_id = ? WHERE username = ?", (anonymous_id, student_username))
            conn.commit()
        conn.close()
        
    result = chat_service.get_or_create_conversation(
        student_username, provider_username, provider_type, current_user,
        appointment_id=appointment_id, is_anonymous=is_anonymous, save_preference=save_preference, anonymous_id=anonymous_id
    )
    return jsonify(result)

@chat_bp.route('/api/chat/end_session', methods=['POST'])
@login_required()
def end_session_endpoint():
    data = request.json
    conv_id = data.get('conversation_id')
    if not conv_id:
        return jsonify({"success": False, "error": "Missing conversation_id"}), 400
        
    result = chat_service.end_session(conv_id, session['username'])
    
    if result.get('success'):
        # emit session ended event to lock clients
        from sockets.chat_events import socketio
        conv = result['conversation']
        emit_room = f"appt_{conv['appointment_id']}" if conv.get('appointment_id') else conv['student_username']
        socketio.emit('session_ended', {'conversation_id': conv_id}, room=emit_room)
        
    return jsonify(result)

@chat_bp.route('/api/chat/extend_session', methods=['POST'])
@login_required()
def extend_session_endpoint():
    user_role = (session.get('role') or '').strip()
    if user_role != 'Counselor':
        return jsonify({"success": False, "error": "Unauthorized. Only Counselors can extend counseling sessions."}), 403

    data = request.json or {}
    appointment_id = data.get('appointment_id')
    extended_end_time = data.get('extended_end_time')

    if not appointment_id or not extended_end_time:
        return jsonify({"success": False, "error": "Missing appointment_id or extended_end_time."}), 400

    from controllers.appointment_service import extend_session
    result = extend_session(appointment_id, extended_end_time, session['username'], user_role)

    if not result.get('success'):
        status_code = 403 if "Unauthorized" in result.get('error', '') else 400
        return jsonify(result), status_code

    try:
        from sockets.chat_events import socketio
        socketio.emit('session_extended', {
            'appointment_id': appointment_id,
            'extended_end_time': extended_end_time
        }, room=f"appt_{appointment_id}")
    except Exception as e:
        logger.warning(f"Failed to emit session_extended socket event: {e}")

    return jsonify(result)

def _format_12hr(time_str: str) -> str:
    from datetime import datetime
    try:
        dt = datetime.strptime(time_str, "%H:%M")
        return dt.strftime("%I:%M %p")
    except Exception:
        return time_str

def _format_date(date_str: str) -> str:
    from datetime import datetime
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%d %b %Y")
    except Exception:
        return date_str

@chat_bp.route('/api/chat/user_appointments', methods=['GET'])
@login_required()
def get_user_appointments():
    from db.appointment_repository import get_appointments_for_student, get_appointments_for_provider
    from controllers.appointment_service import get_effective_end_time
    
    current_user = session['username']
    role_lower = (session.get('role') or '').strip().lower()
    req_provider_type = (request.args.get('provider_type') or 'counselor').strip().lower()
    
    appts = []
    if role_lower == 'student':
        raw_appts = get_appointments_for_student(current_user)
        appts = [a for a in raw_appts if (a.get('provider_type') or '').strip().lower() == req_provider_type]
    elif role_lower in ['counselor', 'mentor']:
        if role_lower != req_provider_type:
            return jsonify({"success": False, "error": "Provider role mismatch"}), 403
        raw_appts = get_appointments_for_provider(current_user)
        appts = [a for a in raw_appts if (a.get('provider_type') or '').strip().lower() == req_provider_type]
    else:
        return jsonify({"success": False, "error": "Unauthorized"}), 403

    # Filter out rejected/cancelled appointments
    active_appts = [a for a in appts if a.get('status') not in ('rejected', 'cancelled')]
    
    formatted_appts = []
    for a in active_appts:
        eff_end_str = get_effective_end_time(a)
        start_12 = _format_12hr(a.get('start_time', ''))
        end_12 = _format_12hr(eff_end_str)
        display_date = _format_date(a.get('appointment_date', ''))
        display_label = f"{display_date} — {start_12}–{end_12}"
        if a.get('extended_end_time'):
            display_label += " (Extended)"
            
        is_anon = (a.get('is_anonymous') == 1) if (a.get('provider_type') or '').lower() == 'counselor' else False
        student_display = "Anonymous Student" if (is_anon and role_lower != 'student') else a.get('student_username')
        
        formatted_appts.append({
            "id": a['id'],
            "appointment_date": a['appointment_date'],
            "start_time": a['start_time'],
            "end_time": a['end_time'],
            "extended_end_time": a.get('extended_end_time'),
            "effective_end_time": eff_end_str,
            "display_date": display_date,
            "display_time": f"{start_12}–{end_12}",
            "display_label": display_label,
            "status": a['status'],
            "provider_type": a['provider_type'],
            "provider_username": a['provider_username'],
            "student_username": a['student_username'],
            "student_display": student_display,
            "save_preference": a.get('save_preference', 'saved'),
            "is_anonymous": 1 if is_anon else 0
        })
        
    return jsonify({"success": True, "appointments": formatted_appts})

@chat_bp.route('/api/chat/history', methods=['GET'])
@login_required()
def get_chat_history():
    conv_id = request.args.get('conversation_id', type=int)
    limit = request.args.get('limit', 50, type=int)
    offset = request.args.get('offset', 0, type=int)
    
    if not conv_id:
        return jsonify({"success": False, "error": "Missing conversation_id"}), 400
        
    result = chat_service.get_messages(conv_id, session['username'], limit, offset)
    return jsonify(result)

@chat_bp.route('/api/chat/conversations', methods=['GET'])
@login_required()
def list_conversations():
    convs = chat_service.get_user_conversations(session['username'])
    return jsonify({"success": True, "conversations": convs})

@chat_bp.route('/api/chat/upload', methods=['POST'])
@login_required()
def upload_file():
    # Rate Limiting: 1 upload per 5 seconds
    last_upload = upload_throttle.get(session['username'], 0)
    if time.time() - last_upload < 5:
        logger.warning(f"Upload rate limit exceeded by {session['username']}")
        return jsonify({"success": False, "error": "Rate limit exceeded. Please wait 5 seconds."}), 429
    upload_throttle[session['username']] = time.time()

    if 'file' not in request.files:
        return jsonify({"success": False, "error": "No file part"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "error": "No selected file"}), 400
        
    result = file_service.handle_upload(file)
    if not result.get('success'):
        logger.error(f"Failed upload attempt by {session['username']}: {result.get('error')}")
    return jsonify(result)

@chat_bp.route('/api/chat/download/<int:file_id>', methods=['GET'])
@login_required()
def download_file(file_id):
    result = chat_service.get_secure_attachment(file_id, session['username'])
    if not result.get('success'):
        logger.warning(f"Failed download attempt by {session['username']} for file {file_id}: {result.get('error')}")
        if result.get('error') == 'Unauthorized':
            return jsonify(result), 403
        return jsonify(result), 404
        
    file_path = result['file_path']
    file_name = result['file_name']
    
    # Securely resolve the path and make sure it exists
    abs_path = os.path.abspath(file_path)
    if not os.path.exists(abs_path):
        return jsonify({"success": False, "error": "File not found on disk"}), 404
        
    logger.info(f"Authorized file download: {file_name} by {session['username']}")
    return send_file(abs_path, as_attachment=True, download_name=file_name)
