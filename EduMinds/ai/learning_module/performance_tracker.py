"""
EduMinds AI – Learning Module: Performance Tracker
Reads quiz_attempts and academic_performance tables to compute per-subject stats.
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))
import config

DB_PATH = config.DB_PATH


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_performance(session_id: str) -> dict:
    """
    Returns per-subject quiz performance with weak/strong classification.
    weak  < 60 % avg
    strong >= 75 % avg
    """
    conn = _get_conn()
    c = conn.cursor()
    try:
        # Prefer the pre-aggregated academic_performance table
        c.execute("""SELECT subject, avg_score, attempts FROM academic_performance
                     WHERE session_id=?""", (session_id,))
        rows = [dict(r) for r in c.fetchall()]
    except sqlite3.OperationalError:
        rows = []
    finally:
        conn.close()

    if not rows:
        # Fall back to computing from raw attempts
        conn = _get_conn()
        c = conn.cursor()
        try:
            c.execute("""SELECT qa.subject, qa.percentage FROM quiz_attempts qa
                         WHERE qa.session_id=?""", (session_id,))
            raw = c.fetchall()
        except Exception:
            raw = []
        conn.close()
        by_subj: dict[str, list[float]] = {}
        for r in raw:
            by_subj.setdefault(r["subject"], []).append(r["percentage"])
        rows = [{"subject": s, "avg_score": round(sum(v)/len(v), 1), "attempts": len(v)}
                for s, v in by_subj.items()]

    subjects = {}
    weak, strong, all_scores = [], [], []
    for r in rows:
        subjects[r["subject"]] = {"avg_score": r["avg_score"], "attempts": r["attempts"]}
        all_scores.append(r["avg_score"])
        if r["avg_score"] < 60:
            weak.append(r["subject"])
        elif r["avg_score"] >= 75:
            strong.append(r["subject"])

    overall = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0.0
    return {
        "success": True,
        "subjects": subjects,
        "weak_subjects": weak,
        "strong_subjects": strong,
        "overall_avg": overall,
        "total_attempts": sum(r["attempts"] for r in rows),
    }
