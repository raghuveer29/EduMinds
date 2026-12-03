import sqlite3
import os

db_path = os.path.join(os.path.dirname(__file__), 'data', 'eduminds.db')
conn = sqlite3.connect(db_path)
c = conn.cursor()

try:
    c.execute('ALTER TABLE counselor_requests ADD COLUMN ai_summary TEXT DEFAULT ""')
    print("Added ai_summary")
except Exception as e:
    print("ai_summary:", e)

try:
    c.execute('ALTER TABLE counselor_requests ADD COLUMN ai_support_level TEXT DEFAULT ""')
    print("Added ai_support_level")
except Exception as e:
    print("ai_support_level:", e)

conn.commit()
conn.close()
