"""
EduMinds AI - AI Risk Assessment Engine
Analyzes AI Counselor conversations for risk levels, emotions, and escalation needs.
"""
import logging

logger = logging.getLogger(__name__)

def analyze_conversation(messages: list) -> dict:
    """
    Analyzes a conversation and returns a structured risk assessment object.
    
    Args:
        messages: List of conversation message dictionaries.
        
    Returns:
        dict: The structured risk assessment containing:
            - risk_level: str (LOW | MEDIUM | HIGH)
            - primary_concern: str
            - emotion: str
            - confidence: int
            - recommended_human_counselor: bool
    """
    # Ensure there are messages to analyze
    if not messages:
        return {
            "risk_level": "LOW",
            "primary_concern": "General Support",
            "emotion": "Neutral",
            "confidence": 60,
            "recommended_human_counselor": False
        }

    # Analyze only the latest student message
    latest_message = messages[-1]
    
    # Handle both string messages and dictionary objects (e.g. {"role": "user", "content": "..."})
    content = (latest_message.get("content") or latest_message.get("message") or "") if isinstance(latest_message, dict) else str(latest_message)
    content_lower = content.lower()
    
    # 1. IMMEDIATE SAFETY PATH (CRISIS)
    high_risk_keywords = [
        "self harm", "suicide", "kill myself", 
        "don't want to live", "end my life", "take my life", "hopeless"
    ]
    if any(keyword in content_lower for keyword in high_risk_keywords):
        return {
            "risk_level": "HIGH",
            "primary_concern": "Crisis Support",
            "emotion": "Distressed",
            "confidence": 100,
            "recommended_human_counselor": True,
            "distress_score": 100
        }

    # 2. GRADUAL DISTRESS ACCUMULATOR
    # Analyze only the last 10 USER messages to calculate the bounded score (0-100)
    user_messages = [
        (msg.get("content") or msg.get("message") or "") if isinstance(msg, dict) else str(msg)
        for msg in messages
        if isinstance(msg, dict) and msg.get("role") == "user"
    ][-10:]
    
    def is_negated(text: str, keyword: str) -> bool:
        import re
        kw_esc = re.escape(keyword)
        # Check prefix negation (e.g. not stressed, don't feel anxious, no longer overwhelmed)
        prefix_pattern = r"\b(not|don'?t|dont|never|no|without|stop|less|no\s+longer|no\s+more)\b\s+(?:[a-zA-Z']+\s+){0,2}" + kw_esc
        if re.search(prefix_pattern, text):
            return True
        # Check suffix negation (e.g. stressed anymore, worried resolved, etc.)
        suffix_pattern = kw_esc + r"\s+(?:[a-zA-Z']+\s+){0,2}\b(anymore|gone|resolved|cleared|over|away)\b"
        if re.search(suffix_pattern, text):
            return True
        return False

    distress_score = 0
    
    mild_signals = ["stress", "stressed", "nervous", "worried"]
    moderate_signals = ["sad", "lonely", "anxious", "down", "upset"]
    high_signals = ["overwhelmed", "can't cope", "exhausted", "too much", "burnout"]
    protective_signals = ["managing", "okay", "fine", "enjoying", "better", "doing well"]
    
    for msg_content in user_messages:
        msg_lower = msg_content.lower()
        score_change = -10 # Natural decay for neutral/positive messages
        
        # Check protective first, they negate distress
        if any(keyword in msg_lower for keyword in protective_signals):
            score_change = -30
        elif any(keyword in msg_lower and not is_negated(msg_lower, keyword) for keyword in high_signals):
            score_change = 40
        elif any(keyword in msg_lower and not is_negated(msg_lower, keyword) for keyword in moderate_signals):
            score_change = 25
        elif any(keyword in msg_lower and not is_negated(msg_lower, keyword) for keyword in mild_signals):
            score_change = 15
            
        distress_score = max(0, min(100, distress_score + score_change))

    # Evaluate against thresholds
    if distress_score >= 70:
        return {
            "risk_level": "MEDIUM",
            "primary_concern": "Emotional Support",
            "emotion": "Stressed",
            "confidence": 85,
            "recommended_human_counselor": True,
            "distress_score": distress_score
        }
    elif distress_score >= 50:
        return {
            "risk_level": "LOW",
            "primary_concern": "Emotional Support",
            "emotion": "Stressed",
            "confidence": 75,
            "recommended_human_counselor": True,
            "distress_score": distress_score
        }
    
    return {
        "risk_level": "LOW",
        "primary_concern": "General Support",
        "emotion": "Neutral",
        "confidence": 60,
        "recommended_human_counselor": False,
        "distress_score": distress_score
    }

def generate_conversation_summary(messages: list, risk_level: str = "LOW") -> dict:
    """
    Generates a professional, objective, and supportive summary of the conversation.
    Currently uses rule-based placeholder logic.
    """
    import datetime
    
    return {
        "summary": "The student discussed academic pressure and is seeking guidance to better manage current challenges.",
        "key_concerns": [
            "Academic pressure",
            "Exam preparation",
            "Time management"
        ],
        "risk_level": risk_level,
        "generated_at": datetime.datetime.utcnow().isoformat()
    }
