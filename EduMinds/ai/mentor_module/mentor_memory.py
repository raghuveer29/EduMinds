import re
import json
import logging
from ai.ai_service import ai_service

logger = logging.getLogger("mentor_memory")

# REQUIRED fields and their safe defaults
_REQUIRED_FIELDS = {
    "learning_style": "Not Set",
    "strong_subjects": [],
    "weak_subjects": [],
    "preferred_study_times": "Not Set",
}

MEMORY_SYSTEM_PROMPT = """You are an Academic Memory Extraction Assistant.
Analyze the conversation between a student and an AI Mentor and update the student's academic profile.

Current Academic Profile:
{current_memory}

STRICT OUTPUT RULES — THIS IS CRITICAL:
- Output ONLY a single valid JSON object.
- Do NOT include any explanation, commentary, or text before or after the JSON.
- Do NOT wrap in markdown code blocks (no ```json or ```).
- Do NOT add newlines or whitespace outside the JSON object.
- If a field is not mentioned in the conversation, keep its existing value from the Current Academic Profile.
- Do NOT hallucinate data. Only extract what the student explicitly states or implies.

Required JSON schema (output EXACTLY this structure, no extra fields):
{{"learning_style": "String (Visual/Auditory/Kinesthetic/Reading-Writing/Not Set)", "strong_subjects": ["list", "of", "strings"], "weak_subjects": ["list", "of", "strings"], "preferred_study_times": "String (Early Morning/Late Night/Weekends/Not Set)"}}"""


def _extract_json_object(text: str) -> str | None:
    """
    Attempts to extract a valid JSON object from an LLM response that may
    contain surrounding text, markdown fences, or extra whitespace.

    Strategy:
    1. Strip known markdown fences.
    2. Find the first '{' and the last '}' and extract that substring.
    3. If no braces found, return None.
    """
    if not text:
        return None

    cleaned = text.strip()

    # Remove markdown fences (handles ```json, ```, ~~~, etc.)
    cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```$", "", cleaned)
    cleaned = cleaned.strip()

    # Find the outermost JSON object by brace positions
    start = cleaned.find("{")
    end = cleaned.rfind("}")

    if start == -1 or end == -1 or end <= start:
        return None

    return cleaned[start : end + 1]


def _validate_and_fill_defaults(data: dict) -> dict:
    """
    Ensures all required fields exist with correct types.
    Missing or wrong-typed fields are replaced with safe defaults.
    """
    result = {}
    for field, default in _REQUIRED_FIELDS.items():
        value = data.get(field, default)
        # Type enforcement
        if isinstance(default, list) and not isinstance(value, list):
            value = [str(value)] if value and value != "Not Set" else []
        elif isinstance(default, str) and not isinstance(value, str):
            value = str(value) if value else default
        result[field] = value
    return result


def update_academic_memory_from_chat(messages, current_memory):
    """
    Extracts and updates the student's academic memory from the latest
    chat messages. Returns the updated memory dict, or the original
    current_memory if extraction fails for any reason.

    This function NEVER raises an exception.
    """
    if not ai_service.is_available():
        return current_memory

    current_memory_json = json.dumps(current_memory, indent=2) if current_memory else "{}"
    system = MEMORY_SYSTEM_PROMPT.format(current_memory=current_memory_json)

    # Build a concise conversation excerpt (last 4 messages = 2 turns)
    conversation_text = ""
    for msg in messages[-4:]:
        role = msg.get("role", "unknown")
        content = msg.get("content", msg.get("message", ""))
        conversation_text += f"{role.upper()}: {content}\n"

    prompt = (
        "Output the updated JSON academic profile based on the conversation below. "
        "Return ONLY the JSON object with no extra text.\n\n"
        f"Conversation:\n{conversation_text}"
    )

    try:
        response = ai_service.generate(prompt, system=system, max_tokens=300, temperature=0.0)
    except Exception as e:
        logger.warning(f"Academic Memory skipped — AI service error: {e}")
        return current_memory

    if not response:
        logger.warning("Academic Memory skipped — empty response from AI service.")
        return current_memory

    # Step 1: Extract the JSON object from the raw response
    json_str = _extract_json_object(response)
    if not json_str:
        logger.warning(
            "Academic Memory skipped — could not locate a JSON object in the response. "
            f"Raw response (first 120 chars): {response[:120]!r}"
        )
        return current_memory

    # Step 2: Parse the extracted JSON
    try:
        parsed = json.loads(json_str)
    except json.JSONDecodeError as e:
        logger.warning(
            f"Academic Memory skipped — JSON parse error: {e}. "
            f"Extracted string (first 120 chars): {json_str[:120]!r}"
        )
        return current_memory

    if not isinstance(parsed, dict):
        logger.warning(
            f"Academic Memory skipped — parsed value is not a dict (got {type(parsed).__name__})."
        )
        return current_memory

    # Step 3: Validate fields and apply defaults for anything missing or wrong-typed
    new_memory = _validate_and_fill_defaults(parsed)
    logger.info("Academic Memory updated successfully.")
    return new_memory
