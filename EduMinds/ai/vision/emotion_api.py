"""
emotion_api.py  --  Live Edition
----------------------------------
POST /api/emotion
  Body:  { "image": "<base64 data-URI>", "text_hint": "..." }
  Response: { "emotion", "confidence", "top_emotions", "face_detected", "status", "cached" }

Changes from Demo-Stable edition:
  - Rate limit dropped from 3s to 1.5s (frontend sends every 2s, must not block)
  - Returns FRESH analysis on every non-rate-limited call (no stale cache lock)
  - Rate-limited responses clearly flagged with cached=True but still return last known data
"""

import time
from flask import Blueprint, jsonify, request

from web.routes.auth import login_required

emotion_api_bp = Blueprint("emotion_api", __name__, url_prefix="/api")

# Rate limit: 1.5s between real analyses per user
# Frontend sends every 2s → first call analysed, second may be cached, third fresh again
_MIN_INTERVAL_SECONDS = 1.5
_last_called: dict[str, float] = {}


def _is_rate_limited(username: str) -> bool:
    now = time.monotonic()
    last = _last_called.get(username, 0.0)
    if now - last < _MIN_INTERVAL_SECONDS:
        return True
    _last_called[username] = now
    return False


_EMPTY = {
    "label": "Calm 😌",
    "confidence": 0,
    "top_emotions": {},
    "face_detected": False,
    "status": "No face detected",
}


@emotion_api_bp.route("/emotion", methods=["POST"])
@login_required(role="Student")
def detect_emotion_from_frame():
    from flask import session
    username = session.get("username", "anonymous")

    payload   = request.get_json(silent=True) or {}
    b64_image = (payload.get("image")     or "").strip()
    text_hint = (payload.get("text_hint") or "").strip()

    if not b64_image:
        return jsonify({"error": "missing 'image' field"}), 400

    # Rate-limited → return last known result so UI doesn't blank out
    if _is_rate_limited(username):
        try:
            from ai.vision import camera_emotion
            cached = camera_emotion.get_current_emotion_data()
        except Exception:
            cached = _EMPTY
        return jsonify({
            "emotion":       cached.get("label",       "Calm 😌"),
            "confidence":    cached.get("confidence",  0),
            "top_emotions":  cached.get("top_emotions",{}),
            "face_detected": cached.get("face_detected", False),
            "status":        cached.get("status",      ""),
            "cached":        True,
        })

    # Fresh analysis — always run DeepFace on the NEW frame
    result = dict(_EMPTY)
    try:
        from ai.vision import camera_emotion
        result = camera_emotion.detect_from_base64(b64_image, text_hint=text_hint)
    except Exception as exc:
        print(f"[EmotionAPI] Detection error: {exc}")

    return jsonify({
        "emotion":       result.get("label",        "Calm 😌"),
        "confidence":    result.get("confidence",   0),
        "top_emotions":  result.get("top_emotions", {}),
        "face_detected": result.get("face_detected",False),
        "status":        result.get("status",       ""),
        "cached":        False,
    })
