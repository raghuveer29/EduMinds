"""
EduMinds AI – Counselor Module: Chat Repository
Persists anonymous chat sessions and messages in the existing DB.
Tables: anonymous_sessions, chat_messages (new; separate from ai_chats)
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))
import config

DB_PATH = config.DB_PATH


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_tables():
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS anonymous_sessions (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_uuid TEXT UNIQUE NOT NULL,
            created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_active  DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_uuid TEXT NOT NULL,
            role         TEXT NOT NULL CHECK(role IN ('user','assistant')),
            message      TEXT NOT NULL,
            emotion      TEXT DEFAULT 'neutral',
            stress_score REAL DEFAULT 0.0,
            timestamp    DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_cmsg_uuid ON chat_messages(session_uuid)")
    c.execute("""
        CREATE TABLE IF NOT EXISTS roadmap_entries (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_uuid    TEXT NOT NULL,
            stress_category TEXT DEFAULT 'LOW',
            entries         TEXT NOT NULL,
            generated_at    DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    conn.commit()
    conn.close()


_ensure_tables()


def ensure_session(session_uuid: str):
    conn = _get_conn()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO anonymous_sessions (session_uuid) VALUES (?)",
              (session_uuid,))
    c.execute("UPDATE anonymous_sessions SET last_active=CURRENT_TIMESTAMP WHERE session_uuid=?",
              (session_uuid,))
    conn.commit()
    conn.close()


def save_message(session_uuid: str, role: str, message: str,
                 emotion: str = "neutral", stress_score: float = 0.0):
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""INSERT INTO chat_messages (session_uuid, role, message, emotion, stress_score)
                 VALUES (?,?,?,?,?)""",
              (session_uuid, role, message, emotion, stress_score))
    conn.commit()
    conn.close()


def get_history(session_uuid: str, limit: int = 50) -> list[dict]:
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""SELECT role, message, emotion, stress_score, timestamp
                 FROM chat_messages WHERE session_uuid=?
                 ORDER BY timestamp ASC LIMIT ?""", (session_uuid, limit))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def clear_history(session_uuid: str):
    conn = _get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM chat_messages WHERE session_uuid=?", (session_uuid,))
    conn.commit()
    conn.close()


def save_roadmap(session_uuid: str, stress_category: str, entries: list):
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""INSERT INTO roadmap_entries (session_uuid, stress_category, entries)
                 VALUES (?,?,?)""",
              (session_uuid, stress_category, json.dumps(entries)))
    conn.commit()
    conn.close()


def get_latest_roadmap(session_uuid: str) -> dict | None:
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""SELECT * FROM roadmap_entries WHERE session_uuid=?
                 ORDER BY generated_at DESC LIMIT 1""", (session_uuid,))
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    d["entries"] = json.loads(d.get("entries", "[]"))
    return d
