from db.user_repository import get_user_stats
from db.profile_repository import get_profile, update_profile
from db.mood_repository import get_mood_history, log_mood
from db.chat_repository import get_ai_chat_history, save_ai_chat, clear_ai_chat_history, get_human_chat, send_human_chat
from db.request_repository import get_student_request_status, create_counselor_request
from db.resource_repository import get_all_resources
from db.mentor_repository import get_all_mentors, find_mentor
from ai.engine import smart_counselor_response, smart_mentor_response
from ai.analytics import analyze_mood_trend

class StudentController:
    def __init__(self, username):
        self.username = username

    def get_profile(self):
        return get_profile(self.username) or {}

    def update_profile(self, name, skill, bio="", email="", department="", year=""):
        update_profile(self.username, name, skill, bio=bio, email=email, department=department, year=year)

    def get_user_stats(self):
        return get_user_stats(self.username)

    def get_mood_history(self, limit=14):
        return get_mood_history(self.username, limit)

    def log_mood(self, mood, note="", emotion=""):
        log_mood(self.username, mood, note, emotion)

    def analyze_mood_trend(self, mood_logs):
        return analyze_mood_trend(mood_logs)

    def get_ai_chat_history(self, chat_type="counselor", limit=20):
        return get_ai_chat_history(self.username, chat_type, limit)

    def save_ai_chat(self, role, message, chat_type="counselor", save_history=True):
        save_ai_chat(self.username, role, message, chat_type, save_history)

    def clear_ai_chat_history(self, chat_type="counselor"):
        clear_ai_chat_history(self.username, chat_type)

    def generate_counselor_response(self, text):
        return smart_counselor_response(text)

    def generate_mentor_response(self, text):
        return smart_mentor_response(text)

    def get_resources(self):
        return get_all_resources()

    def get_mentors(self, query=None):
        if query:
            return find_mentor(query)
        return get_all_mentors()

    def get_counselor_request_status(self):
        return get_student_request_status(self.username)

    def create_counselor_request(self):
        return create_counselor_request(self.username)

    def send_human_chat(self, request_id, text):
        send_human_chat(request_id, self.username, text)

    def get_human_chat(self, request_id):
        return get_human_chat(request_id)
