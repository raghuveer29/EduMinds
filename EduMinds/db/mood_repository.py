from .core import get_connection

def log_mood(username, mood, note="", emotion_tag=""):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO mood_logs (username,mood,note,emotion_tag) VALUES (?,?,?,?)",
              (username, mood, note, emotion_tag))
    conn.commit()
    conn.close()

def get_mood_history(username, limit=14):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT mood,note,emotion_tag,timestamp FROM mood_logs
                 WHERE username=? ORDER BY timestamp DESC LIMIT ?""", (username, limit))
    rows = c.fetchall()
    conn.close()
    return list(reversed([dict(r) for r in rows]))

def get_user_stats(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM ai_chats WHERE username=?", (username,)); ai = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM mood_logs WHERE username=?", (username,)); moods = c.fetchone()[0]
    c.execute("SELECT AVG(mood) FROM mood_logs WHERE username=?", (username,)); avg = c.fetchone()[0] or 5
    conn.close()
    return {"ai_chats": ai, "mood_logs": moods, "avg_mood": round(avg, 1)}
