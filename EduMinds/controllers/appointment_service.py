"""
EduMinds AI – Appointment Service
Handles business logic for the human mentoring and counseling system.
"""
import logging
from datetime import datetime, timedelta
from db import appointment_repository as repo

logger = logging.getLogger(__name__)

SESSION_GRACE_PERIOD_MINUTES = 15

def get_effective_end_time(appt: dict) -> str:
    """Centralized helper: returns extended_end_time if present, else original end_time."""
    if not appt:
        return ""
    ext = appt.get("extended_end_time")
    if ext and str(ext).strip():
        return str(ext).strip()
    return str(appt.get("end_time") or "").strip()

def get_effective_end_datetime(appt: dict):
    """Returns Python datetime object of effective end time in Asia/Kolkata context."""
    if not appt or not appt.get("appointment_date"):
        return None
    eff_time_str = get_effective_end_time(appt)
    if not eff_time_str:
        return None
    try:
        appt_date = datetime.strptime(appt["appointment_date"], "%Y-%m-%d").date()
        end_t = datetime.strptime(eff_time_str, "%H:%M").time()
        return datetime.combine(appt_date, end_t)
    except Exception as e:
        logger.error(f"Error parsing effective end datetime: {e}")
        return None

def _validate_date_format(date_str: str) -> bool:
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False

def _validate_time_format(time_str: str) -> bool:
    try:
        datetime.strptime(time_str, "%H:%M")
        return True
    except ValueError:
        return False

def get_kolkata_now():
    """Returns current datetime in Asia/Kolkata timezone."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Asia/Kolkata"))
    except Exception:
        try:
            import pytz
            return datetime.now(pytz.timezone("Asia/Kolkata"))
        except Exception:
            return datetime.now()

def get_providers_list(provider_type: str):
    return repo.get_providers(provider_type)

def get_provider_details(username: str, provider_type: str):
    profile = repo.get_provider_profile(username, provider_type)
    if not profile:
        return None
    availability = repo.get_provider_availability(username)
    return {
        "profile": profile,
        "availability": availability
    }

def get_available_slots(username: str, date_str: str):
    if not _validate_date_format(date_str):
        return []
    
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    now = get_kolkata_now()
    today_date = now.date()
    now_time = now.time().replace(tzinfo=None)
    
    if dt.date() < today_date:
        return []
        
    day_of_week = dt.weekday()
    is_today = (dt.date() == today_date)
    
    availability = repo.get_provider_availability(username)
    day_slots = [a for a in availability if a['day_of_week'] == day_of_week]

    if not day_slots:
        return []

    existing_appts = repo.get_appointments_for_provider_by_date(username, date_str)
    
    available_slots = []
    fmt = "%H:%M"
    
    for slot in day_slots:
        is_booked = False
        try:
            s_start = datetime.strptime(slot['start_time'], fmt)
            s_end = datetime.strptime(slot['end_time'], fmt)
            
            for appt in existing_appts:
                a_start = datetime.strptime(appt['start_time'], fmt)
                a_end = datetime.strptime(appt['end_time'], fmt)
                
                # Check for time overlap
                if max(s_start, a_start) < min(s_end, a_end):
                    is_booked = True
                    break
        except ValueError:
            # If invalid time formats exist, skip
            continue
            
        # Real-time slot validation for today's date
        if is_today and s_start.time() <= now_time:
            continue
            
        if not is_booked:
            available_slots.append(slot)

    # Sort slots by time ascending
    available_slots.sort(key=lambda x: datetime.strptime(x['start_time'], fmt))

    return available_slots

def book_appointment(student_username, provider_username, provider_type, date_str, start_time, end_time, save_preference='saved', is_anonymous=0):
    if not _validate_date_format(date_str) or not _validate_time_format(start_time) or not _validate_time_format(end_time):
        return {"success": False, "error": "Invalid date or time format."}

    if save_preference not in ['saved', 'temporary']:
        return {"success": False, "error": "Invalid conversation storage selection."}

    if is_anonymous not in [0, 1]:
        return {"success": False, "error": "Invalid identity selection."}
        
    slots = get_available_slots(provider_username, date_str)
    is_valid_slot = False
    
    fmt = "%H:%M"
    try:
        req_start = datetime.strptime(start_time, fmt)
        req_end = datetime.strptime(end_time, fmt)
        
        now = get_kolkata_now()
        today_date = now.date()
        now_time = now.time().replace(tzinfo=None)
        req_dt = datetime.strptime(date_str, "%Y-%m-%d")
        
        if req_dt.date() < today_date or (req_dt.date() == today_date and req_start.time() <= now_time):
            return {"success": False, "error": "Cannot book an appointment in the past."}
        
        for s in slots:
            s_start = datetime.strptime(s['start_time'], fmt)
            s_end = datetime.strptime(s['end_time'], fmt)
            # Requested slot must fit entirely within an available slot block
            if req_start >= s_start and req_end <= s_end:
                is_valid_slot = True
                break
    except ValueError:
        return {"success": False, "error": "Time parsing error."}
    
    if not is_valid_slot:
        return {"success": False, "error": "Slot is no longer available or invalid."}
        
    try:
        appt_id = repo.book_appointment(student_username, provider_username, provider_type, date_str, start_time, end_time, save_preference, is_anonymous)
        logger.info(f"Appointment {appt_id} created by {student_username} with {provider_username}.")
        
        # Send Notification to Provider
        from controllers.notification_service import create_notification
        create_notification(
            recipient_username=provider_username,
            title=f"New {provider_type} Appointment",
            message=f"{student_username} booked an appointment with you on {date_str} at {start_time}.",
            notification_type="appointment_booked",
            sender_username=student_username,
            reference_id=appt_id,
            action_url="/appointments/manage"
        )
        
        return {"success": True, "appointment_id": appt_id}
    except ValueError as e:
        logger.warning(f"Double booking prevented: {e}")
        return {"success": False, "error": str(e) or "This slot has already been booked. Please select another time."}
    except Exception as e:
        logger.error(f"Error booking appointment: {e}")
        return {"success": False, "error": "Internal server error."}

def update_status(appointment_id: int, status: str, requesting_username: str, role: str, meeting_link: str = "", internal_notes: str = ""):
    allowed_statuses = ["pending", "accepted", "rejected", "completed", "cancelled"]
    if status not in allowed_statuses:
        return {"success": False, "error": "Invalid status."}
        
    appt = repo.get_appointment_by_id(appointment_id)
    if not appt:
        return {"success": False, "error": "Appointment not found."}
        
    # Authorization checks
    if role != 'Admin':
        if status == 'cancelled':
            # Only the student can cancel
            if appt['student_username'] != requesting_username:
                logger.warning(f"Unauthorized cancel attempt by {requesting_username} on appt {appointment_id}")
                return {"success": False, "error": "Unauthorized. Only the student can cancel this appointment."}
        else:
            # Accept, reject, complete requires the provider
            if appt['provider_username'] != requesting_username:
                logger.warning(f"Unauthorized status update attempt by {requesting_username} on appt {appointment_id}")
                return {"success": False, "error": "Unauthorized. Only the assigned provider can update this appointment."}
            
    # Validate payload lengths to prevent abuse
    if len(meeting_link) > 255 or len(internal_notes) > 1000:
        return {"success": False, "error": "Input length exceeds limits."}
        
    repo.update_appointment_status(appointment_id, status, meeting_link, internal_notes)
    logger.info(f"Appointment {appointment_id} status updated to {status} by {requesting_username} (role: {role}).")
    
    # Synchronize Counselor Request status if provider_type is counselor
    if appt.get('provider_type', '').lower() == 'counselor':
        try:
            from db.core import get_connection
            conn = get_connection()
            c = conn.cursor()
            c.execute("""
                UPDATE counselor_requests
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE student_username = ? AND counselor_username = ? AND status IN ('pending', 'accepted')
            """, (status, appt['student_username'], appt['provider_username']))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning(f"Failed to sync counselor_requests status for appt {appointment_id}: {e}")

    # Send Notification
    from controllers.notification_service import create_notification
    
    appt_date = appt.get('appointment_date', appt.get('date', ''))
    
    if role == 'Admin':
        # Notify both Student and Provider
        # Notify Student
        create_notification(
            recipient_username=appt['student_username'],
            title=f"Appointment {status.title()}",
            message=f"Your appointment on {appt_date} at {appt['start_time']} has been marked as {status} by the administrator.",
            notification_type=f"appointment_{status}",
            sender_username=requesting_username,
            reference_id=appointment_id,
            action_url="/appointments/student"
        )
        # Notify Provider
        create_notification(
            recipient_username=appt['provider_username'],
            title=f"Appointment {status.title()}",
            message=f"The appointment for {appt['student_username']} on {appt_date} at {appt['start_time']} has been marked as {status} by the administrator.",
            notification_type=f"appointment_{status}",
            sender_username=requesting_username,
            reference_id=appointment_id,
            action_url="/appointments/manage"
        )
    else:
        if status == 'cancelled':
            # Notify provider
            create_notification(
                recipient_username=appt['provider_username'],
                title="Appointment Cancelled",
                message=f"{appt['student_username']} cancelled their appointment for {appt_date} at {appt['start_time']}.",
                notification_type="appointment_cancelled",
                sender_username=requesting_username,
                reference_id=appointment_id,
                action_url="/appointments/manage"
            )
        elif status in ['accepted', 'rejected', 'completed']:
            # Notify student
            create_notification(
                recipient_username=appt['student_username'],
                title=f"Appointment {status.title()}",
                message=f"Your appointment on {appt_date} at {appt['start_time']} was {status}.",
                notification_type=f"appointment_{status}",
                sender_username=requesting_username,
                reference_id=appointment_id,
                action_url="/appointments/student"
            )
            
            # PHASE 1 LEGACY COMPATIBILITY: Sync the mentor_requests table
            if appt['provider_type'] == 'Mentor' and status in ['accepted', 'rejected', 'completed', 'cancelled']:
                import database_manager
                import sqlite3
                from db.core import get_connection
                try:
                    conn = get_connection()
                    c = conn.cursor()
                    c.execute("""
                        UPDATE mentor_requests 
                        SET status = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE student_username = ? AND mentor_username = ? AND status IN ('pending', 'accepted')
                    """, (status, appt['student_username'], appt['provider_username']))
                    conn.commit()
                    conn.close()
                except Exception as e:
                    logger.error(f"Failed to sync mentor_requests legacy table: {e}")
            
    return {"success": True}

def get_student_dashboard_appointments(username: str):
    return repo.get_appointments_for_student(username)

def get_provider_dashboard_appointments(username: str):
    return repo.get_appointments_for_provider(username)

def set_availability(username: str, slots: list):
    for slot in slots:
        if not _validate_time_format(slot['start_time']) or not _validate_time_format(slot['end_time']):
            return {"success": False, "error": "Invalid time format in slots."}
        if slot['day_of_week'] not in range(7):
            return {"success": False, "error": "Invalid day of week."}
            
    repo.set_provider_availability(username, slots)
    logger.info(f"Availability updated for provider {username}.")
    return {"success": True}

def submit_feedback(appointment_id: int, rating: int, comments: str, requesting_username: str):
    appt = repo.get_appointment_by_id(appointment_id)
    if not appt:
        return {"success": False, "error": "Appointment not found."}
        
    # Authorization: Only the attending student can leave feedback
    if appt['student_username'] != requesting_username:
        logger.warning(f"Unauthorized feedback attempt by {requesting_username} on appt {appointment_id}")
        return {"success": False, "error": "Unauthorized. Only the student can submit feedback."}
        
    if appt['status'] != 'completed':
        return {"success": False, "error": "Feedback can only be submitted for completed appointments."}
        
    if not isinstance(rating, int) or rating < 1 or rating > 5:
        return {"success": False, "error": "Rating must be an integer between 1 and 5."}
        
    if len(comments) > 1000:
        return {"success": False, "error": "Comments are too long."}
        
    repo.add_feedback(appointment_id, rating, comments)
    logger.info(f"Feedback submitted for appointment {appointment_id} by {requesting_username}.")
    return {"success": True}

def extend_session(appointment_id: int, extended_end_time: str, requesting_username: str, role: str):
    if not _validate_time_format(extended_end_time):
        return {"success": False, "error": "Invalid time format for extension."}

    appt = repo.get_appointment_by_id(appointment_id)
    if not appt:
        return {"success": False, "error": "Appointment not found."}

    # Authorization & ownership checks: strictly role Counselor and assigned provider
    if role != 'Counselor':
        return {"success": False, "error": "Unauthorized. Only role Counselor can extend counseling sessions."}

    if appt['provider_username'] != requesting_username:
        logger.warning(f"Unauthorized extend attempt by {requesting_username} on appt {appointment_id}")
        return {"success": False, "error": "Unauthorized. Only the assigned counselor can extend this session."}

    if appt['status'] != 'accepted':
        return {"success": False, "error": "Only active accepted appointments can be extended."}

    # Check that conversation exists and is not ended
    from db.chat_repository import get_conversation_by_appointment_id
    conv = get_conversation_by_appointment_id(appointment_id)
    if not conv:
        return {"success": False, "error": "Unauthorized. Conversation session does not exist for this appointment."}
    if conv.get('session_ended'):
        return {"success": False, "error": "Cannot extend a session that has already been ended."}

    # Validate active time window: appointment_start_datetime <= current_datetime < effective_session_end_datetime
    now = get_kolkata_now().replace(tzinfo=None)
    
    try:
        appt_date = datetime.strptime(appt["appointment_date"], "%Y-%m-%d").date()
        start_t = datetime.strptime(appt["start_time"], "%H:%M").time()
        start_dt = datetime.combine(appt_date, start_t)
    except Exception as e:
        logger.error(f"Error parsing appointment start datetime: {e}")
        return {"success": False, "error": "Invalid appointment date or start time."}

    if now < start_dt:
        return {"success": False, "error": "Session cannot be extended before its scheduled start time."}

    eff_end_dt = get_effective_end_datetime(appt)
    if not eff_end_dt or now >= eff_end_dt:
        return {"success": False, "error": "Session end time has already passed and cannot be extended."}

    fmt = "%H:%M"
    req_ext_t = datetime.strptime(extended_end_time, fmt)
    curr_eff_t = datetime.strptime(get_effective_end_time(appt), fmt)

    if req_ext_t <= curr_eff_t:
        return {"success": False, "error": f"Extended time must be later than current session end time ({get_effective_end_time(appt)})."}

    # Find nearest blocking appointment start time for the same provider on the same date
    next_start_str = repo.get_next_blocking_appointment_start(
        appt['provider_username'],
        appt['appointment_date'],
        appt['start_time'],
        appointment_id
    )

    if next_start_str:
        next_start_t = datetime.strptime(next_start_str, fmt)
        if req_ext_t > next_start_t:
            return {
                "success": False,
                "error": f"Session cannot be extended beyond {next_start_str} because another appointment is scheduled."
            }

    # Update extended_end_time in database
    repo.update_extended_end_time(appointment_id, extended_end_time)
    logger.info(f"Appointment {appointment_id} session extended to {extended_end_time} by {requesting_username}")
    return {"success": True, "extended_end_time": extended_end_time}

def cleanup_stale_appointments():
    """
    Query-time cleanup function.
    Finds all active 'accepted' appointments whose effective end time + grace period (15 mins) has passed.
    Safely transitions them to completed status and marks their conversations ended (if conversation exists).
    """
    now = get_kolkata_now().replace(tzinfo=None)
    conn = repo.get_connection()
    c = conn.cursor()
    
    c.execute("SELECT * FROM appointments WHERE status = 'accepted'")
    accepted_appts = [dict(r) for r in c.fetchall()]
    conn.close()

    for appt in accepted_appts:
        eff_end_dt = get_effective_end_datetime(appt)
        if not eff_end_dt:
            continue
            
        stale_threshold = eff_end_dt + timedelta(minutes=SESSION_GRACE_PERIOD_MINUTES)
        if now >= stale_threshold:
            # Stale session detected!
            appt_id = appt['id']
            from db.chat_repository import get_conversation_by_appointment_id
            conv = get_conversation_by_appointment_id(appt_id)
            if conv and not conv.get('session_ended'):
                # Case B / Case C: Use existing end_session logic
                from controllers.chat_service import end_session
                end_session(conv['id'], appt['provider_username'])
            else:
                # Case A: No active conversation row or already ended conversation
                repo.update_appointment_status(appt_id, 'completed')
                if (appt.get('provider_type') or '').lower() == 'counselor':
                    try:
                        conn_sync = repo.get_connection()
                        c_sync = conn_sync.cursor()
                        c_sync.execute("""
                            UPDATE counselor_requests
                            SET status = 'completed', updated_at = CURRENT_TIMESTAMP
                            WHERE student_username = ? AND counselor_username = ? AND status IN ('pending', 'accepted')
                        """, (appt['student_username'], appt['provider_username']))
                        conn_sync.commit()
                        conn_sync.close()
                    except Exception as e:
                        logger.warning(f"Failed to sync counselor_requests for stale appt {appt_id}: {e}")
