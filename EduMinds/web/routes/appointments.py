from flask import Blueprint, request, jsonify, render_template, session, redirect, url_for
from controllers import appointment_service

appointments_bp = Blueprint('appointments', __name__, url_prefix='/appointments')

from web.routes.auth import login_required

# ---------------------------------------------------------
# UI Routes
# ---------------------------------------------------------

@appointments_bp.route('/browse')
@login_required(role='Student')
def browse_providers():
    if session.get('role') != 'Student':
        return redirect(url_for('auth.login'))
        
    provider_type = request.args.get('type', 'mentor')
    providers = appointment_service.get_providers_list(provider_type)
    return render_template('student/appointments/browse.html', providers=providers, provider_type=provider_type)

@appointments_bp.route('/provider/<username>')
@login_required(role='Student')
def provider_profile(username):
    provider_type = request.args.get('type', 'mentor')
    details = appointment_service.get_provider_details(username, provider_type)
    if not details:
        return "Provider not found", 404
        
    from datetime import datetime
    current_date = datetime.now().strftime("%Y-%m-%d")
    return render_template('student/appointments/profile.html', 
                           profile=details['profile'], 
                           availability=details['availability'],
                           provider_type=provider_type,
                           current_date=current_date)

@appointments_bp.route('/student')
@login_required(role='Student')
def student_appointments():
    if session.get('role') != 'Student':
        return redirect(url_for('auth.login'))
        
    appts = appointment_service.get_student_dashboard_appointments(session['username'])
    return render_template('student/appointments/my_appointments.html', appointments=appts)

@appointments_bp.route('/manage')
@login_required()
def provider_appointments():
    role = session.get('role')
    if role not in ['Mentor', 'Counselor']:
        return redirect(url_for('auth.login'))
        
    appts = appointment_service.get_provider_dashboard_appointments(session['username'])
    return render_template('provider/appointments/manage.html', appointments=appts, role=role)

@appointments_bp.route('/schedule')
@login_required()
def provider_schedule():
    role = session.get('role')
    if role not in ['Mentor', 'Counselor']:
        return redirect(url_for('auth.login'))
        
    # We can fetch availability to populate the schedule UI
    availability = appointment_service.repo.get_provider_availability(session['username'])
    return render_template('provider/appointments/schedule.html', availability=availability, role=role)

# ---------------------------------------------------------
# API Routes
# ---------------------------------------------------------

@appointments_bp.route('/api/slots', methods=['GET'])
@login_required()
def get_slots():
    username = request.args.get('provider_username')
    date_str = request.args.get('date')
    if not username or not date_str:
        return jsonify({"error": "Missing parameters"}), 400
        
    slots = appointment_service.get_available_slots(username, date_str)
    return jsonify({"slots": slots})

def _format_12hr(time_str: str) -> str:
    try:
        dt = datetime.strptime(time_str, "%H:%M")
        return dt.strftime("%I:%M %p")
    except Exception:
        return time_str

@appointments_bp.route('/api/slots/upcoming', methods=['GET'])
@login_required()
def get_upcoming_slots():
    username = request.args.get('provider_username')
    if not username:
        return jsonify({"error": "Missing provider_username"}), 400
        
    from datetime import datetime, timedelta
    from controllers.appointment_service import get_kolkata_now
    upcoming = []
    
    now = get_kolkata_now()
    for i in range(14):
        date_obj = now + timedelta(days=i)
        date_str = date_obj.strftime("%Y-%m-%d")
        
        slots = appointment_service.get_available_slots(username, date_str)
        if slots:
            if i == 0:
                display_date = "Today"
            elif i == 1:
                display_date = "Tomorrow"
            else:
                display_date = date_obj.strftime("%d %b %Y")
                
            for slot in slots:
                s_12 = _format_12hr(slot['start_time'])
                e_12 = _format_12hr(slot['end_time'])
                slot['display_start_time'] = s_12
                slot['display_end_time'] = e_12
                slot['display_time'] = f"{s_12} – {e_12}"
                
            upcoming.append({
                "date": date_str,
                "display_date": display_date,
                "formatted_date": date_obj.strftime("%d %b %Y"),
                "slots": slots
            })
            
    return jsonify({"upcoming": upcoming})

@appointments_bp.route('/api/book', methods=['POST'])
@login_required(role='Student')
def book_appointment():
    data = request.json
    provider_username = data.get('provider_username')
    provider_type = data.get('provider_type')
    date_str = data.get('date')
    start_time = data.get('start_time')
    end_time = data.get('end_time')
    
    if not all([provider_username, provider_type, date_str, start_time, end_time]):
        return jsonify({"error": "Missing parameters"}), 400
        
    result = appointment_service.book_appointment(
        session['username'], provider_username, provider_type, date_str, start_time, end_time
    )
    return jsonify(result)

@appointments_bp.route('/api/status', methods=['PUT'])
@login_required()
def update_status():
    data = request.json
    appointment_id = data.get('appointment_id')
    status = data.get('status')
    meeting_link = data.get('meeting_link', '')
    internal_notes = data.get('internal_notes', '')
    
    if not appointment_id or not status:
        return jsonify({"error": "Missing parameters"}), 400
        
    result = appointment_service.update_status(
        appointment_id, status, session['username'], session.get('role', ''), meeting_link, internal_notes
    )
    return jsonify(result)

@appointments_bp.route('/api/availability', methods=['POST'])
@login_required()
def set_availability():
    data = request.json
    slots = data.get('slots', [])
    result = appointment_service.set_availability(session['username'], slots)
    return jsonify(result)

@appointments_bp.route('/api/feedback', methods=['POST'])
@login_required(role='Student')
def submit_feedback():
    data = request.json
    appointment_id = data.get('appointment_id')
    rating = data.get('rating')
    comments = data.get('comments', '')
    
    if not appointment_id or not rating:
        return jsonify({"error": "Missing parameters"}), 400
        
    result = appointment_service.submit_feedback(appointment_id, rating, comments, session['username'])
    return jsonify(result)
