"""
EduMinds AI – Learning Module: Quiz Generator
Generates MCQs from uploaded study material using Gemini (or rule-based fallback).
"""
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import config
from ai.ai_service import ai_service
from ai.learning_module.document_processor import get_latest_material

DB_PATH = config.DB_PATH

_QUIZ_SYSTEM_TEMPLATE = (
    "You are a quiz generator. Generate exactly {{N}} multiple-choice questions ONLY from the "
    "provided study material. Return a JSON array — no markdown, no explanation, no preamble. "
    'Each element must be exactly: '
    '{{"question": "string", "options": {{"A": "string", "B": "string", "C": "string", "D": "string"}}, '
    '"answer": "A or B or C or D", "explanation": "string"}}'
)


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_tables():
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS generated_quizzes (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            material_id INTEGER,
            subject     TEXT DEFAULT 'General',
            questions   TEXT NOT NULL,
            created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS quiz_attempts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id   TEXT NOT NULL,
            username     TEXT DEFAULT '',
            quiz_id      INTEGER NOT NULL REFERENCES generated_quizzes(id),
            subject      TEXT DEFAULT 'General',
            answers      TEXT NOT NULL,
            score        INTEGER DEFAULT 0,
            total        INTEGER DEFAULT 0,
            percentage   REAL DEFAULT 0.0,
            attempted_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS academic_performance (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id   TEXT NOT NULL,
            username     TEXT DEFAULT '',
            subject      TEXT NOT NULL,
            avg_score    REAL DEFAULT 0.0,
            attempts     INTEGER DEFAULT 0,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    conn.commit()
    conn.close()


_ensure_tables()


def _fallback_questions(context: str, n: int, topic: str = None) -> list:
    """Rule-based fallback questions when Gemini is unavailable."""
    if topic and not context:
        questions = []
        for i in range(1, n + 1):
            questions.append({
                "question": f"Question {i}: What is a foundational concept or principle of '{topic}'?",
                "options": {
                    "A": f"It defines core principles and logic fundamental to {topic}",
                    "B": f"It is an unrelated concept from another discipline",
                    "C": f"It only applies to historical documentation",
                    "D": f"It is a deprecated rule no longer used in {topic}"
                },
                "answer": "A",
                "explanation": f"Review the study notes and active recall checks for {topic} to master this concept.",
            })
        return questions

    sentences = [s.strip() for s in re.split(r"[.?!]", context) if len(s.strip()) > 40][:n*2]
    questions = []
    for i, s in enumerate(sentences[:n]):
        # Extract key phrase
        words = s.split()
        key_phrase = " ".join(words[:6]) if len(words) > 6 else s[:50]
        questions.append({
            "question": f"According to the material, what is described here: '{key_phrase}...'?",
            "options": {
                "A": "It refers to the main concept described in this section",
                "B": "It is an unrelated term from another field",
                "C": "It is a historical event from the 20th century",
                "D": "It is a mathematical formula"
            },
            "answer": "A",
            "explanation": f"Refer to the uploaded study material for full context: '{s[:200]}'",
        })
    return questions or [{
        "question": f"What is the main concept of {topic or 'the study material'}?",
        "options": {"A": "The core subject concept", "B": "History", "C": "Mathematics", "D": "Geography"},
        "answer": "A",
        "explanation": "Please review your study notes for a comprehensive answer.",
    }]


def generate_quiz(session_id: str, subject: str = "General",
                  n_questions: int = 5, username: str = "", topic: str = None) -> dict:
    material = get_latest_material(session_id)
    topic_str = topic.strip() if topic and str(topic).strip() else None

    if not material and not topic_str:
        return {"success": False, "error": "No document uploaded for this session. Please upload study material on the AI Tutor page first or select a revision topic."}

    context = material["raw_text"][:6000] if material else ""
    quiz_subject = topic_str if topic_str and (subject in ("General", "", None) or subject == topic_str) else (f"{subject} - {topic_str}" if topic_str else subject)
    questions = []

    if ai_service.is_available():
        system = _QUIZ_SYSTEM_TEMPLATE.replace("{{N}}", str(n_questions))
        if topic_str and context:
            prompt = f"STUDY MATERIAL ({subject} - Topic: {topic_str}):\n{context}\n\nGenerate exactly {n_questions} MCQs focused specifically on topic '{topic_str}'. Return JSON array only."
        elif topic_str:
            prompt = f"ACADEMIC TOPIC: '{topic_str}' (Subject: '{subject}')\n\nGenerate exactly {n_questions} MCQs testing core concepts, formulas, edge cases, and common student misconceptions for '{topic_str}'. Return JSON array only."
        else:
            prompt = f"STUDY MATERIAL ({subject}):\n{context}\n\nGenerate exactly {n_questions} MCQs. Return JSON array only."

        raw = ai_service.generate(prompt, system=system, max_tokens=2500, temperature=0.4)
        if raw:
            try:
                raw = re.sub(r"```json|```", "", raw).strip()
                # Find JSON array in response
                start = raw.find("[")
                end = raw.rfind("]") + 1
                if start != -1 and end > start:
                    raw = raw[start:end]
                parsed = json.loads(raw)
                if isinstance(parsed, list) and len(parsed) > 0:
                    questions = parsed
            except Exception as e:
                print(f"[QuizGenerator] JSON parse error: {e}, raw: {raw[:200]}")
                questions = []

    if not questions:
        questions = _fallback_questions(context, n_questions, topic=topic_str)

    conn = _get_conn()
    c = conn.cursor()
    material_id = material["id"] if material else None
    c.execute("""INSERT INTO generated_quizzes (session_id, material_id, subject, questions)
                 VALUES (?,?,?,?)""",
              (session_id, material_id, quiz_subject, json.dumps(questions)))
    quiz_id = c.lastrowid
    conn.commit()
    conn.close()

    return {
        "success": True,
        "quiz_id": quiz_id,
        "subject": quiz_subject,
        "question_count": len(questions),
        "questions": questions,
    }


def submit_quiz(session_id: str, quiz_id: int, user_answers: dict,
                questions: list, username: str = "") -> dict:
    correct = 0
    feedback = []
    for i, q in enumerate(questions):
        chosen = user_answers.get(str(i), "").upper()
        right = q.get("answer", "").upper()
        ok = chosen == right
        if ok:
            correct += 1
        feedback.append({
            "question": q["question"],
            "chosen": chosen,
            "correct_answer": right,
            "is_correct": ok,
            "explanation": q.get("explanation", ""),
        })

    total = len(questions)
    pct = round(correct / total * 100 if total else 0.0, 1)

    conn = _get_conn()
    c = conn.cursor()
    c.execute("SELECT subject FROM generated_quizzes WHERE id=?", (quiz_id,))
    row = c.fetchone()
    subject = row["subject"] if row else "General"

    c.execute("""INSERT INTO quiz_attempts
                 (session_id, username, quiz_id, subject, answers, score, total, percentage)
                 VALUES (?,?,?,?,?,?,?,?)""",
              (session_id, username, quiz_id, subject,
               json.dumps(user_answers), correct, total, pct))
    attempt_id = c.lastrowid

    c.execute("""SELECT id, avg_score, attempts FROM academic_performance
                 WHERE session_id=? AND subject=?""", (session_id, subject))
    perf = c.fetchone()
    if perf:
        new_attempts = perf["attempts"] + 1
        new_avg = round((perf["avg_score"] * perf["attempts"] + pct) / new_attempts, 1)
        c.execute("""UPDATE academic_performance SET avg_score=?, attempts=?,
                     last_updated=CURRENT_TIMESTAMP WHERE id=?""",
                  (new_avg, new_attempts, perf["id"]))
    else:
        c.execute("""INSERT INTO academic_performance
                     (session_id, username, subject, avg_score, attempts)
                     VALUES (?,?,?,?,1)""",
                  (session_id, username, subject, pct))
    conn.commit()
    conn.close()

    return {
        "success": True,
        "attempt_id": attempt_id,
        "score": correct,
        "total": total,
        "percentage": pct,
        "feedback": feedback,
    }
