"""
EduMinds AI – Database Manager Facade
Acts as a backward-compatible facade over the modular db/ repositories.
"""
from db.core import get_connection, hash_password, init_db
from db.user_repository import (
    register_user, verify_user, get_all_users, toggle_user_active,
    delete_user, get_dashboard_counts, get_admin_stats, clean_role_data,
    get_all_counselors, get_user_by_email, create_password_reset,
    verify_password_reset_token, reset_user_password,
    create_password_reset_otp, verify_password_reset_otp,
    reset_password_with_otp_session, verify_user_for_reset,
    check_login_lockout, record_login_attempt, clear_failed_login_attempts,
    approve_user, reject_user, get_user_approval_status
)
from db.profile_repository import get_profile, update_profile
from db.mood_repository import log_mood, get_mood_history, get_user_stats
from db.chat_repository import (
    save_ai_chat, get_ai_chat_history, clear_ai_chat_history,
    send_human_chat, get_human_chat, get_ai_tutor_sessions, get_ai_chat_by_session
)
from db.request_repository import (
    create_counselor_request, get_pending_requests, get_counselor_requests,
    accept_request, reject_request, get_student_request_status,
    create_counselor_request_to, get_student_requests_all, get_request_by_id
)
from db.resource_repository import get_all_resources, add_resource, delete_resource
from db.mentor_repository import (
    get_all_mentors, find_mentor, create_mentor_request,
    get_student_mentor_requests, get_pending_mentor_requests,
    get_mentor_accepted_requests, accept_mentor_request,
    reject_mentor_request, get_mentor_request_by_id
)
from db.academic_repository import (
    get_academic_memory, update_academic_memory, create_student_goal,
    get_student_goals, update_goal_status, save_study_plan, get_latest_study_plan,
    create_mentor_session, get_mentor_session, get_latest_mentor_session,
    update_mentor_session_messages, prune_mentor_sessions, get_all_mentor_sessions,
    update_mentor_session_title
)
from db.learning_profile_repository import (
    create_learning_profile, get_learning_profile, update_learning_profile,
    ensure_learning_profile_exists, record_learning_signal, update_mastery,
    record_student_preference, analyze_response
)
from db.live_session_repository import (
    create_live_session, get_live_session_by_meeting_id, get_live_session_by_id,
    update_live_session_status, add_session_participant, update_participant_status,
    get_session_participants, get_session_participant, get_student_invited_sessions,
    get_mentor_sessions, save_live_session_message, get_live_session_messages
)