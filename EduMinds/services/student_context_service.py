"""
EduMinds AI - Shared Student Personalization Context Builder  (Stage 5C)
========================================================================
Single entry point for gathering a student's normalized learning context.
Both the local resource recommendation engine and the online resource
ranking system consume the output of this module.

WHY THIS EXISTS
---------------
Stages 5A and 5B independently duplicated 5-7 database queries each.
Any new personalization signal had to be added in two places. This
module eliminates that duplication: one function, one place, consistent
output for all recommendation consumers.

CONTRACT
--------
* build_student_context(username, database_manager) is the ONLY public API.
* Every query is parameterized by username - never shared across students.
* No global mutable state; the returned dict is a fresh object per call.
* Every individual data source is wrapped in try/except; partial failures
  return a partial context - recommendations degrade gracefully.
* The function NEVER raises; on total failure it returns an empty-signals
  context so the caller can proceed without personalization.

PRIVACY BOUNDARY (ABSOLUTE)
----------------------------
This module will NEVER query:
  - ai_chats          (AI Counselor conversations)
  - counselor_requests (counseling reasons / AI summaries)
  - human_chats       (human counselor messages)
  - mood_logs         (mood/emotion notes)
  - appointments.internal_notes
  - Any mental-health, crisis, or wellness data
"""

import json
import re
import logging

logger = logging.getLogger(__name__)

# Preference confidence threshold (reuses existing application constant)
# From: ai/mentor_module/adaptive_context_builder.py  ADAPT_THRESHOLD = 80
PREF_CONFIDENCE_THRESHOLD = 80

# Known preference metadata keys that are safe to surface
_SAFE_PREF_KEYS = frozenset({
    "prefers_examples",
    "prefers_code",
    "prefers_short_answers",
    "prefers_detailed_teaching",
    "exam_focused",
    "interview_focused",
    "quiz_seeker",
    "revision_focused",
    "high_follow_up",
})

# Number of recent learning-signal rows to read
_SIGNAL_TOPIC_LIMIT = 10


def build_student_context(username, database_manager=None):
    """
    Build and return a normalized student learning context dict.

    Parameters
    ----------
    username : str
        The authenticated student's username (from Flask session).
    database_manager : optional
        The application's database_manager object. Passed in so the
        function does not need to import it at module level.

    Returns
    -------
    dict - Always a complete dict (some lists may be empty on failure).
    """
    ctx = _empty_context()

    if not username or not username.strip():
        return ctx

    username = username.strip()

    _load_profile(ctx, username, database_manager)
    _load_learning_profile(ctx, username)
    _load_academic_memory(ctx, username)
    _load_learning_signals(ctx, username)
    _load_roadmap(ctx, username)
    _load_practice_history(ctx, username)
    _load_topic_mastery(ctx, username)
    _load_academic_performance(ctx, username)
    _load_career_goals(ctx, username)
    _finalize(ctx)

    return ctx


# =============================================================================
# Internal helpers
# =============================================================================

def _empty_context():
    """Return a fully-typed empty context dict."""
    return {
        "current_topics": [],
        "last_topic": "",
        "roadmap_topics": [],
        "pending_roadmap_topics": [],
        "completed_roadmap_topics": [],
        "weak_topics": [],
        "revision_topics": [],
        "low_performance_subjects": [],
        "mastered_topics": [],
        "strong_topics": [],
        "recent_practice_topics": [],
        "repeated_practice_topics": [],
        "high_need_topics": [],
        "target_skill": "",
        "department": "",
        "year_of_study": "",
        "career_goals": [],
        "goal_tokens": set(),
        "learning_style": "",
        "likes_code": True,
        "likes_examples": True,
        "likes_diagrams": True,
        "likes_exam_answers": True,
        "preferred_explanation_style": "",
        "preferred_response_length": "",
        "active_preferences": set(),
        "mastery_signals": {},
        "practice_counts": {},
    }


def _norm(text):
    """Normalize to lowercase stripped string."""
    return (text or "").strip().lower()


def _norm_list(raw_json_or_list):
    """
    Parse a JSON list string or pass-through a list.
    Returns a deduplicated list of normalized non-empty strings.
    """
    if not raw_json_or_list:
        return []
    if isinstance(raw_json_or_list, list):
        items = raw_json_or_list
    elif isinstance(raw_json_or_list, str) and raw_json_or_list.startswith("["):
        try:
            items = json.loads(raw_json_or_list)
        except Exception:
            return []
    else:
        return []
    seen = set()
    result = []
    for item in items:
        n = _norm(str(item))
        if n and n not in seen:
            seen.add(n)
            result.append(n)
    return result


def _normalize_year(raw):
    """
    Normalize year_of_study to a simple category: 1st, 2nd, 3rd, 4th, postgrad, or empty string.
    Handles common formats: '2nd Year', '2', 'Third Year', '4th year', 'masters' etc.
    Returns empty string if unable to parse reliably.
    """
    if not raw:
        return ""
    s = raw.strip().lower()
    for digit, label in [("1", "1st"), ("2", "2nd"), ("3", "3rd"), ("4", "4th")]:
        if s.startswith(digit):
            return label
    word_map = {
        "first": "1st", "one": "1st",
        "second": "2nd", "two": "2nd",
        "third": "3rd", "three": "3rd",
        "fourth": "4th", "four": "4th",
        "fifth": "5th", "five": "5th",
        "master": "postgrad", "masters": "postgrad",
        "pg": "postgrad", "post": "postgrad",
        "phd": "postgrad", "doctorate": "postgrad",
    }
    for word, label in word_map.items():
        if word in s:
            return label
    return s[:20] if len(s) <= 20 else ""


def _get_connection():
    """Import and return a DB connection using the application core module."""
    from db.core import get_connection
    return get_connection()


# -----------------------------------------------------------------------------

def _load_profile(ctx, username, database_manager):
    """Load basic profile fields: target_skill, department, year_of_study."""
    try:
        prof = {}
        if database_manager is not None and hasattr(database_manager, "get_profile"):
            prof = database_manager.get_profile(username) or {}
        else:
            conn = _get_connection()
            c = conn.cursor()
            c.execute(
                "SELECT skill, department, year_of_study FROM profiles WHERE username = ?",
                (username,)
            )
            row = c.fetchone()
            conn.close()
            if row:
                prof = dict(row)

        raw_skill = (prof.get("skill") or "").strip()
        if raw_skill.lower() not in ("not set", "none", ""):
            ctx["target_skill"] = raw_skill.lower()

        ctx["department"] = _norm(prof.get("department") or "")
        ctx["year_of_study"] = _normalize_year(prof.get("year_of_study") or "")

    except Exception as e:
        logger.debug("StudentContext: profile load failed for %s: %s", username, e)


def _load_learning_profile(ctx, username):
    """
    Load the full learning_profile row: last_topic, topic lists,
    learning preferences, and preference_metadata (Sprint 5.2.3).
    """
    try:
        conn = _get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT last_topic,
                   weak_topics, revision_topics, mastered_topics, strong_topics,
                   learning_style, likes_code, likes_examples, likes_diagrams,
                   likes_exam_answers, preferred_explanation_style,
                   preferred_response_length, preference_metadata
            FROM learning_profile WHERE student_id = ?
        """, (username,))
        row = c.fetchone()
        conn.close()

        if not row:
            return

        lp = dict(row)

        ctx["last_topic"] = _norm(lp.get("last_topic") or "")

        ctx["weak_topics"]     = _norm_list(lp.get("weak_topics"))
        ctx["revision_topics"] = _norm_list(lp.get("revision_topics"))
        ctx["mastered_topics"] = _norm_list(lp.get("mastered_topics"))
        ctx["strong_topics"]   = _norm_list(lp.get("strong_topics"))

        ls = _norm(lp.get("learning_style") or "")
        if ls and ls != "not set":
            ctx["learning_style"] = ls

        def _bool_pref(val, default=True):
            if val is None:
                return default
            return bool(int(val))

        ctx["likes_code"]         = _bool_pref(lp.get("likes_code"), True)
        ctx["likes_examples"]     = _bool_pref(lp.get("likes_examples"), True)
        ctx["likes_diagrams"]     = _bool_pref(lp.get("likes_diagrams"), True)
        ctx["likes_exam_answers"] = _bool_pref(lp.get("likes_exam_answers"), True)
        ctx["preferred_explanation_style"] = _norm(lp.get("preferred_explanation_style") or "")
        ctx["preferred_response_length"]   = _norm(lp.get("preferred_response_length") or "")

        # Preference metadata - only activate preferences at/above threshold
        raw_meta = lp.get("preference_metadata") or "{}"
        try:
            meta = json.loads(raw_meta) if isinstance(raw_meta, str) else {}
            for pref_key in _SAFE_PREF_KEYS:
                entry = meta.get(pref_key, {})
                if isinstance(entry, dict):
                    confidence = entry.get("smoothed_confidence", 0)
                    try:
                        if float(confidence) >= PREF_CONFIDENCE_THRESHOLD:
                            ctx["active_preferences"].add(pref_key)
                    except (TypeError, ValueError):
                        pass
        except Exception:
            pass

    except Exception as e:
        logger.debug("StudentContext: learning_profile load failed for %s: %s", username, e)


def _load_academic_memory(ctx, username):
    """Fallback for learning_style if not already set."""
    try:
        conn = _get_connection()
        c = conn.cursor()
        c.execute("SELECT learning_style FROM academic_memory WHERE username = ?", (username,))
        row = c.fetchone()
        conn.close()
        if row and row["learning_style"] and not ctx["learning_style"]:
            ls = _norm(row["learning_style"])
            if ls and ls != "not set":
                ctx["learning_style"] = ls
    except Exception as e:
        logger.debug("StudentContext: academic_memory load failed for %s: %s", username, e)


def _load_learning_signals(ctx, username):
    """
    Read recent structured learning signals (Sprint 5.2.1).
    Only the topic field is used - raw messages are never read.
    """
    try:
        conn = _get_connection()
        c = conn.cursor()
        c.execute("""
            SELECT DISTINCT topic FROM learning_signals
            WHERE student_username = ? AND topic != ''
            ORDER BY created_at DESC
            LIMIT ?
        """, (username, _SIGNAL_TOPIC_LIMIT))
        rows = c.fetchall()
        conn.close()

        seen = set(ctx["current_topics"])
        for row in rows:
            t = _norm(row["topic"])
            if t and t not in seen:
                ctx["current_topics"].append(t)
                seen.add(t)
    except Exception as e:
        logger.debug("StudentContext: learning_signals load failed for %s: %s", username, e)


def _load_roadmap(ctx, username):
    """
    Read latest study plan and study_plan_progress to distinguish
    pending vs completed roadmap tasks.
    """
    try:
        conn = _get_connection()
        c = conn.cursor()

        c.execute(
            "SELECT generated_plan FROM study_plans "
            "WHERE username = ? ORDER BY created_at DESC LIMIT 1",
            (username,)
        )
        plan_row = c.fetchone()

        all_plan_topics = []
        if plan_row and plan_row["generated_plan"]:
            try:
                plan_data = json.loads(plan_row["generated_plan"])
                if isinstance(plan_data, dict):
                    for task in plan_data.get("tasks", []):
                        if isinstance(task, dict) and task.get("topic"):
                            t = _norm(task["topic"])
                            if t and t not in all_plan_topics:
                                all_plan_topics.append(t)
                        elif isinstance(task, str):
                            t = _norm(task)
                            if t and t not in all_plan_topics:
                                all_plan_topics.append(t)
                elif isinstance(plan_data, list):
                    for item in plan_data:
                        if isinstance(item, dict):
                            for topic in item.get("topics", []):
                                t = _norm(str(topic))
                                if t and t not in all_plan_topics:
                                    all_plan_topics.append(t)
                            if item.get("topic"):
                                t = _norm(str(item["topic"]))
                                if t and t not in all_plan_topics:
                                    all_plan_topics.append(t)
            except Exception:
                pass

        c.execute(
            "SELECT DISTINCT topic FROM study_plan_progress "
            "WHERE student_id = ? AND status = 'Completed'",
            (username,)
        )
        completed_set = {_norm(r["topic"]) for r in c.fetchall() if r["topic"]}
        conn.close()

        ctx["roadmap_topics"]           = list(all_plan_topics)
        ctx["completed_roadmap_topics"] = [t for t in all_plan_topics if t in completed_set]
        ctx["pending_roadmap_topics"]   = [t for t in all_plan_topics if t not in completed_set]

    except Exception as e:
        logger.debug("StudentContext: roadmap load failed for %s: %s", username, e)


def _load_practice_history(ctx, username):
    """
    Recent and repeated practice topics from practice_attempts.
    High-repeat count is preserved as a neutral behavioral signal;
    interpretation is left to the calling recommendation engine.
    """
    try:
        conn = _get_connection()
        c = conn.cursor()

        c.execute(
            "SELECT DISTINCT topic FROM practice_attempts "
            "WHERE student_id = ? ORDER BY id DESC LIMIT 10",
            (username,)
        )
        ctx["recent_practice_topics"] = [
            _norm(r["topic"]) for r in c.fetchall() if r["topic"]
        ]

        c.execute(
            "SELECT topic FROM practice_attempts "
            "WHERE student_id = ? ORDER BY id DESC LIMIT 20",
            (username,)
        )
        counts = {}
        for r in c.fetchall():
            t = _norm(r["topic"])
            if t:
                counts[t] = counts.get(t, 0) + 1

        ctx["repeated_practice_topics"] = [t for t, n in counts.items() if n > 1]
        ctx["practice_counts"] = counts
        conn.close()

    except Exception as e:
        logger.debug("StudentContext: practice_history load failed for %s: %s", username, e)


def _load_topic_mastery(ctx, username):
    """
    Read all topic mastery records.
    - Builds mastery_signals dict for fine-grained caller use.
    - Augments weak_topics and mastered_topics from mastery records.
    - Computes high_need_topics: high attempt_count + low mastery_score.
    """
    try:
        conn = _get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT topic, mastery_score, mastery_level, attempt_count "
            "FROM topic_mastery WHERE student_id = ?",
            (username,)
        )
        rows = c.fetchall()
        conn.close()

        weak_set     = set(ctx["weak_topics"])
        mastered_set = set(ctx["mastered_topics"])
        high_need    = []

        for row in rows:
            topic    = _norm(row["topic"])
            score    = float(row["mastery_score"] or 0.0)
            level    = _norm(row["mastery_level"] or "")
            attempts = int(row["attempt_count"] or 0)

            if not topic:
                continue

            ctx["mastery_signals"][topic] = {
                "score": score,
                "level": level,
                "attempts": attempts,
            }

            if (level == "needs revision" or score < 60.0) and topic not in weak_set:
                ctx["weak_topics"].append(topic)
                weak_set.add(topic)

            if (level == "mastered" or score >= 90.0) and topic not in mastered_set:
                ctx["mastered_topics"].append(topic)
                mastered_set.add(topic)

            # High need: 3+ attempts but mastery still below 50
            if attempts >= 3 and score < 50.0:
                high_need.append(topic)

        ctx["high_need_topics"] = high_need

    except Exception as e:
        logger.debug("StudentContext: topic_mastery load failed for %s: %s", username, e)


def _load_academic_performance(ctx, username):
    """Low-performing subjects (avg_score < 60)."""
    try:
        conn = _get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT subject, avg_score FROM academic_performance "
            "WHERE username = ? OR session_id = ?",
            (username, username)
        )
        for row in c.fetchall():
            if row["subject"] and row["avg_score"] is not None:
                try:
                    if float(row["avg_score"]) < 60.0:
                        subj = _norm(row["subject"])
                        if subj:
                            ctx["low_performance_subjects"].append(subj)
                except (TypeError, ValueError):
                    pass
        conn.close()
    except Exception as e:
        logger.debug("StudentContext: academic_performance load failed for %s: %s", username, e)


def _load_career_goals(ctx, username):
    """Career goals and tokenized goal words for soft matching."""
    try:
        conn = _get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT title, description FROM student_goals WHERE username = ?",
            (username,)
        )
        goals = []
        token_set = set()
        for row in c.fetchall():
            title = (row["title"] or "").strip()
            desc  = (row["description"] or "").strip()
            if title:
                goals.append({"title": title, "description": desc})
                combined = "{} {}".format(title, desc).lower()
                token_set.update(
                    w for w in re.split(r"\W+", combined) if len(w) > 3
                )
        ctx["career_goals"] = goals
        ctx["goal_tokens"]  = token_set
        conn.close()
    except Exception as e:
        logger.debug("StudentContext: career_goals load failed for %s: %s", username, e)


def _finalize(ctx):
    """
    Build current_topics from last_topic + learning_signal topics.
    Ensure last_topic is at the front if present.
    Deduplicate all list fields in-place.
    """
    if ctx["last_topic"] and ctx["last_topic"] not in ctx["current_topics"]:
        ctx["current_topics"].insert(0, ctx["last_topic"])

    for key in (
        "current_topics", "roadmap_topics", "pending_roadmap_topics",
        "completed_roadmap_topics", "weak_topics", "revision_topics",
        "low_performance_subjects", "mastered_topics", "strong_topics",
        "recent_practice_topics", "repeated_practice_topics", "high_need_topics",
    ):
        seen = set()
        deduped = []
        for item in ctx[key]:
            if item not in seen:
                seen.add(item)
                deduped.append(item)
        ctx[key] = deduped
