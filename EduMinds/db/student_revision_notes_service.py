import logging
import re
import json
from datetime import datetime, date, timedelta
import markdown

from db.core import get_connection
from ai.ai_service import ai_service
from ai.topic_normalizer import normalize_topic_name

logger = logging.getLogger(__name__)


def _parse_and_validate_dates(start_date_str=None, end_date_str=None):
    """
    Validates and normalizes date range strings (YYYY-MM-DD).
    Returns (start_date, end_date, start_dt_sql, end_dt_sql_exclusive, is_valid, error_msg, today_str).
    """
    today = date.today()
    today_str = today.isoformat()
    default_end = today
    default_start = today - timedelta(days=7)

    def _parse(d_str, fallback):
        if not d_str:
            return fallback
        try:
            return datetime.strptime(d_str.strip(), "%Y-%m-%d").date()
        except Exception:
            return fallback

    start_d = _parse(start_date_str, default_start)
    end_d = _parse(end_date_str, default_end)

    if end_d > today:
        return (
            start_d.isoformat(),
            end_d.isoformat(),
            f"{start_d.isoformat()} 00:00:00",
            f"{(end_d + timedelta(days=1)).isoformat()} 00:00:00",
            False,
            "End date cannot be in the future.",
            today_str,
        )

    if start_d > today:
        return (
            start_d.isoformat(),
            end_d.isoformat(),
            f"{start_d.isoformat()} 00:00:00",
            f"{(end_d + timedelta(days=1)).isoformat()} 00:00:00",
            False,
            "Start date cannot be in the future.",
            today_str,
        )

    if start_d > end_d:
        return (
            start_d.isoformat(),
            end_d.isoformat(),
            f"{start_d.isoformat()} 00:00:00",
            f"{(end_d + timedelta(days=1)).isoformat()} 00:00:00",
            False,
            "Start date cannot be after End date.",
            today_str,
        )

    start_dt_sql = f"{start_d.isoformat()} 00:00:00"
    end_dt_sql_exclusive = f"{(end_d + timedelta(days=1)).isoformat()} 00:00:00"

    return (
        start_d.isoformat(),
        end_d.isoformat(),
        start_dt_sql,
        end_dt_sql_exclusive,
        True,
        "",
        today_str,
    )


def _fetch_learning_activity_in_range(username, start_dt, end_dt_exclusive):
    """
    Retrieves academic learning data strictly for the given user within the date range.
    Uses exclusive upper bound (< end_dt_exclusive) to guarantee full day inclusivity.
    Excludes all counseling/mood/private communication records.
    """
    conn = get_connection()
    c = conn.cursor()

    # 1. AI Mentor Learning Signals (Primary Source)
    c.execute("""
        SELECT session_id, topic, intent, difficulty, confidence, created_at
        FROM learning_signals
        WHERE student_username = ? AND created_at >= ? AND created_at < ?
        ORDER BY created_at ASC
    """, (username, start_dt, end_dt_exclusive))
    signals = [dict(r) for r in c.fetchall()]

    # 1b. AI Mentor Sessions Fallback (Resilience when background signal extraction was dropped)
    covered_session_ids = {s.get("session_id") for s in signals if s.get("session_id")}
    c.execute("""
        SELECT session_id, title, pending_context, created_at
        FROM mentor_sessions
        WHERE username = ? AND created_at >= ? AND created_at < ?
        ORDER BY created_at ASC
    """, (username, start_dt, end_dt_exclusive))
    mentor_sessions_rows = [dict(r) for r in c.fetchall()]

    for ms in mentor_sessions_rows:
        sid = ms.get("session_id")
        if sid and sid in covered_session_ids:
            continue  # Already covered by primary learning_signals, prevent duplicate topic

        topic = ""
        intent = "Explain"

        # Safe extraction from structured pending_context
        pc_raw = ms.get("pending_context")
        if pc_raw:
            try:
                pc = json.loads(pc_raw) if isinstance(pc_raw, str) else pc_raw
                if isinstance(pc, dict):
                    raw_pc_topic = pc.get("topic", "").strip()
                    if raw_pc_topic and raw_pc_topic.lower() not in ("not set", "none", "general", "null"):
                        topic = raw_pc_topic
                        intent = pc.get("flow_type") or pc.get("action") or "Explain"
            except Exception:
                pass

        # Safe fallback to session title if pending_context did not yield topic
        if not topic:
            title = ms.get("title", "").strip()
            if title and title.lower() not in ("new study session", "hello message", "untitled", "general", "not set", "none"):
                topic = title

        if topic:
            signals.append({
                "session_id": sid,
                "topic": topic,
                "intent": intent,
                "difficulty": "",
                "confidence": "Medium",
                "created_at": ms.get("created_at", ""),
                "source": "mentor_sessions_fallback",
            })
            if sid:
                covered_session_ids.add(sid)

    # 2. AI Mentor Practice Attempts
    c.execute("""
        SELECT topic, flow_type, practice_type, difficulty, result, evaluation_confidence, feedback_summary, created_at
        FROM practice_attempts
        WHERE student_id = ? AND created_at >= ? AND created_at < ?
        ORDER BY created_at ASC
    """, (username, start_dt, end_dt_exclusive))
    practice_attempts = [dict(r) for r in c.fetchall()]

    # 3. AI Quiz Attempts
    c.execute("""
        SELECT subject, score, total, percentage, attempted_at
        FROM quiz_attempts
        WHERE username = ? AND attempted_at >= ? AND attempted_at < ?
        ORDER BY attempted_at ASC
    """, (username, start_dt, end_dt_exclusive))
    quizzes = [dict(r) for r in c.fetchall()]

    # 4. Study Plan Progress Completions
    c.execute("""
        SELECT topic, activity, status, completed_at
        FROM study_plan_progress
        WHERE student_id = ? AND completed_at >= ? AND completed_at < ?
        ORDER BY completed_at ASC
    """, (username, start_dt, end_dt_exclusive))
    study_completions = [dict(r) for r in c.fetchall()]

    conn.close()
    return signals, practice_attempts, quizzes, study_completions


def _aggregate_topics(signals, practice_attempts, quizzes, study_completions):
    """
    Aggregates learning records by normalized topic name and classifies mastery/need.
    """
    topics_map = {}

    def _ensure(topic_raw):
        if not topic_raw or not str(topic_raw).strip():
            return None
        norm = normalize_topic_name(str(topic_raw).strip())
        if norm not in topics_map:
            topics_map[norm] = {
                "topic": norm,
                "signals_count": 0,
                "intents": set(),
                "practice_total": 0,
                "practice_correct": 0,
                "practice_incorrect": 0,
                "mistakes": [],
                "quizzes": [],
                "study_activities": [],
            }
        return norm

    # Process signals
    for s in signals:
        norm = _ensure(s.get("topic"))
        if norm:
            topics_map[norm]["signals_count"] += 1
            if s.get("intent"):
                topics_map[norm]["intents"].add(s.get("intent"))

    # Process practice attempts
    for p in practice_attempts:
        norm = _ensure(p.get("topic"))
        if norm:
            topics_map[norm]["practice_total"] += 1
            res = str(p.get("result", "")).strip().lower()
            if "correct" in res or "master" in res or res == "1" or res == "pass":
                topics_map[norm]["practice_correct"] += 1
            else:
                topics_map[norm]["practice_incorrect"] += 1
                fb = p.get("feedback_summary", "").strip()
                if fb:
                    topics_map[norm]["mistakes"].append({
                        "practice_type": p.get("practice_type", "Practice"),
                        "result": p.get("result", "Incorrect"),
                        "feedback": fb,
                        "date": p.get("created_at", "")[:10]
                    })

    # Process quizzes
    for q in quizzes:
        norm = _ensure(q.get("subject"))
        if norm:
            topics_map[norm]["quizzes"].append({
                "score": q.get("score", 0),
                "total": q.get("total", 0),
                "percentage": q.get("percentage", 0.0),
                "date": q.get("attempted_at", "")[:10]
            })

    # Process study plan completions
    for sc in study_completions:
        norm = _ensure(sc.get("topic"))
        if norm:
            topics_map[norm]["study_activities"].append(sc.get("activity", "Activity"))

    # Classify each topic
    categories = {
        "needs_revision": [],
        "mostly_learned": [],
        "practiced": [],
        "unpracticed": [],
    }

    for topic_name, data in topics_map.items():
        total_p = data["practice_total"]
        inc_p = data["practice_incorrect"]
        cor_p = data["practice_correct"]
        quizzes_list = data["quizzes"]
        has_low_quiz = any(q["percentage"] < 60.0 for q in quizzes_list)

        # Classification rules:
        if inc_p > 0 or has_low_quiz:
            categories["needs_revision"].append(topic_name)
        elif total_p > 0:
            accuracy = (cor_p / total_p) * 100.0 if total_p > 0 else 0
            if accuracy >= 80.0:
                categories["mostly_learned"].append(topic_name)
            else:
                categories["practiced"].append(topic_name)
        elif quizzes_list:
            avg_quiz = sum(q["percentage"] for q in quizzes_list) / len(quizzes_list)
            if avg_quiz >= 80.0:
                categories["mostly_learned"].append(topic_name)
            else:
                categories["practiced"].append(topic_name)
        else:
            categories["unpracticed"].append(topic_name)

    return topics_map, categories


def _parse_quick_checks_from_markdown(markdown_text):
    """
    Extracts structured quick check question and answer cards from markdown text.
    Expected format in Markdown:
    1. **Question:** ...
       **Answer:** ...
    """
    quick_checks = []
    # Match patterns like: 1. **Question:** ... **Answer:** ...
    # or 1. [Question] \n Answer: ...
    qc_section = ""
    if "## Quick Check" in markdown_text:
        qc_section = markdown_text.split("## Quick Check", 1)[1]
    elif "# Quick Check" in markdown_text:
        qc_section = markdown_text.split("# Quick Check", 1)[1]

    if qc_section:
        pattern = re.compile(
            r"(?:^|\n)\s*(\d+)[\.\)]\s*(?:\*\*)?(?:Question:?)?(?:\*\*)?\s*(.+?)\n\s*(?:\*\*)?(?:Answer:?)?(?:\*\*)?\s*(.+?)(?=(?:\n\s*\d+[\.\)]|\Z))",
            re.DOTALL | re.IGNORECASE,
        )
        for match in pattern.finditer(qc_section):
            num = match.group(1)
            q_text = match.group(2).strip().strip("*").strip()
            a_text = match.group(3).strip().strip("*").strip()
            if q_text and a_text:
                quick_checks.append({
                    "number": num,
                    "question": q_text,
                    "answer": a_text
                })

    return quick_checks


def generate_smart_revision_notes(username, start_date=None, end_date=None):
    """
    Service to generate date-based Smart Revision Notes for a student.
    Analyzes actual academic activity (learning signals, practice attempts, quizzes, study progress)
    between start_date and end_date.
    """
    # 1. Parse and validate date range
    start_d_str, end_d_str, start_dt, end_dt, is_valid, err_msg, today_str = _parse_and_validate_dates(
        start_date, end_date
    )

    if not is_valid:
        return {
            "success": False,
            "has_activity": False,
            "error_message": err_msg,
            "start_date": start_d_str,
            "end_date": end_d_str,
            "today": today_str,
            "topics": [],
            "topic_categories": {
                "needs_revision": [],
                "mostly_learned": [],
                "practiced": [],
                "unpracticed": [],
            },
            "summary_stats": {
                "topics_count": 0,
                "practice_count": 0,
                "quiz_count": 0,
                "signals_count": 0,
                "mistakes_count": 0,
            },
            "notes_markdown": "",
            "notes_html": f"<div class='p-4 text-xs font-semibold text-rose-300 bg-rose-500/10 border border-rose-500/20 rounded-xl'>{err_msg}</div>",
            "mistakes_analyzed": 0,
            "quick_checks": [],
        }

    # 2. Fetch learning activity strictly for username in date range
    signals, practice_attempts, quizzes, study_completions = _fetch_learning_activity_in_range(
        username, start_dt, end_dt
    )

    total_activity_count = len(signals) + len(practice_attempts) + len(quizzes) + len(study_completions)

    # 3. Aggregate topics
    topics_map, categories = _aggregate_topics(signals, practice_attempts, quizzes, study_completions)
    all_topics = sorted(list(topics_map.keys()))

    total_mistakes = sum(len(d["mistakes"]) for d in topics_map.values())

    summary_stats = {
        "topics_count": len(all_topics),
        "practice_count": len(practice_attempts),
        "quiz_count": len(quizzes),
        "signals_count": len(signals),
        "mistakes_count": total_mistakes,
    }

    # 4. Handle Empty Activity State
    if total_activity_count == 0 or len(all_topics) == 0:
        empty_msg = f"No academic learning activity was recorded between {start_d_str} and {end_d_str}."
        return {
            "success": True,
            "has_activity": False,
            "error_message": "",
            "start_date": start_d_str,
            "end_date": end_d_str,
            "today": today_str,
            "topics": [],
            "topic_categories": categories,
            "summary_stats": summary_stats,
            "notes_markdown": "",
            "notes_html": "",
            "mistakes_analyzed": 0,
            "quick_checks": [],
        }

    # 5. Build Academic Context for AI Prompt
    topics_overview_lines = []
    for t in all_topics:
        td = topics_map[t]
        status = (
            "Needs Revision (Mistakes Logged)"
            if t in categories["needs_revision"]
            else (
                "Mostly Learned"
                if t in categories["mostly_learned"]
                else ("Practiced" if t in categories["practiced"] else "Discussed (No Practice Yet)")
            )
        )
        topics_overview_lines.append(f"- **{t}**: {status} (Practice: {td['practice_total']}, Mistakes: {td['practice_incorrect']}, AI Discussions: {td['signals_count']})")

    topics_context = "\n".join(topics_overview_lines)

    mistakes_context_lines = []
    for t, td in topics_map.items():
        for m in td["mistakes"][:5]:  # Limit per topic
            mistakes_context_lines.append(f"Topic: {t} | Practice: {m['practice_type']} | Result: {m['result']} | Feedback: {m['feedback']}")

    mistakes_context = "\n".join(mistakes_context_lines[:12]) if mistakes_context_lines else "No major mistakes recorded during this period."

    system_prompt = (
        "You are an expert AI Academic Mentor for university engineering/computer science students.\n"
        f"Generate focused, high-yield Smart Revision Notes strictly based on what the student studied between {start_d_str} and {end_d_str}.\n"
        "Do NOT invent topics that the student did not study.\n"
        "Format the output in strict, perfectly formatted Markdown (always use a blank line before lists).\n"
        "Remove all conversational filler (e.g. 'Congratulations', 'Let us dive in', 'Welcome').\n"
        "Keep explanations crisp, modular, and easy to scan before exams.\n\n"
        "Use this EXACT structure:\n\n"
        f"# Smart Revision Notes ({start_d_str} to {end_d_str})\n"
        "Personalized revision based on your study history during this period.\n\n"
        "## Topics You Studied\n\n"
        "[List the topics studied with High/Medium/Low Priority based on whether they need revision]\n\n"
        "## Key Concepts\n\n"
        "### [Topic Name]\n"
        "- [Key principle or formula]\n"
        "- [Core technical concept]\n"
        "**Remember**\n"
        "[One memorable memory anchor or tip]\n\n"
        "## Common Mistakes & Solutions\n\n"
        "[Specific corrections for mistakes the student made during this period]\n"
        "- [Mistake / Misconception]: [Direct solution / rule]\n\n"
        "## Quick Revision\n\n"
        "- [High-yield takeaway 1]\n"
        "- [High-yield takeaway 2]\n\n"
        "## Quick Check\n\n"
        "1. **Question:** [Direct question on weak or key topic]\n"
        "   **Answer:** [Clear, direct answer]\n\n"
        "2. **Question:** [Direct question on weak or key topic]\n"
        "   **Answer:** [Clear, direct answer]\n\n"
        "3. **Question:** [Direct question on weak or key topic]\n"
        "   **Answer:** [Clear, direct answer]\n"
    )

    user_prompt = (
        f"Generate Smart Revision Notes for learning activity between {start_d_str} and {end_d_str}.\n\n"
        f"Topics Studied and Classification:\n{topics_context}\n\n"
        f"Recent Mistakes and AI Feedback:\n{mistakes_context}\n"
    )

    # 6. Generate with ai_service or robust fallback
    notes_markdown = ""
    if ai_service.is_available():
        try:
            notes_markdown = ai_service.generate(prompt=user_prompt, system=system_prompt, max_tokens=1600)
        except Exception as gen_err:
            logger.warning("AI generation failed for revision notes: %s", gen_err)
            notes_markdown = ""

    # Deterministic fallback if AI service fails/offline
    if not notes_markdown or not notes_markdown.strip():
        fallback_lines = [
            f"# Smart Revision Notes ({start_d_str} to {end_d_str})",
            "Personalized revision compiled from your recorded study activity.",
            "",
            "## Topics You Studied",
            "",
        ]
        for t in all_topics:
            priority = "High Priority" if t in categories["needs_revision"] else "Medium Priority"
            fallback_lines.append(f"- **{t}** — {priority}")

        fallback_lines.extend(["", "## Key Concepts", ""])
        for t in all_topics[:5]:
            fallback_lines.extend([
                f"### {t}",
                f"- Review the foundational principles of {t}.",
                "- Pay close attention to syntax, edge cases, and standard algorithms.",
                "**Remember**",
                f"Master {t} through active problem solving and code practice.",
                "",
            ])

        if mistakes_context_lines:
            fallback_lines.extend(["## Common Mistakes & Solutions", ""])
            for m in mistakes_context_lines[:6]:
                fallback_lines.append(f"- {m}")
            fallback_lines.append("")

        fallback_lines.extend([
            "## Quick Check",
            "",
            f"1. **Question:** What is the primary concept behind {all_topics[0]}?",
            f"   **Answer:** Review your notes on {all_topics[0]} and verify the core definitions.",
            "",
        ])
        if len(all_topics) > 1:
            fallback_lines.extend([
                f"2. **Question:** What is a common pitfall when working with {all_topics[1]}?",
                f"   **Answer:** Refer to your recent practice attempt feedback to correct misconceptions.",
                "",
            ])

        notes_markdown = "\n".join(fallback_lines)

    # Badge formatting for priority pills
    def _badge_replacer(match):
        priority = match.group(1).capitalize()
        if priority == "High":
            color_class = "bg-rose-500/15 text-rose-300 border-rose-500/30"
        elif priority == "Medium":
            color_class = "bg-amber-500/15 text-amber-300 border-amber-500/30"
        else:
            color_class = "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
        return f'<span class="inline-block px-2 py-0.5 text-[10px] font-bold rounded-full border {color_class} uppercase tracking-wider">{priority} PRIORITY</span>'

    notes_markdown = re.sub(r"(?i)\b(High|Medium|Low)\s+Priority\b", _badge_replacer, notes_markdown)

    # Extract Quick Checks for interactive UI
    quick_checks = _parse_quick_checks_from_markdown(notes_markdown)

    # Convert Markdown to HTML
    notes_html = markdown.markdown(notes_markdown, extensions=["fenced_code", "tables"])

    return {
        "success": True,
        "has_activity": True,
        "error_message": "",
        "start_date": start_d_str,
        "end_date": end_d_str,
        "today": today_str,
        "topics": all_topics,
        "topic_categories": categories,
        "summary_stats": summary_stats,
        "notes_markdown": notes_markdown,
        "notes_html": notes_html,
        "mistakes_analyzed": total_mistakes,
        "quick_checks": quick_checks,
    }
