"""
camera_emotion.py  --  Gemini Vision Live Edition
===================================================
Replaces DeepFace with Gemini Vision API for intelligent, 
responsive, and human-like facial emotion analysis.

Features:
  Step 1 & 2 — Live frame capture to Gemini 1.5 Flash Vision.
  Step 3     — Safe JSON parsing with fallback to Calm.
  Step 4     — Maps output to 7 specific live UI emojis.
  Step 5     — 3-frame smoothing to prevent flickering.
"""

import base64
import json
import os
import io
from collections import deque, Counter

# ---------------------------------------------------------------------------
# Shared state
# ---------------------------------------------------------------------------
CURRENT_EMOTION = "Calm 😌"
CURRENT_EMOTION_DATA = {
    "label":       "Calm 😌",
    "confidence":  0,
    "top_emotions": {},
    "face_detected": False,
    "status":      "No face detected",
}

# 3-frame smoothing history (Step 5) - allows live responsive updates
_emotion_history: deque = deque(maxlen=3)

# Last chat text for text-assist (legacy hook, keeping variable for safety if needed)
_last_chat_text: str = ""

def get_current_emotion() -> str:
    return CURRENT_EMOTION

def get_current_emotion_data() -> dict:
    return CURRENT_EMOTION_DATA

def set_chat_text(text: str):
    global _last_chat_text
    _last_chat_text = text.lower()


# ---------------------------------------------------------------------------
# Step 4 — UI Mapping
# ---------------------------------------------------------------------------

_EMOJI_MAP = {
    "Happy": "Happy 🙂",
    "Calm": "Calm 😌",
    "Nervous": "Nervous 😰",
    "Sad": "Sad 😢",
    "Excited": "Excited 🤩",
    "Frustrated": "Frustrated 😤",
    "Surprised": "Surprised 😲"
}

def map_emotion(label: str) -> str:
    # Capitalize for dictionary matching
    label = label.strip().capitalize()
    return _EMOJI_MAP.get(label, "Calm 😌")


# ---------------------------------------------------------------------------
# Step 5 — Smoothing
# ---------------------------------------------------------------------------

def _smooth_and_update(label: str, confidence: int, reason: str) -> dict:
    global CURRENT_EMOTION, CURRENT_EMOTION_DATA

    mapped_label = map_emotion(label)
    
    # Snap instantly to a strong non-calm emotion
    if mapped_label != "Calm 😌" and confidence > 50:
        _emotion_history.clear()

    _emotion_history.append(mapped_label)
    smoothed = Counter(_emotion_history).most_common(1)[0][0]

    data = {
        "label":        smoothed,
        "confidence":   confidence,
        "top_emotions": {label.capitalize(): confidence}, # Format for UI bar chart
        "face_detected": True,
        "status":       "Face detected",
        "reason":       reason
    }
    
    CURRENT_EMOTION = smoothed
    CURRENT_EMOTION_DATA = data
    return data


# ---------------------------------------------------------------------------
# Step 2 & 3 — Gemini Vision Analysis
# ---------------------------------------------------------------------------

_gemini_configured = False
_vision_model = None

def _init_gemini():
    global _gemini_configured, _vision_model
    if not _gemini_configured:
        import google.generativeai as genai
        from dotenv import load_dotenv
        load_dotenv()
        
        api_key = os.getenv("GEMINI_API_KEY")
        if api_key:
            genai.configure(api_key=api_key)
            _vision_model = genai.GenerativeModel("gemini-2.0-flash")
            _gemini_configured = True
        else:
            print("[EmotionDetector] Warning: GEMINI_API_KEY not found.")

def _analyze_with_gemini(pil_img) -> dict:
    """Send image to Gemini and parse JSON."""
    _init_gemini()
    
    if not _vision_model:
        return {"emotion": "Calm", "confidence": 0, "reason": "API Key missing"}
        
    prompt = (
        "Analyze the facial expression in this image.\n"
        "Choose ONLY one emotion from: Happy, Calm, Nervous, Sad, Excited, Frustrated, Surprised.\n"
        "Return JSON only:\n"
        "{\n"
        "  \"emotion\": \"...\",\n"
        "  \"confidence\": 0-100,\n"
        "  \"reason\": \"short reason\"\n"
        "}"
    )

    try:
        response = _vision_model.generate_content([prompt, pil_img])
        text = response.text.strip()
        
        # Clean up possible markdown formatting
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
            
        data = json.loads(text.strip())
        return data
        
    except Exception as exc:
        err_msg = str(exc)
        print(f"[EmotionDetector] Gemini API/Parsing error: {err_msg}")
        if "429" in err_msg or "quota" in err_msg.lower():
            return {"emotion": "Calm", "confidence": 0, "reason": "API Quota Exceeded"}
        return {"emotion": "Calm", "confidence": 0, "reason": "Failed to parse"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_from_base64(b64_string: str, text_hint: str = "") -> dict:
    """Decode base64 to PIL Image and analyze with Gemini."""
    if text_hint:
        set_chat_text(text_hint)
        
    if "," in b64_string:
        b64_string = b64_string.split(",", 1)[1]
        
    try:
        from PIL import Image
        image_bytes = base64.b64decode(b64_string)
        pil_img = Image.open(io.BytesIO(image_bytes))
        
        # Convert to RGB if needed
        if pil_img.mode != 'RGB':
            pil_img = pil_img.convert('RGB')
            
        # Optional: resize down to save bandwidth if it's very large, 
        # but UI already resizes via canvas.
        
        result = _analyze_with_gemini(pil_img)
        
        emotion = result.get("emotion", "Calm")
        confidence = result.get("confidence", 0)
        reason = result.get("reason", "")
        
        # Pass quota error to the UI
        data = _smooth_and_update(emotion, confidence, reason)
        if reason == "API Quota Exceeded":
            data["status"] = "Gemini Quota Exceeded ⚠️"
            data["face_detected"] = False
            
        return data
        
    except Exception as exc:
        print(f"[EmotionDetector] Base64/Image error: {exc}")
        return {"label": "Calm 😌", "confidence": 0,
                "top_emotions": {}, "face_detected": False,
                "status": "No face detected"}


def detect_from_image(file_path: str) -> dict:
    """Analyze a local file."""
    try:
        from PIL import Image
        pil_img = Image.open(file_path)
        if pil_img.mode != 'RGB':
            pil_img = pil_img.convert('RGB')
            
        result = _analyze_with_gemini(pil_img)
        return _smooth_and_update(
            result.get("emotion", "Calm"), 
            result.get("confidence", 0),
            result.get("reason", "")
        )
    except Exception as exc:
        print(f"[EmotionDetector] File error: {exc}")
        return {"label": "Calm 😌", "confidence": 0,
                "top_emotions": {}, "face_detected": False,
                "status": "No face detected"}


# Note: start_camera_preview (live cv2 window) is removed or mocked as 
# the web UI handles the camera exclusively via detect_from_base64 now.
def start_camera_preview(stop_flag: dict) -> None:
    print("[EmotionDetector] start_camera_preview is deprecated with Gemini Vision backend.")
