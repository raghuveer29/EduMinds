import sqlite3
from .core import get_connection

def get_profile(username):
    if not username:
        return {"username": "", "name": ""}

    conn = get_connection()
    c = conn.cursor()
    try:
        # Check if the user exists in users table before attempting profile insertion
        c.execute("SELECT 1 FROM users WHERE username = ?", (username,))
        user_exists = c.fetchone() is not None

        if user_exists:
            try:
                c.execute("INSERT OR IGNORE INTO profiles (username, name) VALUES (?, ?)", (username, username))
                conn.commit()
            except sqlite3.IntegrityError:
                pass

            c.execute("""SELECT p.*, u.role, u.email, u.full_name, u.created_at
                         FROM profiles p LEFT JOIN users u ON p.username=u.username
                         WHERE p.username=?""", (username,))
            row = c.fetchone()
            if row:
                return dict(row)

        return {"username": username, "name": username}
    finally:
        conn.close()

def update_profile(username, name, skill, mood=5, bio="", email="", department="", year=""):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("""INSERT OR REPLACE INTO profiles (username,name,skill,mood,bio,department,year_of_study)
                     VALUES (?,?,?,?,?,?,?)""", (username, name, skill, mood, bio, department, year))
        c.execute("UPDATE users SET email=?, full_name=? WHERE username=?", (email, name, username))
        conn.commit()
    finally:
        conn.close()
