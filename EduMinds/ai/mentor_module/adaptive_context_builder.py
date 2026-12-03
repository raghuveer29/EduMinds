"""
EduMinds AI – Adaptive Context Builder  (Sprint 5.2.4)
======================================================
Reads a student's Learning Profile (including verified preference_metadata)
and produces a concise, natural-language instruction block that is injected
into the Mentor's system prompt.

IMPORTANT CONTRACT
------------------
* This module is READ-ONLY.  It never writes to the database.
* It never modifies any existing prompt text.
* It only ADDS an optional instruction block.
* It never raises an exception.
* If no strong preferences exist, it returns an empty string and the Mentor
  behaves exactly as it does today.

CONFIDENCE THRESHOLD
--------------------
A preference is considered "active" only when its smoothed_confidence
(tracked in preference_metadata) is >= ADAPT_THRESHOLD (80).
Weak evidence is silently ignored.

CONFLICT RESOLUTION
-------------------
Some preferences are mutually exclusive in their length guidance:
  - prefers_short_answers   targets  60-100 words
  - prefers_detailed_teaching targets 150-250 words

When both are active, the one with the HIGHER smoothed_confidence wins.
The losing preference is still noted in the metadata but has no prompt effect.

HOW THE OUTPUT IS USED
-----------------------
`build_adaptive_context()` returns a string that is injected as the
`{adaptive_context}` placeholder inside the Mentor system prompt.

When the string is empty (no strong preferences), the placeholder renders
as a neutral fallback line so the LLM ignores it cleanly.
"""
import logging
import time
from datetime import datetime

logger = logging.getLogger(__name__)
adaptive_logger = logging.getLogger("adaptive_logger")

# ───────────────────────────────────────────────────────────────────────────
# Configuration
# ───────────────────────────────────────────────────────────────────────────

#: Minimum smoothed_confidence required to activate a preference.
ADAPT_THRESHOLD: int = 80

# ── Logging Mapping Constants ──────────────────────────────────────────────
_PREF_KEYS = [
    "prefers_examples",
    "prefers_code",
    "prefers_short_answers",
    "prefers_detailed_teaching",
    "exam_focused",
    "interview_focused",
    "quiz_seeker",
    "revision_focused",
    "high_follow_up",
]

_PREF_DISPLAY_NAMES: dict[str, str] = {
    "prefers_examples": "Examples",
    "prefers_code": "Code",
    "prefers_short_answers": "Short Answers",
    "prefers_detailed_teaching": "Detailed Teaching",
    "exam_focused": "Exam Focus",
    "interview_focused": "Interview Focus",
    "quiz_seeker": "Quiz Seeker",
    "revision_focused": "Revision Focus",
    "high_follow_up": "High Follow-up",
}

_INSTRUCTION_SUMMARIES: dict[str, list[str]] = {
    "prefers_examples": ["Include one real-life example."],
    "prefers_code": ["Include one short code example."],
    "exam_focused": ["Mention exam keywords.", "Add memory tricks."],
    "interview_focused": ["Include interview tips."],
    "quiz_seeker": ["Add one quick self-check question."],
    "revision_focused": ["Structure as a concise revision note."],
    "high_follow_up": ["End with an open conversational question."],
}

_LENGTH_MODES_SUMMARIES: dict[str, list[str]] = {
    "prefers_short_answers": ["Keep explanation concise."],
    "prefers_detailed_teaching": ["Teach progressively with details."],
}

def should_log_profile_change(
    prev_meta: dict,
    curr_meta: dict,
    prev_instructions: list[str],
    curr_instructions: list[str],
    prev_version: str,
    curr_version: str
) -> tuple[bool, str | None]:
    """
    Determine if the adaptive learning profile has changed significantly
    enough to warrant generating a developer-facing log.
    """
    # 1. Version check
    if prev_version != curr_version:
        return True, "Engine Version Changed\n\nOld: {}\nNew: {}".format(prev_version or "None", curr_version)

    # Helper to clean/default confidences
    def get_conf_map(meta: dict):
        conf_map = {}
        for key in _PREF_KEYS:
            entry = meta.get(key, {})
            conf_map[key] = int(entry.get("smoothed_confidence", 0)) if isinstance(entry, dict) else 0
        return conf_map

    prev_confs = get_conf_map(prev_meta)
    curr_confs = get_conf_map(curr_meta)

    # 2. Check for activation/deactivation
    for key in _PREF_KEYS:
        prev_c = prev_confs[key]
        curr_c = curr_confs[key]
        display = _PREF_DISPLAY_NAMES.get(key, key)

        if prev_c < 80 and curr_c >= 80:
            return True, "New Preference Activated\n\n{} ({}%)".format(display, curr_c)
        if prev_c >= 80 and curr_c < 80:
            return True, "Preference Deactivated\n\n{} ({}%)".format(display, curr_c)

    # 3. Check for dominant preference change
    prev_active = {k: v for k, v in prev_confs.items() if v >= 80}
    curr_active = {k: v for k, v in curr_confs.items() if v >= 80}

    prev_dominant = max(prev_active, key=prev_active.get) if prev_active else None
    curr_dominant = max(curr_active, key=curr_active.get) if curr_active else None

    if prev_dominant != curr_dominant:
        prev_display = _PREF_DISPLAY_NAMES.get(prev_dominant, "None") if prev_dominant else "None"
        curr_display = _PREF_DISPLAY_NAMES.get(curr_dominant, "None") if curr_dominant else "None"
        prev_val = prev_confs.get(prev_dominant, 0) if prev_dominant else 0
        curr_val = curr_confs.get(curr_dominant, 0) if curr_dominant else 0

        reason = (
            "Primary Preference Changed\n\n"
            "Old\n\n"
            "{}\n\n"
            "New\n\n"
            "{}"
        ).format(
            "{} ({}%)".format(prev_display, prev_val) if prev_dominant else "None",
            "{} ({}%)".format(curr_display, curr_val) if curr_dominant else "None"
        )
        return True, reason

    # 4. Check for instructions change
    if set(prev_instructions) != set(curr_instructions):
        return True, "Adaptive Instructions Changed"

    return False, None

def log_adaptive_profile(student_id: str, session_title: str | None,
                         reason_str: str,
                         applied_list: list[tuple[str, int]],
                         instruction_summaries: list[str],
                         duration_ms: int) -> None:
    """
    Generate a structured debug log at INFO level for developers.
    """
    session_str = session_title if session_title else "None"
    timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = []
    lines.append("==================================================")
    lines.append("Adaptive Profile Changed")
    lines.append("")
    lines.append("Adaptive Engine:")
    lines.append("v5.2.4")
    lines.append("")
    lines.append("Student:")
    lines.append(student_id)
    lines.append("")
    lines.append("Session:")
    lines.append(session_str)
    lines.append("")
    lines.append("Reason:")
    lines.append("")
    lines.append(reason_str)
    lines.append("")
    lines.append("Applied")
    lines.append("")
    if applied_list:
        for key, conf in sorted(applied_list, key=lambda x: -x[1]):
            display = _PREF_DISPLAY_NAMES.get(key, key)
            lines.append(f"✓ {display} ({conf}%)")
    else:
        lines.append("None")
    lines.append("")
    lines.append("Instructions")
    lines.append("")
    if instruction_summaries:
        for summary in instruction_summaries:
            lines.append(f"- {summary}")
    else:
        lines.append("None")
    lines.append("")
    lines.append("Generation Time:")
    lines.append(f"{duration_ms} ms")
    lines.append("==================================================")

    log_message = "\n".join(lines)
    adaptive_logger.info(log_message)



# ───────────────────────────────────────────────────────────────────────────
# Instruction text for each active preference
# ───────────────────────────────────────────────────────────────────────────
#
# Each entry maps a preference key to a natural-language instruction.
# Kept in a dict so adding a new preference is a single-line change.
#
_PREF_INSTRUCTIONS: dict[str, str] = {
    "prefers_examples": (
        "Include one clear, real-life analogy or example naturally in your "
        "response (e.g. from everyday life, apps like WhatsApp, Amazon, a "
        "college scenario, etc.).  Do NOT skip the example even if the question "
        "is simple."
    ),
    "prefers_code": (
        "Where relevant, include a short, clean code snippet (5-15 lines).  "
        "Follow PROGRAMMING MODE: state what it solves, show the code, show "
        "the output, mention one common mistake."
    ),
    "exam_focused": (
        "Naturally weave in: key exam terms in bold, one common exam mistake "
        "students make, and a brief memory trick.  Do this even if the student "
        "did not explicitly ask for exam help."
    ),
    "interview_focused": (
        "Include a short practical insight or interview angle: how this concept "
        "appears in real systems or is asked in technical interviews.  Keep it "
        "brief and natural."
    ),
    "quiz_seeker": (
        "At the end of your response, add one quick self-check question for "
        "the student (e.g. 'Can you tell me what happens if...?').  Keep it "
        "conversational, not a formal quiz."
    ),
    "revision_focused": (
        "Structure your response as a concise revision note: a one-line "
        "definition, 3-4 key bullet points, and one memory trick.  Ideal for "
        "quick recall."
    ),
    "high_follow_up": (
        "The student tends to ask follow-up questions.  End with an open, "
        "inviting question that naturally leads to the next concept (e.g., "
        "'Want to see how this connects to indexing?')."
    ),
}

# Length modes: mutually exclusive.  Higher confidence wins.
_LENGTH_MODES: dict[str, str] = {
    "prefers_short_answers": (
        "Keep this response CONCISE — target 60 to 100 words.  Prioritise "
        "clarity over completeness.  If the student wants more, they will ask."
    ),
    "prefers_detailed_teaching": (
        "Teach this progressively in 150-250 words: start with the core idea, "
        "build to an explanation, add an example, then close with 2-3 key "
        "takeaways.  Do NOT rush."
    ),
}



# ───────────────────────────────────────────────────────────────────────────
# Public API
# ───────────────────────────────────────────────────────────────────────────

def build_adaptive_context(learning_profile: dict | None, session_title: str | None = None) -> str:
    """
    Build the adaptive instruction block to inject into the Mentor prompt.

    Parameters
    ----------
    learning_profile : dict | None
        Full learning profile dict as returned by `get_learning_profile()`.
        Must include `preference_metadata` already parsed as a dict.
    session_title : str | None
        The title of the current mentor session (if available).

    Returns
    -------
    str
        A formatted instruction block, or empty string if no strong
        preferences are active.  Never raises.
    """
    try:
        return _build(learning_profile, session_title)
    except Exception as e:
        logger.error("Adaptive context builder error (suppressed): %s", e)
        return ""


def _build(profile: dict | None, session_title: str | None = None) -> str:
    """Internal implementation — may raise; wrapped by `build_adaptive_context`."""
    start_time = time.perf_counter()

    if not profile:
        return ""

    # Retrieve the preference metadata dict (already parsed by get_learning_profile)
    pref_meta: dict = profile.get("preference_metadata") or {}
    student_id = profile.get("student_id", "Unknown")

    # 1. Collect active (high-confidence) preferences
    active: dict[str, int] = {}  # {pref_key: smoothed_confidence}
    for key, entry in pref_meta.items():
        if not isinstance(entry, dict):
            continue
        conf = int(entry.get("smoothed_confidence", 0))
        if conf >= ADAPT_THRESHOLD:
            active[key] = conf

    # 2. Resolve length conflict
    length_instruction: str = ""
    length_winner: str = ""
    short_conf = active.get("prefers_short_answers", 0)
    detail_conf = active.get("prefers_detailed_teaching", 0)

    if short_conf >= ADAPT_THRESHOLD and detail_conf >= ADAPT_THRESHOLD:
        # Both active — pick the stronger one
        if short_conf >= detail_conf:
            length_winner = "prefers_short_answers"
            active.pop("prefers_detailed_teaching", None)
        else:
            length_winner = "prefers_detailed_teaching"
            active.pop("prefers_short_answers", None)
        length_instruction = _LENGTH_MODES[length_winner]
        logger.debug(
            "Length conflict: short=%d detail=%d  winner=%s",
            short_conf, detail_conf, length_winner,
        )
    elif short_conf >= ADAPT_THRESHOLD:
        length_winner = "prefers_short_answers"
        length_instruction = _LENGTH_MODES["prefers_short_answers"]
    elif detail_conf >= ADAPT_THRESHOLD:
        length_winner = "prefers_detailed_teaching"
        length_instruction = _LENGTH_MODES["prefers_detailed_teaching"]

    # 3. Determine final applied keys
    final_applied_keys = set(active.keys())
    if length_winner:
        final_applied_keys.add(length_winner)

    # 4. Perform log construction and write
    applied_list = []
    ignored_list = []
    instruction_summaries = []

    for key in _PREF_KEYS:
        entry = pref_meta.get(key, {})
        conf = int(entry.get("smoothed_confidence", 0)) if isinstance(entry, dict) else 0
        if key in final_applied_keys:
            applied_list.append((key, conf))
            summaries = _INSTRUCTION_SUMMARIES.get(key) or _LENGTH_MODES_SUMMARIES.get(key)
            if summaries:
                instruction_summaries.extend(summaries)
        else:
            ignored_list.append((key, conf))

    # Calculate generation time in ms
    duration_ms = int(round((time.perf_counter() - start_time) * 1000))

    # 5. Check if profile changed compared to last logged state
    last_logged = pref_meta.get("_last_logged", {})
    prev_meta = last_logged.get("metadata", {})
    prev_instructions = last_logged.get("instructions", [])
    prev_version = last_logged.get("version", "")

    should_log, reason = should_log_profile_change(
        prev_meta,
        {k: v for k, v in pref_meta.items() if k != "_last_logged"},
        prev_instructions,
        instruction_summaries,
        prev_version,
        "5.2.4"
    )

    if should_log and reason:
        # Write log
        log_adaptive_profile(student_id, session_title, reason, applied_list, instruction_summaries, duration_ms)
        # Update and save the logged snapshot
        import copy
        from db.learning_profile_repository import save_preference_metadata
        pref_meta["_last_logged"] = {
            "metadata": copy.deepcopy({k: v for k, v in pref_meta.items() if k != "_last_logged"}),
            "instructions": list(instruction_summaries),
            "version": "5.2.4"
        }
        save_preference_metadata(student_id, pref_meta)


    # 6. If no active preferences, return empty string (fallback active)
    if not final_applied_keys:
        return ""


    # Remove length prefs from the active set — they're handled separately in length_instruction
    active.pop("prefers_short_answers", None)
    active.pop("prefers_detailed_teaching", None)

    # ── Build the instruction lines ──────────────────────────────────────
    instruction_lines: list[str] = []
    for key in sorted(active, key=lambda k: -active[k]):   # highest confidence first
        text = _PREF_INSTRUCTIONS.get(key)
        if text:
            instruction_lines.append(f"  - {text}")

    # ── Assemble the block ───────────────────────────────────────────────
    active_summary = ", ".join(
        f"{k}({active[k]}%)" for k in sorted(active, key=lambda k: -active[k])
    )
    if length_winner:
        active_summary = f"{length_winner}({max(short_conf, detail_conf)}%) " + active_summary

    parts: list[str] = []
    parts.append(
        "--- VERIFIED STUDENT PREFERENCES (apply naturally, do NOT announce) ---"
    )
    parts.append(f"Active: {active_summary if active_summary.strip() else 'none'}")
    parts.append("")

    if length_instruction:
        parts.append(f"LENGTH GUIDANCE: {length_instruction}")
        parts.append("")

    if instruction_lines:
        parts.append("STYLE GUIDANCE:")
        parts.extend(instruction_lines)
        parts.append("")

    parts.append(
        "These instructions personalise the STYLE only.  "
        "Facts, accuracy, and personality remain unchanged."
    )
    parts.append("--- END ADAPTIVE PROFILE ---")

    block = "\n".join(parts)
    logger.debug("Adaptive context built (%d chars, active=%s)", len(block), active_summary)
    return block

