from .core import get_connection

def get_all_resources():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM resources ORDER BY category,title")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_resource(title, link, category, description, added_by="admin"):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO resources (title,link,category,description,added_by) VALUES (?,?,?,?,?)",
              (title, link, category, description, added_by))
    conn.commit()
    conn.close()

def delete_resource(resource_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM resources WHERE id=?", (resource_id,))
    conn.commit()
    conn.close()

def seed_resources():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM resources")
    if c.fetchone()[0] == 0:
        resources = [
            ("Python Official Tutorial",    "https://docs.python.org/3/tutorial/",          "Python",  "Official Python docs"),
            ("Java Documentation",          "https://docs.oracle.com/javase/tutorial/",     "Java",    "Oracle Java tutorials"),
            ("Khan Academy - Mathematics",  "https://www.khanacademy.org/math",             "Math",    "Free math courses"),
            ("MDN Web Docs",                "https://developer.mozilla.org/",               "Web",     "Web development reference"),
            ("GeeksforGeeks - DSA",         "https://www.geeksforgeeks.org/",               "DSA",     "DSA practice"),
            ("Coursera - Machine Learning", "https://www.coursera.org/learn/machine-learning","AI",    "Andrew Ng's ML course"),
            ("React Official Docs",         "https://react.dev/",                           "React",   "React framework"),
            ("MIT OpenCourseWare",          "https://ocw.mit.edu/",                         "General", "Free MIT courses"),
            ("Mental Health Foundation",    "https://www.mentalhealth.org.uk/",             "Wellness","Mental health tips"),
            ("LeetCode",                    "https://leetcode.com/",                        "DSA",     "Coding interview prep"),
        ]
        c.executemany("INSERT INTO resources (title,link,category,description) VALUES (?,?,?,?)", resources)
        conn.commit()
    conn.close()
