"""
EduMinds AI – Learning Preference Detection Engine  (Sprint 5.2.2)
==================================================================
Analyses a recent window of Learning Signals to discover learning patterns
and return per-preference confidence scores.

IMPORTANT CONTRACT
------------------
* This module is READ-ONLY.  It never writes to the database.
* It never updates the Learning Profile.
* It has zero effect on Mentor responses.
* It never raises an exception to its caller.

HOW IT WORKS
------------
Each preference is described by a `_DetectorSpec` that declares:
  - The result key name
  - One or more signal field rules to count against
  - A human-readable description

The main function `detect_preferences(signals)` iterates all registered
specs, scores each one, and returns a uniform output dict.

ADDING A NEW PREFERENCE DETECTOR
---------------------------------
1. Define a new `_DetectorSpec` in `_DETECTOR_SPECS`.
2. That's it.  The scoring engine automatically picks it up.

OUTPUT FORMAT
-------------
{
    "prefers_examples": {"value": True,  "confidence": 87},
    "prefers_code":     {"value": False, "confidence": 18},
    ...
    "_meta": {
        "signals_analysed": 30,
        "is_reliable":      True,
        "min_reliable_sample": 15
    }
}

CONFIDENCE FORMULA
------------------
  raw_ratio    = matching_count / total_signals
  sample_weight = min(total_signals / MIN_RELIABLE_SAMPLE, 1.0)

  When we have a full, reliable sample:
      confidence = round(raw_ratio * 100)

  When the sample is small, we dampen toward 50 % of the raw signal
  so that "3 out of 3" does not produce a misleadingly high confidence:
      confidence = round(raw_ratio * 100 * sample_weight
                         + raw_ratio * 50 * (1 - sample_weight))

  Final clamping: [5, 95]  (we never claim 0 % or 100 % certainty)

  value = True when confidence >= POSITIVE_THRESHOLD (default 50)
"""

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# ───────────────────────────────────────────────────────────────────────────
# Tuning constants
# ───────────────────────────────────────────────────────────────────────────

#: Number of recent signals used for analysis.
ANALYSIS_WINDOW: int = 40

#: Below this sample size, confidence is dampened.
MIN_RELIABLE_SAMPLE: int = 15

#: A preference is set to `value=True` when confidence reaches this threshold.
POSITIVE_THRESHOLD: int = 50

#: Hard floor / ceiling on confidence values to avoid misleading extremes.
CONFIDENCE_FLOOR: int = 5
CONFIDENCE_CEILING: int = 95


# ───────────────────────────────────────────────────────────────────────────
# Rule helpers
# ───────────────────────────────────────────────────────────────────────────

def _flag_rule(field_name: str) -> Callable[[dict], bool]:
    """
    Returns a rule that matches when an integer flag column equals 1.

    Example
    -------
    _flag_rule("requested_example")  →  True when signal["requested_example"] == 1
    """
    def _check(signal: dict) -> bool:
        return int(signal.get(field_name, 0)) == 1
    _check.__name__ = f"flag:{field_name}"
    return _check


def _intent_rule(*intents: str) -> Callable[[dict], bool]:
    """
    Returns a rule that matches when `intent` equals any of the given values.
    Comparison is case-insensitive.

    Example
    -------
    _intent_rule("Teach", "Explain")  →  True when intent is "teach" or "explain"
    """
    target = frozenset(i.lower() for i in intents)
    def _check(signal: dict) -> bool:
        return (signal.get("intent", "") or "").lower() in target
    _check.__name__ = f"intent:{','.join(intents)}"
    return _check


def _response_pref_rule(*prefs: str) -> Callable[[dict], bool]:
    """
    Returns a rule that matches when `response_preference` equals any of the
    given values.  Comparison is case-insensitive.

    Example
    -------
    _response_pref_rule("Short")  →  True when response_preference == "Short"
    """
    target = frozenset(p.lower() for p in prefs)
    def _check(signal: dict) -> bool:
        return (signal.get("response_preference", "") or "").lower() in target
    _check.__name__ = f"resp_pref:{','.join(prefs)}"
    return _check


def _any_rule(*rules: Callable[[dict], bool]) -> Callable[[dict], bool]:
    """
    Returns a rule that matches when ANY of the given sub-rules matches.
    Used to combine multiple signals into a single preference score.
    """
    def _check(signal: dict) -> bool:
        return any(r(signal) for r in rules)
    _check.__name__ = "any(" + "|".join(getattr(r, "__name__", "?") for r in rules) + ")"
    return _check


# ───────────────────────────────────────────────────────────────────────────
# Detector specification
# ───────────────────────────────────────────────────────────────────────────

@dataclass
class _DetectorSpec:
    """
    Describes a single preference detector.

    Attributes
    ----------
    key         : Output key name (e.g. "prefers_examples").
    rule        : A callable(signal_dict) -> bool that returns True when the
                  signal is evidence for this preference.
    description : Human-readable explanation (useful for future admin views).
    threshold   : Override the global POSITIVE_THRESHOLD for this detector.
    """
    key:         str
    rule:        Callable[[dict], bool]
    description: str
    threshold:   int = POSITIVE_THRESHOLD


# ───────────────────────────────────────────────────────────────────────────
# Registered preference detectors
# ───────────────────────────────────────────────────────────────────────────
#
# To add a new detector: append a new _DetectorSpec here.
# The scoring engine automatically picks it up – no other changes needed.
#
_DETECTOR_SPECS: list[_DetectorSpec] = [

    _DetectorSpec(
        key="prefers_examples",
        rule=_flag_rule("requested_example"),
        description=(
            'Student frequently asks for examples ("give me an example", '
            '"show me", "for example").'
        ),
    ),

    _DetectorSpec(
        key="prefers_code",
        rule=_flag_rule("requested_code"),
        description=(
            "Student frequently requests code snippets, programs, "
            "or implementation examples."
        ),
    ),

    _DetectorSpec(
        key="prefers_short_answers",
        rule=_response_pref_rule("Short"),
        description=(
            "Student tends to ask brief, quick, or summary-style questions "
            "and prefers concise responses."
        ),
    ),

    _DetectorSpec(
        key="prefers_detailed_teaching",
        rule=_any_rule(
            _response_pref_rule("Detailed", "Step-by-step"),
            _intent_rule("Teach", "Explain"),
        ),
        description=(
            "Student frequently requests deep explanations, step-by-step "
            "breakdowns, or teaching-style responses."
        ),
    ),

    _DetectorSpec(
        key="exam_focused",
        rule=_any_rule(
            _flag_rule("requested_exam_mode"),
            _intent_rule("Revision"),
        ),
        description=(
            'Student often requests exam-style answers ("10-mark format", '
            '"VTU style", "important questions") or revision sessions.'
        ),
    ),

    _DetectorSpec(
        key="interview_focused",
        rule=_intent_rule("Interview Preparation"),
        description=(
            "Student is working toward placement / interviews and frequently "
            "asks interview-oriented questions."
        ),
    ),

    _DetectorSpec(
        key="quiz_seeker",
        rule=_any_rule(
            _flag_rule("requested_quiz"),
            _intent_rule("Quiz"),
        ),
        description=(
            "Student often requests quizzes or self-assessment tests "
            "to check their understanding."
        ),
    ),

    _DetectorSpec(
        key="revision_focused",
        rule=_intent_rule("Revision"),
        description=(
            'Student frequently asks for revision, quick summaries, '
            'or revision notes ("revise", "quick revision", "summary").'
        ),
    ),

    _DetectorSpec(
        key="high_follow_up",
        rule=_flag_rule("follow_up"),
        description=(
            'Student often follows up with clarifying or deepening questions '
            '("explain more", "what about X?"), indicating deep engagement.'
        ),
    ),

]


# ───────────────────────────────────────────────────────────────────────────
# Confidence scoring engine
# ───────────────────────────────────────────────────────────────────────────

def _score(
    signals: list[dict],
    rule: Callable[[dict], bool],
    threshold: int = POSITIVE_THRESHOLD,
) -> tuple[bool, int]:
    """
    Score a single detector rule against a list of signals.

    Returns
    -------
    (value: bool, confidence: int)
        value      – True when confidence >= threshold.
        confidence – 0–100 integer.
    """
    total = len(signals)
    if total == 0:
        return False, 0

    matching = sum(1 for s in signals if _safe_apply(rule, s))
    raw_ratio = matching / total

    # Dampen confidence when we have fewer signals than the reliable baseline.
    sample_weight = min(total / MIN_RELIABLE_SAMPLE, 1.0)

    # Blend: full weight on raw_ratio when sample is large;
    # dampen toward 50 % of raw_ratio when sample is tiny so that
    # "3 out of 3" doesn't produce 100 % confidence.
    confidence_raw = (
        raw_ratio * 100 * sample_weight
        + raw_ratio * 50 * (1.0 - sample_weight)
    )
    confidence = int(round(confidence_raw))
    confidence = max(CONFIDENCE_FLOOR, min(CONFIDENCE_CEILING, confidence))

    value = confidence >= threshold
    return value, confidence


def _safe_apply(rule: Callable[[dict], bool], signal: dict) -> bool:
    """Apply a rule to a signal, silently returning False on any error."""
    try:
        return bool(rule(signal))
    except Exception as e:
        logger.debug("Preference rule %r raised (skipped): %s", getattr(rule, "__name__", rule), e)
        return False


# ───────────────────────────────────────────────────────────────────────────
# Public API
# ───────────────────────────────────────────────────────────────────────────

def detect_preferences(signals: list[dict]) -> dict:
    """
    Analyse a window of recent Learning Signals and return detected preferences.

    This function is READ-ONLY and fully exception-safe.

    Parameters
    ----------
    signals : list[dict]
        Recent Learning Signal rows (dicts from the repository).
        Typically the last 30–50 signals for the student.
        Passing an empty list returns zero-confidence results.

    Returns
    -------
    dict
        Keys: one entry per registered `_DetectorSpec`, plus a `_meta` block.

        Each preference entry::
            {
                "value":      bool,  # True = preference detected
                "confidence": int    # 0–100
            }

        Meta block::
            {
                "_meta": {
                    "signals_analysed":    int,
                    "is_reliable":         bool,
                    "min_reliable_sample": int
                }
            }

    Never raises.
    """
    try:
        # Trim to the analysis window (caller may pass more)
        window = signals[-ANALYSIS_WINDOW:] if len(signals) > ANALYSIS_WINDOW else signals

        result: dict = {}
        for spec in _DETECTOR_SPECS:
            value, confidence = _score(window, spec.rule, spec.threshold)
            result[spec.key] = {"value": value, "confidence": confidence}

        result["_meta"] = {
            "signals_analysed":    len(window),
            "is_reliable":         len(window) >= MIN_RELIABLE_SAMPLE,
            "min_reliable_sample": MIN_RELIABLE_SAMPLE,
        }

        logger.debug(
            "Preference detection complete — %d signals, reliable=%s",
            len(window), result["_meta"]["is_reliable"],
        )
        return result

    except Exception as e:
        logger.error("Preference detection error (suppressed): %s", e)
        # Return a safe, zero-confidence fallback so callers never crash
        fallback: dict = {
            spec.key: {"value": False, "confidence": 0}
            for spec in _DETECTOR_SPECS
        }
        fallback["_meta"] = {
            "signals_analysed":    0,
            "is_reliable":         False,
            "min_reliable_sample": MIN_RELIABLE_SAMPLE,
        }
        return fallback


def get_detector_descriptions() -> dict[str, str]:
    """
    Return a mapping of {preference_key: description} for all registered
    detectors.  Useful for future admin dashboards or debug logging.
    """
    return {spec.key: spec.description for spec in _DETECTOR_SPECS}
