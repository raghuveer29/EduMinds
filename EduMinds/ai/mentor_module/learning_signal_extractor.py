"""
EduMinds AI – Learning Signal Extractor  (Sprint 5.2.1 / 5.2.1.1)
==================================================================
Silently extracts structured Learning Signals from a single
Mentor conversation turn (student message + mentor response).

IMPORTANT CONTRACT
------------------
* This module NEVER raises an exception to its caller.
* If extraction fails for any reason, `extract_learning_signal`
  returns None and logs a warning.  The Mentor reply is unaffected.
* This module does NOT read or write the Learning Profile.
* This module does NOT modify any Mentor behaviour.

Signal Fields  (Sprint 5.2.1)
------------------------------
  topic               – Subject area discussed (e.g. "DBMS", "Python")
  intent              – Student's intent (Explain / Teach / Quiz / ...)
  difficulty          – Perceived level (Easy / Medium / Advanced)
  response_preference – Desired style (Short / Detailed / Step-by-step)
  requested_example   – 0/1 flag
  requested_code      – 0/1 flag
  requested_quiz      – 0/1 flag
  requested_exam_mode – 0/1 flag
  follow_up           – 0/1 flag (message is a follow-up question)
  confidence          – Student's apparent confidence (Low / Medium / High)

Metadata Fields  (Sprint 5.2.1.1)
-----------------------------------
  signal_version  – Schema version integer from SIGNAL_VERSION constant
  extractor_model – Active AI model name at extraction time
  source          – Origin of the signal (default: "mentor_chat")
"""

import re
import json
import logging
from ai.ai_service import ai_service
from ai.mentor_module.learning_signal_constants import (
    SIGNAL_VERSION,
    DEFAULT_SOURCE,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Extraction prompt
# ---------------------------------------------------------------------------

_EXTRACTION_SYSTEM = """You are a Learning Signal Extraction Assistant for an AI educational platform.

Your job: analyse ONE student message and the corresponding AI Mentor response, then output a single JSON object describing what you observed.

STRICT OUTPUT RULES:
- Output ONLY a valid JSON object. No explanation, no markdown fences, no extra text.
- All keys must always be present, even if the value is empty or 0.
- Do NOT invent data. Only extract what is clearly present or strongly implied.

JSON SCHEMA (output EXACTLY this structure):
{
  "topic": "<Subject area, e.g. DBMS / Normalization / Python / SQL / Cloud Computing / or empty string>",
  "intent": "<One of: Explain / Teach / Quiz / Revision / Study Plan / Programming / Interview Preparation / Definition / or empty string>",
  "difficulty": "<One of: Easy / Medium / Advanced / or empty string>",
  "response_preference": "<One of: Short / Detailed / Step-by-step / or empty string>",
  "requested_example": <1 if student asked for an example, else 0>,
  "requested_code": <1 if student asked for code, else 0>,
  "requested_quiz": <1 if student asked for a quiz or test, else 0>,
  "requested_exam_mode": <1 if student asked for an exam-style / 10-mark type answer, else 0>,
  "follow_up": <1 if this message is a follow-up to a previous topic (e.g. "explain more", "what about X?"), else 0>,
  "confidence": "<One of: Low / Medium / High / or empty string based on how confident the student appears>"
}"""

_EXTRACTION_PROMPT_TEMPLATE = (
    "Analyse the following conversation turn and return the JSON Learning Signal.\n\n"
    "STUDENT MESSAGE:\n{user_input}\n\n"
    "MENTOR RESPONSE (first 400 chars):\n{response_excerpt}\n\n"
    "Return ONLY the JSON object."
)


# ---------------------------------------------------------------------------
# Internal helpers (same pattern as mentor_memory.py)
# ---------------------------------------------------------------------------

def _extract_json_object(text: str) -> str | None:
    """
    Extract the first valid JSON object substring from an LLM response.
    Handles surrounding text, markdown fences, and extra whitespace.
    """
    if not text:
        return None

    cleaned = text.strip()
    # Strip markdown fences
    cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```$", "", cleaned)
    cleaned = cleaned.strip()

    start = cleaned.find("{")
    end   = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    return cleaned[start: end + 1]


_REQUIRED_SIGNAL_SCHEMA = {
    "topic":               "",
    "intent":              "",
    "difficulty":          "",
    "response_preference": "",
    "requested_example":   0,
    "requested_code":      0,
    "requested_quiz":      0,
    "requested_exam_mode": 0,
    "follow_up":           0,
    "confidence":          "",
}

_FLAG_FIELDS = {
    "requested_example", "requested_code",
    "requested_quiz", "requested_exam_mode", "follow_up",
}


def _validate_signal(data: dict) -> dict:
    """
    Ensure all expected keys exist with the correct types.
    Missing or wrongly-typed values are replaced with safe defaults.
    """
    result = {}
    for field, default in _REQUIRED_SIGNAL_SCHEMA.items():
        value = data.get(field, default)
        if field in _FLAG_FIELDS:
            # Coerce to int 0 or 1
            try:
                result[field] = int(bool(value))
            except (TypeError, ValueError):
                result[field] = 0
        else:
            # Coerce to string
            result[field] = str(value).strip() if value else ""
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_learning_signal(user_input: str, response_text: str) -> dict | None:
    """
    Extract a Learning Signal from a single Mentor conversation turn.

    Parameters
    ----------
    user_input    : str – The student's raw message.
    response_text : str – The full AI Mentor reply.

    Returns
    -------
    dict | None
        A validated signal dict on success, or None if extraction failed
        (AI unavailable, parse error, etc.).  Never raises.
    """
    try:
        if not ai_service.is_available():
            logger.debug("Learning signal skipped — AI service unavailable.")
            return None

        if not user_input or not user_input.strip():
            logger.debug("Learning signal skipped — empty user input.")
            return None

        clean_input = user_input.strip().lower()
        if len(clean_input) <= 3 or clean_input in {"hi", "hello", "hey", "thanks", "thank you", "bye", "ok", "okay"}:
            logger.debug("Learning signal skipped — conversational greeting/short input.")
            return None

        # Keep the response excerpt short to save tokens
        response_excerpt = (response_text or "")[:400]

        prompt = _EXTRACTION_PROMPT_TEMPLATE.format(
            user_input=user_input.strip(),
            response_excerpt=response_excerpt,
        )

        raw = ai_service.generate(
            prompt,
            system=_EXTRACTION_SYSTEM,
            max_tokens=250,
            temperature=0.0,
        )

        if not raw:
            logger.debug("Learning signal skipped — empty AI response.")
            return None

        json_str = _extract_json_object(raw)
        if not json_str:
            logger.debug(
                "Learning signal skipped — no JSON object found. "
                "Raw (first 120 chars): %r", raw[:120]
            )
            return None

        try:
            parsed = json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.debug(
                "Learning signal skipped — JSON parse error: %s. "
                "Extracted (first 120 chars): %r", e, json_str[:120]
            )
            return None

        if not isinstance(parsed, dict):
            logger.debug(
                "Learning signal skipped — parsed value is not a dict "
                "(got %s).", type(parsed).__name__
            )
            return None

        signal = _validate_signal(parsed)

        # ── Sprint 5.2.1.1 – Stamp metadata fields ──────────────────────
        signal["signal_version"]  = SIGNAL_VERSION
        signal["extractor_model"] = ai_service.get_active_model_name()
        signal["source"]          = DEFAULT_SOURCE

        logger.debug(
            "Learning signal extracted: v=%s model=%r source=%r — %s",
            signal["signal_version"], signal["extractor_model"],
            signal["source"], signal,
        )
        return signal

    except Exception as e:
        # Catch-all: extraction must NEVER crash the Mentor response
        logger.error("Learning signal extraction error (suppressed): %s", e)
        return None
