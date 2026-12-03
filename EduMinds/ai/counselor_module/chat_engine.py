"""
EduMinds AI – Counselor Module: Chat Engine
Generates empathetic AI responses and performs keyword-based sentiment analysis.
"""
import os
import random
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

# Try to reuse the project's existing ai_engine counselor logic
try:
    import ai_engine as _ae
    _AE_AVAILABLE = True
except Exception:
    _AE_AVAILABLE = False

_EMOTION_PATTERNS = {
    "sadness": ["sad","cry","crying","depressed","depression","down","upset","unhappy",
                "hopeless","worthless","grief","heartbroken","lonely","empty","devastated"],
    "anxiety": ["anxious","anxiety","panic","nervous","worried","stressed","stress",
                "overwhelmed","scared","tense","restless","exam pressure","deadline"],
    "anger":   ["angry","anger","frustrated","frustration","irritated","rage","furious",
                "mad","annoyed","resentful","unfair"],
    "joy":     ["happy","great","amazing","good","excited","wonderful","awesome",
                "grateful","glad","cheerful","elated","thrilled"],
    "fear":    ["afraid","scared","terror","terrified","frightened","petrified","danger"],
    "stress":  ["burnout","exhausted","overwhelmed","too much","no sleep","cant cope",
                "can't cope","pressure","assignments","exams","failing","drowning"],
    "loneliness": ["alone","lonely","isolated","no friends","nobody cares","left out",
                   "ignored","invisible","unwanted"],
}

_STRESS_WEIGHT = {
    "sadness": 6.0, "anxiety": 7.5, "anger": 5.5, "fear": 7.0,
    "stress": 8.0, "loneliness": 5.0, "joy": -2.0, "neutral": 0.0,
}

LEVEL_1_KEYWORDS = [
    "i'm exhausted", "im exhausted",
    "everything is too much", "everything is to much",
    "i can't cope", "i cant cope",
    "i'm overwhelmed", "im overwhelmed",
    "i'm done with everything", "im done with everything"
]

LEVEL_2_KEYWORDS = [
    "everyone would be better without me",
    "life isn't worth it", "life isnt worth it",
    "i wish i could disappear",
    "i don't see a reason to keep going", "i dont see a reason to keep going",
    "i feel hopeless",
    "i have no reason to live"
]

LEVEL_3_KEYWORDS = [
    "i don't want to live anymore", "i dont want to live anymore",
    "i want to end my life",
    "i want to kill myself",
    "i can't go on", "i cant go on",
    "suicide", "suicidal", "kill myself", "self harm", "self-harm",
    "hurt myself", "no reason to live", "ending it all", "better off dead",
    "i want everything to end", "take my life"
]

EXTERNAL_DANGER_KEYWORDS = [
    "might get killed", "threatening to kill me",
    "trying to hurt me", "in immediate danger",
    "someone is coming after me", "someone may hurt me",
    "fear for my life", "someone is going to kill me"
]

def get_keyword_severity(text: str) -> int:
    tl = text.lower()
    if any(kw in tl for kw in EXTERNAL_DANGER_KEYWORDS):
        return 4
    if any(kw in tl for kw in LEVEL_3_KEYWORDS):
        return 3
    if any(kw in tl for kw in LEVEL_2_KEYWORDS):
        return 2
    if any(kw in tl for kw in LEVEL_1_KEYWORDS):
        return 1
    return 0

# Legacy variables for backward compatibility in web/routes/student.py
_CRISIS_KEYWORDS = LEVEL_3_KEYWORDS + LEVEL_2_KEYWORDS + LEVEL_1_KEYWORDS

def is_crisis(text: str) -> bool:
    tl = text.lower()
    return any(kw in tl for kw in _CRISIS_KEYWORDS)


_FALLBACKS = {
    "anxiety": ["Anxiety can make everything feel urgent. What's triggering the most worry right now?",
                "When your mind won't stop racing, it drains everything. Have you been sleeping okay?"],
    "stress":  ["You have a lot on your plate. Which part feels most overwhelming?",
                "Stress at this level is worth talking about. Is this mostly academic or personal?"],
    "sadness": ["What you're feeling is completely valid. How long have you been feeling this way?",
                "It takes courage to open up. What's been weighing on you the most?"],
    "anger":   ["That frustration sounds valid. Can you tell me more about what sparked this?"],
    "joy":     ["It's great to hear some positivity! What's been making things feel good?"],
    "loneliness": ["Feeling alone is hard. Have you been able to connect with anyone recently?",
                   "Loneliness during studies is more common than people admit. What does your day look like?"],
    "neutral": ["Thanks for reaching out — this is a safe space. What's on your mind?",
                "I'm here and listening. Tell me more about what's going on."],
}

_COUNSELOR_SYSTEM = (
    "You are EduMinds, a warm, empathetic AI mental health counselor for university students in India. "
    "Your role: listen deeply, validate emotions, offer practical coping strategies. "
    "Always acknowledge the student's feeling first before giving any advice. "
    "Ask one gentle follow-up question. Keep responses to 3-4 sentences. "
    "Never dismiss, minimize, or rush past their emotion. "
    "Everything shared is confidential and non-judgmental."
)


def is_negated(text: str, keyword: str) -> bool:
    import re
    kw_esc = re.escape(keyword)
    # Check if keyword is preceded by negation within 2 intermediate words
    prefix_pattern = r"\b(not|don'?t|dont|never|no|without|stop|less|no\s+longer|no\s+more)\b\s+(?:[a-zA-Z']+\s+){0,2}" + kw_esc
    if re.search(prefix_pattern, text):
        return True
    # Check if keyword is followed by recovery indicator within 2 intermediate words
    suffix_pattern = kw_esc + r"\s+(?:[a-zA-Z']+\s+){0,2}\b(anymore|gone|resolved|cleared|over|away)\b"
    if re.search(suffix_pattern, text):
        return True
    return False

def detect_emotion(text: str):
    tl = text.lower()
    
    # Check if there is any negated core feeling in the text
    core_feelings = ["anxious", "anxiety", "stressed", "stress", "worried", "worry", "sad", "depressed", "overwhelmed", "angry", "frustrated", "lonely"]
    has_negated_feeling = any(f in tl and is_negated(tl, f) for f in core_feelings)
    
    scores = {}
    for emotion, kws in _EMOTION_PATTERNS.items():
        hits = 0
        for kw in kws:
            if kw in tl:
                # If a core feeling is negated, also ignore generic topics to prevent false positives
                if has_negated_feeling and kw in ["exams", "assignments", "deadline", "pressure", "exam pressure"]:
                    continue
                if not is_negated(tl, kw):
                    hits += 1
        if hits:
            scores[emotion] = hits
    if not scores:
        return "neutral", 0.50
    best = max(scores, key=lambda k: scores[k])
    total = sum(scores.values())
    conf = min(0.55 + (scores[best] / max(total, 1)) * 0.35, 0.99)
    return best, round(conf, 3)


def compute_stress_score(messages: list) -> float:
    user_msgs = [m for m in messages if m.get("role") == "user"][-10:]
    if not user_msgs:
        return 0.0
    wsum, wtotal = 0.0, 0.0
    for i, msg in enumerate(user_msgs):
        w = (i + 1) / len(user_msgs)
        em, conf = detect_emotion(msg.get("message", msg.get("content", "")))
        wsum += w * _STRESS_WEIGHT.get(em, 0.0) * conf
        wtotal += w
    return min(max(round(wsum / wtotal, 2) if wtotal else 0.0, 0.0), 10.0)


def classify_stress(score: float) -> str:
    if score >= 7.5:
        return "HIGH"
    if score >= 4.5:
        return "MEDIUM"
    return "LOW"


def get_response(user_text: str, history: list = None, emotion: str = None, memory: dict = None) -> dict:
    """Generate counselor reply + sentiment analysis."""
    history = history or []

    # Setup for logging
    import logging
    crisis_logger = logging.getLogger("crisis_pipeline")

    # Layer 1: Keyword match & severity
    keyword_severity = get_keyword_severity(user_text)
    layer1_match = (keyword_severity > 0)

    if not emotion:
        emotion, confidence = detect_emotion(user_text)
    else:
        _, confidence = detect_emotion(user_text)

    all_msgs = history + [{"role": "user", "message": user_text}]

    # Layer 2: Risk score threshold
    stress_score = compute_stress_score(all_msgs)
    stress_cat = classify_stress(stress_score)
    layer2_match = False  # Removed to prevent ordinary stress from triggering crisis

    crisis = layer1_match or layer2_match

    llm_classification = "Not Run"
    severity = keyword_severity

    if layer2_match and severity == 0:
        severity = 1  # Default to Level 1 if only triggered by risk score

    # Layer 3: LLM Intent Classification
    if not crisis and _AE_AVAILABLE:
        try:
            from ai.ai_service import ai_service
            if ai_service.is_available():
                prompt = f"Analyze this message: '{user_text}'. Classify the risk as 'HIGH' (suicidal/self-harm/external danger), 'MEDIUM' (hopelessness), or 'LOW' (normal). Answer strictly with one word: 'HIGH', 'MEDIUM', or 'LOW'."
                intent = ai_service.generate(prompt, max_tokens=150, temperature=0.0)
                if intent:
                    intent = intent.strip().upper()
                    llm_classification = intent
                    if "HIGH" in intent:
                        crisis = True
                        severity = 3
                    elif "MEDIUM" in intent:
                        # MEDIUM risk is handled by the Gradual Distress Accumulator
                        pass
        except Exception:
            pass

    if crisis:
        crisis_logger.info(f"[Crisis] Keyword Match: {layer1_match}")
        crisis_logger.info(f"[Crisis] Risk Score: {stress_score}")
        crisis_logger.info(f"[Crisis] LLM Classification: {llm_classification}")
        crisis_logger.info(f"[Crisis] Severity Level: {severity}")
        crisis_logger.info("[Crisis] Crisis Active")
        if memory:
            crisis_logger.info("[Crisis] Memory Preserved")

    # Check for recovery: If no crisis now, but history had high stress
    if not crisis and history:
        # Check if the immediate previous message was high stress
        prev_user_msgs = [m for m in history if m.get("role") == "user"]
        if prev_user_msgs:
            # We can't perfectly know if it was a 'crisis', but we know if it was high stress
            # We'll just rely on the stress moving average dropping below 8.0
            if compute_stress_score(history + [{"role": "user", "message": prev_user_msgs[-1]["message"]}]) >= 8.0:
                 # It was high before, but now the new message brought it down!
                 crisis_logger.info("[Crisis] Crisis Recovered")

    reply = None

    # 1. Reuse existing ai_engine counselor response
    if _AE_AVAILABLE:
        try:
            reply = _ae.get_counselor_response(user_text, emotion, history=history, memory=memory, crisis_detected=crisis, crisis_severity=severity if crisis else 0)
        except Exception as e:
            print(f"Exception in get_counselor_response: {e}")
            pass

    # 3. Rule-based fallback
    if not reply:
        pool = _FALLBACKS.get(emotion, _FALLBACKS["neutral"])
        import random
        reply = random.choice(pool)

    return {
        "reply": reply,
        "emotion": emotion,
        "confidence": confidence,
        "stress_score": stress_score,
        "stress_category": stress_cat,
        "crisis": crisis,
        "crisis_severity": severity if crisis else 0
    }
