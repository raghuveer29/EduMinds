"""
EduMinds AI – Learning Profile Update Engine  (Sprint 5.2.3)
=============================================================
The ONLY module authorised to update learning preferences in the
student's Learning Profile.

No other module should call `update_learning_profile` for preference
fields.  All preference changes must flow through `run_profile_update`.

IMPORTANT CONTRACT
------------------
* Never raises an exception to its caller.
* Never affects Mentor replies (runs silently after the response is sent).
* Does NOT make the Mentor adaptive (Sprint 5.2.4 will do that).
* Only updates the Learning Profile — never reads/writes Learning Signals.

UPDATE PIPELINE
---------------
  1. Fetch recent Learning Signals from the repository.
  2. Run the Preference Detector on those signals.
  3. For each detected preference, apply EMA smoothing to the stored
     confidence, then decide whether to update the profile field.
  4. Persist updated metadata and (if eligible) the profile field.

THRESHOLDS
----------
  IGNORE band   (smoothed confidence  < 60) — do nothing
  OBSERVE band  (60 <= confidence    < 80) — update metadata only
  UPDATE band   (confidence         >= 80) — update profile field + metadata

SMOOTHING FORMULA  (Exponential Moving Average)
-----------------------------------------------
  alpha = 0.20   (learning rate — 20 % toward the new signal each cycle)

  smoothed = prev_smoothed + alpha * (new_raw - prev_smoothed)

  Example:
    prev = 70,  new_raw = 90
    smoothed = 70 + 0.20 * (90 - 70) = 70 + 4 = 74

  After 8 cycles of new_raw = 90:
    74 → 77 → 80 → 82 → 84 → 85 → 86 → 87

  Effect: one unusual session cannot jump the profile immediately.
  After ~8 consistent sessions at 90 %, the profile reflects the change.

METADATA SCHEMA (stored in learning_profile.preference_metadata JSON)
---------------------------------------------------------------------
  {
    "prefers_examples": {
        "smoothed_confidence": 74,
        "observation_count":    5,
        "last_updated":         "2026-08-06T14:00:00"
    },
    ...
  }

PREFERENCE-TO-PROFILE FIELD MAPPING
------------------------------------
  prefers_examples        →  likes_examples (0/1)
  prefers_code            →  likes_code (0/1)
  prefers_short_answers   →  preferred_response_length = "short"
  prefers_detailed_teach  →  preferred_response_length = "medium",
                              preferred_explanation_style = "detailed"
  exam_focused            →  likes_exam_answers (0/1)
  interview_focused       →  metadata only (no dedicated column yet)
  quiz_seeker             →  metadata only
  revision_focused        →  metadata only
  high_follow_up          →  metadata only
"""

import logging
from datetime import datetime, timezone

from db.learning_signal_repository import get_recent_learning_signals
from db.learning_profile_repository import (
    get_learning_profile,
    update_learning_profile,
    get_preference_metadata,
    save_preference_metadata,
)
from ai.mentor_module.preference_detector import detect_preferences

logger = logging.getLogger(__name__)

# ───────────────────────────────────────────────────────────────────────────
# Tuning constants
# ───────────────────────────────────────────────────────────────────────────

#: Number of recent signals to feed into the preference detector.
SIGNALS_WINDOW: int = 40

#: Exponential Moving Average learning rate.
#: 0.20 means each update moves 20 % toward the new raw signal.
EMA_ALPHA: float = 0.20

#: Below this smoothed confidence → ignore completely (no metadata update).
IGNORE_THRESHOLD: int = 60

#: Below this smoothed confidence → observe only (update metadata, not profile).
OBSERVE_THRESHOLD: int = 80

#: Starting smoothed confidence for a preference that has never been seen.
DEFAULT_INITIAL_CONFIDENCE: int = 0


# ───────────────────────────────────────────────────────────────────────────
# Preference → Profile field mapping
#
# Each entry maps a detector output key to a function that, given
# (is_positive: bool), returns a dict of learning_profile fields to update.
# Returning None means "metadata only – no profile column to touch".
# ───────────────────────────────────────────────────────────────────────────

def _profile_updates_for(pref_key: str, value: bool) -> dict | None:
    """
    Return a dict of learning_profile column updates for the given preference
    value, or None if this preference has no direct column mapping.
    """
    if pref_key == "prefers_examples":
        return {"likes_examples": 1 if value else 0}

    if pref_key == "prefers_code":
        return {"likes_code": 1 if value else 0}

    if pref_key == "exam_focused":
        return {"likes_exam_answers": 1 if value else 0}

    if pref_key == "prefers_short_answers" and value:
        return {"preferred_response_length": "short"}

    if pref_key == "prefers_detailed_teaching" and value:
        return {
            "preferred_response_length":   "medium",
            "preferred_explanation_style": "detailed",
        }

    # interview_focused, quiz_seeker, revision_focused, high_follow_up
    # → tracked in metadata only; no dedicated profile column yet.
    return None


# ───────────────────────────────────────────────────────────────────────────
# Smoothing
# ───────────────────────────────────────────────────────────────────────────

def _apply_ema(current: float, new_raw: float, alpha: float = EMA_ALPHA) -> int:
    """
    Apply one step of Exponential Moving Average smoothing.

    Returns the new smoothed confidence as an integer 0–100.
    """
    smoothed = current + alpha * (new_raw - current)
    return max(0, min(100, int(round(smoothed))))


def _now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string (no microseconds)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


# ───────────────────────────────────────────────────────────────────────────
# Public API
# ───────────────────────────────────────────────────────────────────────────

def run_profile_update(student_username: str) -> None:
    """
    Main entry point.  Silently updates the student's Learning Profile
    based on their recent Learning Signals.

    Parameters
    ----------
    student_username : str
        The student whose profile should be updated.

    Never raises.  Returns None in all cases.
    """
    try:
        _execute_profile_update(student_username)
    except Exception as e:
        logger.error(
            "Profile update engine error for %s (suppressed): %s",
            student_username, e,
        )


def _execute_profile_update(student_username: str) -> None:
    """
    Internal implementation — may raise; wrapped by `run_profile_update`.
    """
    # 1. Fetch recent signals
    signals = get_recent_learning_signals(student_username, limit=SIGNALS_WINDOW)
    if not signals:
        logger.debug("Profile update skipped — no signals yet for %s.", student_username)
        return

    # 2. Run the preference detector
    detection = detect_preferences(signals)
    meta_block = detection.pop("_meta", {})

    if not meta_block.get("is_reliable", False):
        logger.debug(
            "Profile update for %s — sample not yet reliable (%d signals). "
            "Metadata will still be updated.",
            student_username, meta_block.get("signals_analysed", 0),
        )

    # 3. Load current profile and metadata
    profile = get_learning_profile(student_username)
    if not profile:
        logger.debug("Profile update skipped — no learning profile for %s.", student_username)
        return

    current_metadata = get_preference_metadata(student_username)
    new_metadata = dict(current_metadata)   # work on a copy
    profile_deltas: dict = {}               # accumulate field updates

    # 4. Process each detected preference
    for pref_key, result in detection.items():
        raw_confidence: int = result.get("confidence", 0)
        raw_value: bool     = result.get("value", False)

        # Retrieve (or initialise) the stored smoothed confidence
        stored = current_metadata.get(pref_key, {})
        prev_smoothed: float = float(stored.get("smoothed_confidence", DEFAULT_INITIAL_CONFIDENCE))
        obs_count: int       = int(stored.get("observation_count", 0))

        # Apply EMA smoothing
        smoothed = _apply_ema(prev_smoothed, raw_confidence)
        obs_count += 1

        # Determine action band
        if smoothed < IGNORE_THRESHOLD:
            action = "ignore"
        elif smoothed < OBSERVE_THRESHOLD:
            action = "observe"
        else:
            action = "update"

        logger.debug(
            "Preference %r — raw=%d  prev_smooth=%.1f  smooth=%d  action=%s",
            pref_key, raw_confidence, prev_smoothed, smoothed, action,
        )

        # Always update metadata (even on ignore — so smoothed tracks reality)
        new_metadata[pref_key] = {
            "smoothed_confidence": smoothed,
            "observation_count":   obs_count,
            "last_updated":        _now_iso(),
        }

        # Only touch the profile field in the UPDATE band
        if action == "update":
            field_updates = _profile_updates_for(pref_key, raw_value)
            if field_updates:
                # Conflict resolution: last-highest-confidence wins
                for col, val in field_updates.items():
                    existing_entry = profile_deltas.get(col)
                    if existing_entry is None:
                        profile_deltas[col] = (val, smoothed, pref_key)
                    else:
                        _, existing_conf, _ = existing_entry
                        if smoothed > existing_conf:
                            profile_deltas[col] = (val, smoothed, pref_key)

    # 5. Persist metadata (always)
    save_preference_metadata(student_username, new_metadata)

    # 6. Persist profile field updates (only if there are any)
    if profile_deltas:
        final_updates = {col: entry[0] for col, entry in profile_deltas.items()}
        updated = update_learning_profile(student_username, final_updates)
        if updated:
            logger.info(
                "Learning Profile updated for %s — fields: %s",
                student_username,
                list(final_updates.keys()),
            )
        else:
            logger.warning(
                "Learning Profile update FAILED for %s (repo returned False).",
                student_username,
            )
    else:
        logger.debug(
            "Learning Profile fields unchanged for %s "
            "(all preferences below UPDATE threshold or metadata-only).",
            student_username,
        )
