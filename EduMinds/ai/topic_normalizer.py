"""
EduMinds AI – Topic Name Normalizer (Sprint 6.3 - Presentation Only)

Normalizes topic names for display in the UI (dashboards, cards, progress pages).
Does NOT mutate stored records, database tables, or business logic matching.
"""

import re

_EXPLICIT_TOPIC_MAP = {
    "java oop": "Java OOP",
    "java oop.": "Java OOP",
    "dbms": "DBMS",
    "html": "HTML",
    "css": "CSS",
    "html css": "HTML & CSS",
    "html & css": "HTML & CSS",
    "os": "Operating Systems",
    "operating system": "Operating Systems",
    "operating systems": "Operating Systems",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "cn": "Computer Networks",
    "computer network": "Computer Networks",
    "computer networks": "Computer Networks",
    "dsa": "Data Structures",
    "data structures": "Data Structures",
    "data structure": "Data Structures",
    "java collections framework": "Java Collections Framework",
    "java collection framework": "Java Collections Framework",
    "sql": "SQL",
    "nosql": "NoSQL",
    "blockchain": "Blockchain",
    "cloud computing": "Cloud Computing",
    "cyber security": "Cyber Security",
    "cybersecurity": "Cyber Security",
    "web development": "Web Development",
    "web dev": "Web Development",
    "oop": "Object-Oriented Programming",
    "object-oriented programming": "Object-Oriented Programming",
    "object oriented programming": "Object-Oriented Programming",
    "c++": "C++",
    "c#": "C#",
    "python": "Python",
    "java": "Java",
}

_ACRONYMS = {
    "OOP", "DBMS", "HTML", "CSS", "SQL", "NOSQL", "AI", "ML", "OS", "CN",
    "DSA", "API", "HTTP", "REST", "JSON", "RAM", "CPU", "URL", "IP", "VTU", "ERP"
}


def normalize_topic_name(topic: str) -> str:
    """
    Format topic name for display purposes only.
    Returns clean, normalized topic title for UI rendering.
    """
    if not topic:
        return ""

    if not isinstance(topic, str):
        topic = str(topic)

    # 1. Trim whitespace and remove trailing punctuation (. , ? !)
    clean = topic.strip().rstrip(".,?!")

    # 2. Collapse multiple whitespace characters into single space
    clean = re.sub(r"\s+", " ", clean)

    if not clean:
        return ""

    # 3. Check explicit mapping table (case-insensitive)
    lower = clean.lower()
    if lower in _EXPLICIT_TOPIC_MAP:
        return _EXPLICIT_TOPIC_MAP[lower]

    # 4. Fallback to intelligent title-casing
    words = clean.split()
    formatted_words = []
    for w in words:
        w_upper = w.upper()
        if w_upper in _ACRONYMS:
            formatted_words.append(w_upper)
        elif w.lower() in {"and", "&"}:
            formatted_words.append("&")
        elif "-" in w:
            parts = [p.capitalize() for p in w.split("-")]
            formatted_words.append("-".join(parts))
        else:
            formatted_words.append(w.capitalize())

    return " ".join(formatted_words)
