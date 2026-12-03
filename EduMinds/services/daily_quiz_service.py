"""
EduMinds AI – Daily Quiz Generation & Evaluation Service (Phase 2, Stage 2)
===========================================================================
- Allocates exactly 16 questions (target 8 AI Tutor + 8 AI Mentor, redistributed
  when one source has no topics) strictly from today's learned topics.
- Generates MCQs + 3–4 coding questions when programming topics are present.
- Strips private answers/rubrics from student-facing payloads.
- Evaluates MCQs deterministically and coding answers via AI rubric assessment
  (never executes arbitrary code on the server).
"""

import json
import logging
import re

from ai.ai_service import ai_service
from db.daily_learning_topic_repository import get_today_learning_topics
from db.daily_quiz_repository import (
    complete_daily_quiz,
    create_daily_quiz,
    get_daily_quiz,
    get_ist_date_str,
)
from services.daily_readiness_service import calculate_daily_readiness

logger = logging.getLogger(__name__)

DAILY_QUIZ_TOTAL_QUESTIONS = 16
TARGET_TUTOR_QUESTIONS = 8
TARGET_MENTOR_QUESTIONS = 8
MAX_CODING_QUESTIONS = 4

_PROGRAMMING_KEYWORDS = {
    "python": "Python",
    "java": "Java",
    "c++": "C++",
    "c#": "C#",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "sql": "SQL",
    "html": "HTML",
    "css": "CSS",
    "mpi": "C",
    "oop": "Java",
    "inheritance": "Java",
    "polymorphism": "Java",
    "encapsulation": "Java",
    "data structures": "Python",
    "algorithm": "Python",
    "recursion": "Python",
    "programming": "Python",
    "coding": "Python",
    "function": "Python",
    "loop": "Python",
    "array": "Python",
}


def detect_programming_language(topic: str, requested_code: int = 0) -> str | None:
    """Return a programming language tag if the topic is programming-related, else None."""
    lower = (topic or "").lower()
    for kw, lang in _PROGRAMMING_KEYWORDS.items():
        if kw in lower:
            return lang
    if requested_code:
        return "Python"
    return None


def allocate_daily_quiz_slots(
    tutor_topics: list[dict],
    mentor_topics: list[dict],
    total_questions: int = DAILY_QUIZ_TOTAL_QUESTIONS,
) -> list[dict]:
    """
    Build exactly `total_questions` (16) question slots strictly from learned topics.
    Target: 8 AI Tutor + 8 AI Mentor; redistributes if one source is empty.
    Assigns 3–4 coding slots when programming topics exist; otherwise all MCQs.
    """
    t_list = [t for t in (tutor_topics or []) if (t.get("normalized_topic") or t.get("display_topic"))]
    m_list = [m for m in (mentor_topics or []) if (m.get("normalized_topic") or m.get("display_topic"))]

    if not t_list and not m_list:
        return []

    if t_list and m_list:
        t_quota = min(TARGET_TUTOR_QUESTIONS, total_questions)
        m_quota = total_questions - t_quota
    elif t_list:
        t_quota = total_questions
        m_quota = 0
    else:
        t_quota = 0
        m_quota = total_questions

    slots: list[dict] = []
    for i in range(t_quota):
        item = t_list[i % len(t_list)]
        topic_name = item.get("normalized_topic") or item.get("display_topic")
        slots.append({
            "source": "ai_tutor",
            "topic": topic_name,
            "type": "mcq",
            "language": detect_programming_language(topic_name, item.get("requested_code", 0)),
        })

    for i in range(m_quota):
        item = m_list[i % len(m_list)]
        topic_name = item.get("normalized_topic") or item.get("display_topic")
        slots.append({
            "source": "ai_mentor",
            "topic": topic_name,
            "type": "mcq",
            "language": detect_programming_language(topic_name, item.get("requested_code", 0)),
        })

    # Convert up to 3–4 programming slots into coding questions
    prog_indices = [idx for idx, s in enumerate(slots) if s["language"]]
    if prog_indices:
        coding_target = min(MAX_CODING_QUESTIONS, len(prog_indices))
        # Spread coding questions across available programming slots
        step = max(1, len(prog_indices) // coding_target)
        chosen = []
        for idx in prog_indices[::step]:
            if len(chosen) < coding_target:
                chosen.append(idx)
        for idx in prog_indices:
            if len(chosen) >= coding_target:
                break
            if idx not in chosen:
                chosen.append(idx)
        for idx in chosen:
            slots[idx]["type"] = "coding"

    for i, s in enumerate(slots, start=1):
        s["id"] = f"q{i}"

    return slots


def _extract_json_array(raw_text: str) -> list | None:
    """Safely extract a JSON array from an LLM response."""
    if not raw_text:
        return None
    cleaned = re.sub(r"```(?:json)?|```", "", raw_text).strip()
    start = cleaned.find("[")
    end = cleaned.rfind("]") + 1
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start:end])
        return parsed if isinstance(parsed, list) else None
    except Exception:
        return None


def _validate_generated_questions(raw_questions: list, slots: list[dict]) -> list[dict] | None:
    """
    Validate that the AI returned exactly len(slots) (16) well-formed questions
    matching the allocated sources, topics, and question types.
    """
    if not isinstance(raw_questions, list) or len(raw_questions) != len(slots):
        return None

    validated: list[dict] = []
    for idx, (slot, q) in enumerate(zip(slots, raw_questions)):
        if not isinstance(q, dict):
            return None
        q_text = str(q.get("question", "")).strip()
        if not q_text:
            return None

        difficulty = str(q.get("difficulty", "Medium")).strip().capitalize()
        if difficulty not in {"Easy", "Medium", "Hard"}:
            difficulty = "Medium"

        q_type = slot["type"]
        base = {
            "id": slot["id"],
            "source": slot["source"],
            "topic": slot["topic"],
            "type": q_type,
            "question": q_text,
            "difficulty": difficulty,
        }

        if q_type == "mcq":
            opts = q.get("options")
            if not isinstance(opts, dict) or not all(k in opts and str(opts[k]).strip() for k in ("A", "B", "C", "D")):
                return None
            ans = str(q.get("correct_answer", "")).strip().upper()
            if ans not in {"A", "B", "C", "D"}:
                return None
            base["options"] = {k: str(opts[k]).strip() for k in ("A", "B", "C", "D")}
            base["correct_answer"] = ans
            base["explanation"] = str(q.get("explanation", "")).strip()
        else:
            lang = str(q.get("language") or slot.get("language") or "Python").strip()
            criteria = str(q.get("expected_criteria", "")).strip()
            if not criteria:
                return None
            base["language"] = lang
            base["expected_criteria"] = criteria

        validated.append(base)

    return validated


def sanitize_questions_for_student(questions: list[dict]) -> list[dict]:
    """Strip private answer keys and evaluation rubrics before sending to client."""
    sanitized: list[dict] = []
    for q in questions or []:
        item = {
            "id": q.get("id"),
            "source": q.get("source"),
            "topic": q.get("topic"),
            "type": q.get("type"),
            "question": q.get("question"),
            "difficulty": q.get("difficulty", "Medium"),
        }
        if q.get("type") == "mcq":
            item["options"] = q.get("options", {})
        else:
            item["language"] = q.get("language", "Python")
        sanitized.append(item)
    return sanitized


def generate_daily_quiz_questions(slots: list[dict]) -> list[dict] | None:
    """
    Generate and validate all 16 questions for the allocated slots using ai_service.
    Returns None if AI is unavailable or produces invalid/incomplete output.
    """
    if not slots or len(slots) != DAILY_QUIZ_TOTAL_QUESTIONS:
        return None
    if not ai_service.is_available():
        return None

    slot_spec = [
        {
            "id": s["id"],
            "source": s["source"],
            "topic": s["topic"],
            "type": s["type"],
            **({"language": s["language"]} if s["type"] == "coding" else {}),
        }
        for s in slots
    ]

    system = (
        "You are an academic assessment generator. Return ONLY a valid JSON array "
        f"containing exactly {len(slots)} question objects matching the requested slots in order. "
        "No markdown fences, no commentary.\n"
        "For type='mcq': include keys question, difficulty (Easy/Medium/Hard), "
        "options ({A, B, C, D}), correct_answer (A/B/C/D), explanation.\n"
        "For type='coding': include keys question, difficulty (Easy/Medium/Hard), "
        "language, expected_criteria (concise grading rubric)."
    )
    prompt = f"Generate questions for these exact 16 slots:\n{json.dumps(slot_spec)}"

    raw = ai_service.generate(prompt, system=system, max_tokens=4500, temperature=0.3)
    parsed = _extract_json_array(raw)
    if not parsed:
        return None
    return _validate_generated_questions(parsed, slots)


def start_or_resume_daily_quiz(username: str, quiz_date: str | None = None) -> dict:
    """
    Return today's existing Daily Quiz (in-progress or completed) or generate a new one
    if readiness is 100%. Never creates a partial/incomplete quiz on failure.
    """
    target_date = quiz_date or get_ist_date_str()
    existing = get_daily_quiz(username, target_date)
    if existing:
        return {
            "success": True,
            "resumed": True,
            "quiz_date": target_date,
            "status": existing["status"],
            "questions": sanitize_questions_for_student(existing["questions_json"]),
            "draft_answers": existing.get("draft_answers_json", {}),
            "evaluation": existing.get("evaluation_json", {}) if existing["status"] == "completed" else None,
        }

    readiness = calculate_daily_readiness(username, learning_date=target_date)
    if not readiness.get("is_unlocked"):
        return {
            "success": False,
            "error": "Daily Quiz is locked until you reach 100% readiness across AI Tutor and AI Mentor.",
        }

    topics_data = get_today_learning_topics(username, learning_date=target_date)
    slots = allocate_daily_quiz_slots(
        topics_data.get("tutor_topics", []),
        topics_data.get("mentor_topics", []),
    )
    if len(slots) != DAILY_QUIZ_TOTAL_QUESTIONS:
        return {"success": False, "error": "Insufficient learned topics to build a 16-question quiz."}

    questions = generate_daily_quiz_questions(slots)
    if not questions:
        return {
            "success": False,
            "error": "Unable to generate a valid 16-question Daily Quiz right now. Please try again.",
        }

    created = create_daily_quiz(
        username=username,
        topics=topics_data.get("unique_topics", []),
        questions=questions,
        quiz_date=target_date,
        total=DAILY_QUIZ_TOTAL_QUESTIONS,
    )
    if not created:
        return {"success": False, "error": "Failed to save Daily Quiz."}

    return {
        "success": True,
        "resumed": False,
        "quiz_date": target_date,
        "status": created["status"],
        "questions": sanitize_questions_for_student(created["questions_json"]),
        "draft_answers": {},
        "evaluation": None,
    }


def _evaluate_coding_answer_ai(question: dict, submitted_code: str) -> dict:
    """
    Evaluate a coding answer using AI rubric assessment only.
    Never executes arbitrary student code on the server.
    """
    code_str = (submitted_code or "").strip()
    if not code_str:
        return {
            "is_correct": False,
            "score": 0.0,
            "feedback": "No code submitted.",
            "evaluation_mode": "ai_rubric_assessment",
        }

    if not ai_service.is_available():
        return {
            "is_correct": False,
            "score": 0.0,
            "feedback": "AI rubric assessment unavailable at submission time.",
            "evaluation_mode": "ai_rubric_assessment",
        }

    system = (
        "You are a code assessment rubric evaluator. Do NOT execute code. "
        "Return ONLY JSON: {\"is_correct\": true/false, \"score\": 0.0 to 1.0, \"feedback\": \"concise feedback\"}."
    )
    prompt = (
        f"Language: {question.get('language', 'Python')}\n"
        f"Question: {question.get('question', '')}\n"
        f"Expected Criteria: {question.get('expected_criteria', '')}\n"
        f"Student Code:\n{code_str[:2500]}"
    )
    raw = ai_service.generate(prompt, system=system, max_tokens=250, temperature=0.1)
    try:
        cleaned = re.sub(r"```(?:json)?|```", "", raw or "").strip()
        s, e = cleaned.find("{"), cleaned.rfind("}") + 1
        data = json.loads(cleaned[s:e]) if s != -1 and e > s else {}
        score = max(0.0, min(1.0, float(data.get("score", 0.0))))
        is_correct = bool(data.get("is_correct", score >= 0.7))
        feedback = str(data.get("feedback", "Evaluated against rubric.")).strip()
        return {
            "is_correct": is_correct,
            "score": round(score, 2),
            "feedback": feedback,
            "evaluation_mode": "ai_rubric_assessment",
        }
    except Exception:
        return {
            "is_correct": False,
            "score": 0.0,
            "feedback": "Could not parse AI rubric evaluation.",
            "evaluation_mode": "ai_rubric_assessment",
        }


def evaluate_daily_quiz_submission(
    username: str,
    submitted_answers: dict,
    quiz_date: str | None = None,
) -> dict:
    """
    Evaluate all 16 answers after final submission and persist results.
    Prevents duplicate submission if already completed.
    """
    target_date = quiz_date or get_ist_date_str()
    quiz = get_daily_quiz(username, target_date)
    if not quiz:
        return {"success": False, "error": "No Daily Quiz found for today."}
    if quiz["status"] == "completed":
        return {"success": False, "error": "Today's Daily Quiz has already been submitted."}

    questions = quiz.get("questions_json", [])
    answers = submitted_answers or {}

    total_score = 0.0
    mcq_correct = 0
    mcq_total = 0
    coding_correct = 0
    coding_total = 0
    topic_stats: dict[str, dict] = {}
    question_results: list[dict] = []

    for q in questions:
        qid = q["id"]
        topic = q.get("topic", "General")
        ans = answers.get(qid, "")
        if topic not in topic_stats:
            topic_stats[topic] = {"topic": topic, "correct": 0, "total": 0}
        topic_stats[topic]["total"] += 1

        if q["type"] == "mcq":
            mcq_total += 1
            chosen = str(ans).strip().upper()
            right = q.get("correct_answer", "").upper()
            is_ok = chosen == right
            if is_ok:
                mcq_correct += 1
                total_score += 1.0
                topic_stats[topic]["correct"] += 1
            question_results.append({
                "id": qid,
                "topic": topic,
                "source": q.get("source"),
                "type": "mcq",
                "is_correct": is_ok,
                "chosen": chosen,
                "correct_answer": right,
                "explanation": q.get("explanation", ""),
            })
        else:
            coding_total += 1
            ev = _evaluate_coding_answer_ai(q, str(ans))
            total_score += ev["score"]
            if ev["is_correct"]:
                coding_correct += 1
                topic_stats[topic]["correct"] += 1
            question_results.append({
                "id": qid,
                "topic": topic,
                "source": q.get("source"),
                "type": "coding",
                "language": q.get("language", "Python"),
                "is_correct": ev["is_correct"],
                "score": ev["score"],
                "feedback": ev["feedback"],
                "evaluation_mode": ev["evaluation_mode"],
            })

    total_q = len(questions)
    percentage = round((total_score / total_q) * 100, 1) if total_q else 0.0

    topic_performance = []
    revision_suggestions = []
    for t_name, st in topic_stats.items():
        pct = round((st["correct"] / st["total"]) * 100, 1) if st["total"] else 0.0
        topic_performance.append({
            "topic": t_name,
            "correct": st["correct"],
            "total": st["total"],
            "percentage": pct,
        })
        if pct < 70.0:
            revision_suggestions.append(f"Review {t_name} ({st['correct']}/{st['total']} correct).")

    evaluation = {
        "score": round(total_score, 2),
        "total": total_q,
        "percentage": percentage,
        "mcq_breakdown": {"correct": mcq_correct, "total": mcq_total},
        "coding_breakdown": {
            "correct": coding_correct,
            "total": coding_total,
            "note": "Coding answers are evaluated using AI rubric assessment, not server-side code execution.",
        },
        "topic_performance": topic_performance,
        "revision_suggestions": revision_suggestions,
        "question_results": question_results,
    }

    saved = complete_daily_quiz(
        username=username,
        submitted_answers=answers,
        evaluation=evaluation,
        score=total_score,
        total=total_q,
        quiz_date=target_date,
    )
    if not saved:
        return {"success": False, "error": "Could not finalize Daily Quiz submission."}

    return {"success": True, "evaluation": evaluation}
