"""
EduMinds AI – AI Engine Facade
Backward-compatible facade over the modular ai/ package.
"""
from ai.emotion_detector import get_emotion_from_text, HF_AVAILABLE
from ai.counselor_module.chat_engine import _CRISIS_KEYWORDS, detect_emotion, is_crisis
from ai.prompts import COUNSELOR_SYSTEM, MENTOR_SYSTEM
from ai.retrieval import rag_retrieve_multi, _smart_mentor
from ai.analytics import analyze_mood_data, analyze_mood_trend
from ai.engine import (
    get_counselor_response, get_mentor_response,
    smart_counselor_response, smart_mentor_response
)
