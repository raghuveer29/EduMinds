"""
EduMinds AI – Student Risk Scoring Engine
==========================================
Rule-based, fully interpretable risk assessment.
No ML model required — works offline with existing DB data.

Public API
----------
compute_risk_score(username)  →  dict

    {
        "username":    str,
        "score":       int,          # raw accumulated score (0–20+)
        "level":       str,          # "LOW" | "MEDIUM" | "HIGH"
        "reasons":     list[str],    # human-readable explanation lines
        "badge":       str,          # compact label for UI chips  e.g. "🟡 MEDIUM"
        "advice":      str,          # one-line counselor action note
    }
"""

import datetime as _dt

import database_manager as _db
import ai_engine as _ai


# ─────────────────────────────────────────────────────────────────────────────
# SCORING CONSTANTS  (tune these without touching logic)
# ─────────────────────────────────────────────────────────────────────────────

# Mood thresholds
_MOOD_LOW_THRESHOLD     = 4      # avg below this → risk points
_MOOD_VERY_LOW          = 3      # avg below this → extra risk points
_MOOD_CONSEC_THRESHOLD  = 4      # mood value that counts as "low" in a run
_MOOD_CONSEC_DAYS       = 3      # how many consecutive low days = risk

# Points per factor
_PTS_AVG_MOOD_LOW       = 3      # 7-day avg < 4
_PTS_AVG_MOOD_VERY_LOW  = 2      # 7-day avg < 3  (stacks with above)
_PTS_CONSECUTIVE_LOW    = 3      # 3+ consecutive days with mood < 4
_PTS_CRISIS_KEYWORD     = 5      # any crisis keyword in recent chat (per hit, capped at 5)
_PTS_NEG_EMOTION_FREQ   = 2      # ≥50 % of recent emotion tags are negative
_PTS_NO_LOGS_WEEK       = 1      # no mood entries in the last 7 days (disengagement signal)
_PTS_DECLINING_TREND    = 2      # mood trend is "decreasing" over the window

# Thresholds for level bands
_LEVEL_HIGH_MIN         = 8      # score >= 8  → HIGH
_LEVEL_MEDIUM_MIN       = 4      # score >= 4  → MEDIUM
                                 # score <  4  → LOW

# Emotions treated as negative for frequency analysis
_NEGATIVE_EMOTIONS = {"sadness", "anxiety", "anger", "fear", "disgust"}

# Recent chat messages to scan for crisis keywords (last N user messages)
_CHAT_SCAN_LIMIT        = 20

# Number of days that counts as "recent" for mood data
_MOOD_WINDOW_DAYS       = 7


# ─────────────────────────────────────────────────────────────────────────────
# INTERNAL HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _parse_date(ts_str):
    """Parse a SQLite timestamp string → date. Returns today on failure."""
    if not ts_str:
        return _dt.date.today()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return _dt.datetime.strptime(ts_str[:19], fmt).date()
        except ValueError:
            continue
    return _dt.date.today()


def _window_logs(mood_logs, days=_MOOD_WINDOW_DAYS):
    """Return entries whose timestamp falls within the last `days` days."""
    cutoff = _dt.date.today() - _dt.timedelta(days=days)
    return [m for m in mood_logs if _parse_date(m.get("timestamp")) >= cutoff]


def _consecutive_low_run(mood_logs, threshold=_MOOD_CONSEC_THRESHOLD,
                          run_needed=_MOOD_CONSEC_DAYS):
    """Return True if there's a run of `run_needed` consecutive low-mood entries."""
    sorted_logs = sorted(mood_logs, key=lambda m: m.get("timestamp", ""))
    run = 0
    for entry in sorted_logs:
        if entry["mood"] < threshold:
            run += 1
            if run >= run_needed:
                return True
        else:
            run = 0
    return False


def _mood_slope(values):
    """
    Linear regression slope over mood values.
    Returns 'decreasing' if slope <= -0.3 per step, else 'other'.
    """
    n = len(values)
    if n < 3:
        return "other"
    xs = list(range(n))
    xm = sum(xs) / n
    ym = sum(values) / n
    num = sum((x - xm) * (y - ym) for x, y in zip(xs, values))
    den = sum((x - xm) ** 2 for x in xs)
    slope = num / den if den else 0.0
    return "decreasing" if slope <= -0.3 else "other"


def _scan_crisis_in_chats(chat_history):
    """
    Count how many distinct crisis keywords appear across the user's
    recent counselor chat messages (user side only).
    Capped at 1 so a single message with multiple keywords still gives
    the same weight as several messages.
    """
    user_messages = [
        m["message"] for m in chat_history
        if m.get("role") == "user"
    ]
    combined = " ".join(user_messages).lower()
    hits = sum(1 for kw in _ai._CRISIS_KEYWORDS if kw in combined)
    return min(hits, 1)   # cap: detected or not, not multiplied per keyword


# ─────────────────────────────────────────────────────────────────────────────
# MAIN PUBLIC FUNCTION
# ─────────────────────────────────────────────────────────────────────────────

def compute_risk_score(username):
    """
    Compute a mental-health risk score for a student from existing DB data.

    Args:
        username (str): The student's username as stored in the database.

    Returns:
        dict with keys:
            username  (str)
            score     (int)   raw accumulated risk points
            level     (str)   "LOW" | "MEDIUM" | "HIGH"
            reasons   (list)  each scoring factor that fired, in plain English
            badge     (str)   compact emoji label for UI chips
            advice    (str)   one-line counselor action note
    """
    score   = 0
    reasons = []

    # ── 1. Fetch data ─────────────────────────────────────────────────────────
    mood_logs    = _db.get_mood_history(username, limit=14)       # up to 14 entries
    chat_history = _db.get_ai_chat_history(username,              # last 20 messages
                                           chat_type="counselor",
                                           limit=_CHAT_SCAN_LIMIT)
    recent_logs  = _window_logs(mood_logs, days=_MOOD_WINDOW_DAYS)

    # ── 2. Factor: 7-day average mood ─────────────────────────────────────────
    if recent_logs:
        week_values = [m["mood"] for m in recent_logs]
        week_avg    = sum(week_values) / len(week_values)

        if week_avg < _MOOD_VERY_LOW:
            score  += _PTS_AVG_MOOD_LOW + _PTS_AVG_MOOD_VERY_LOW
            reasons.append(
                f"7-day average mood is very low ({week_avg:.1f}/10 — below {_MOOD_VERY_LOW})"
            )
        elif week_avg < _MOOD_LOW_THRESHOLD:
            score  += _PTS_AVG_MOOD_LOW
            reasons.append(
                f"7-day average mood is low ({week_avg:.1f}/10 — below {_MOOD_LOW_THRESHOLD})"
            )
    else:
        # No logs this week → disengagement signal
        score  += _PTS_NO_LOGS_WEEK
        reasons.append("No mood entries logged in the past 7 days (disengagement signal)")

    # ── 3. Factor: consecutive low-mood days ──────────────────────────────────
    if recent_logs and _consecutive_low_run(recent_logs):
        score  += _PTS_CONSECUTIVE_LOW
        reasons.append(
            f"{_MOOD_CONSEC_DAYS}+ consecutive days with mood below "
            f"{_MOOD_CONSEC_THRESHOLD}/10"
        )

    # ── 4. Factor: declining mood trend ───────────────────────────────────────
    if recent_logs and len(recent_logs) >= 3:
        vals = sorted(recent_logs, key=lambda m: m.get("timestamp", ""))
        vals = [m["mood"] for m in vals]
        if _mood_slope(vals) == "decreasing":
            score  += _PTS_DECLINING_TREND
            reasons.append("Mood has been steadily declining over the past week")

    # ── 5. Factor: crisis keywords in chat history ────────────────────────────
    crisis_hits = _scan_crisis_in_chats(chat_history)
    if crisis_hits:
        score  += _PTS_CRISIS_KEYWORD
        reasons.append(
            "Crisis-related language detected in recent counselor chat messages"
        )

    # ── 6. Factor: frequent negative emotions ────────────────────────────────
    all_tags = [
        m.get("emotion_tag", "").lower()
        for m in mood_logs
        if m.get("emotion_tag")
    ]
    if all_tags:
        neg_count  = sum(1 for t in all_tags if t in _NEGATIVE_EMOTIONS)
        neg_ratio  = neg_count / len(all_tags)
        if neg_ratio >= 0.50:
            score  += _PTS_NEG_EMOTION_FREQ
            reasons.append(
                f"Negative emotions account for {neg_ratio:.0%} of logged mood entries "
                f"({neg_count}/{len(all_tags)})"
            )

    # ── 7. Determine level ────────────────────────────────────────────────────
    if score >= _LEVEL_HIGH_MIN:
        level  = "HIGH"
        badge  = "🔴 HIGH"
        advice = (
            "This student shows multiple risk indicators. "
            "Consider proactive outreach and a counseling session."
        )
    elif score >= _LEVEL_MEDIUM_MIN:
        level  = "MEDIUM"
        badge  = "🟡 MEDIUM"
        advice = (
            "Some risk indicators present. "
            "Monitor closely and check in if mood continues to decline."
        )
    else:
        level  = "LOW"
        badge  = "🟢 LOW"
        advice = "No significant risk indicators at this time. Continue regular monitoring."

    # ── 8. Default reason if nothing fired ───────────────────────────────────
    if not reasons:
        reasons.append("No risk indicators detected in available data")

    return {
        "username": username,
        "score":    score,
        "level":    level,
        "reasons":  reasons,
        "badge":    badge,
        "advice":   advice,
    }
