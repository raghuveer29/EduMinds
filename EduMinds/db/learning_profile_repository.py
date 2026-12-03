import json
import logging
from .core import get_connection

logger = logging.getLogger(__name__)

def create_learning_profile(student_id):
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO learning_profile (student_id)
            VALUES (?)
        """, (student_id,))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logger.error(f"Error creating learning profile for {student_id}: {e}")
        return False

def get_learning_profile(student_id):
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT * FROM learning_profile WHERE student_id = ?", (student_id,))
        row = c.fetchone()
        conn.close()
        if row:
            profile = dict(row)
            # Parse JSON fields
            for field in ['mastered_topics', 'weak_topics', 'strong_topics',
                          'completed_lessons', 'revision_topics']:
                if profile.get(field):
                    try:
                        profile[field] = json.loads(profile[field])
                    except Exception:
                        profile[field] = []
            # Parse preference_metadata (Sprint 5.2.3/5.2.4)
            raw_meta = profile.get("preference_metadata", "{}")
            try:
                profile["preference_metadata"] = json.loads(raw_meta) if raw_meta else {}
            except Exception:
                profile["preference_metadata"] = {}
            return profile

        return None
    except Exception as e:
        logger.error(f"Error getting learning profile for {student_id}: {e}")
        return None

def update_learning_profile(student_id, data):
    try:
        conn = get_connection()
        c = conn.cursor()
        
        # Serialize JSON fields if present
        for field in ['mastered_topics', 'weak_topics', 'strong_topics', 'completed_lessons', 'revision_topics']:
            if field in data and isinstance(data[field], list):
                data[field] = json.dumps(data[field])

        # Dynamically build UPDATE query
        set_clauses = []
        values = []
        for key, value in data.items():
            if key not in ['id', 'student_id', 'created_at']:
                set_clauses.append(f"{key} = ?")
                values.append(value)
        
        if not set_clauses:
            return True
            
        set_clauses.append("updated_at = CURRENT_TIMESTAMP")
        query = f"UPDATE learning_profile SET {', '.join(set_clauses)} WHERE student_id = ?"
        values.append(student_id)
        
        c.execute(query, values)
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logger.error(f"Error updating learning profile for {student_id}: {e}")
        return False

def ensure_learning_profile_exists(student_id):
    """Creates a learning profile if it doesn't already exist."""
    profile = get_learning_profile(student_id)
    if not profile:
        create_learning_profile(student_id)
        return True
    return False


# ---------------------------------------------------------------------------
# Sprint 5.2.3 – Preference Metadata Helpers
#
# `preference_metadata` is a JSON blob stored in the learning_profile row.
# It tracks per-preference smoothed confidence and last-updated timestamps.
#
# Schema of the JSON object:
# {
#   "prefers_examples": {
#       "smoothed_confidence": 74,
#       "observation_count":    5,
#       "last_updated":         "2026-08-06T14:00:00"
#   },
#   ...
# }
# ---------------------------------------------------------------------------

def get_preference_metadata(student_id: str) -> dict:
    """
    Return the preference_metadata dict for a student.
    Returns {} if the student has no profile or the column is empty.
    Never raises.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT preference_metadata FROM learning_profile WHERE student_id = ?",
            (student_id,)
        )
        row = c.fetchone()
        conn.close()
        if row and row["preference_metadata"]:
            try:
                return json.loads(row["preference_metadata"])
            except Exception:
                return {}
        return {}
    except Exception as e:
        logger.error("Error fetching preference_metadata for %s: %s", student_id, e)
        return {}


def save_preference_metadata(student_id: str, metadata: dict) -> bool:
    """
    Persist the full preference_metadata dict for a student.
    Overwrites the previous value atomically.
    Never raises.
    """
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute(
            "UPDATE learning_profile SET preference_metadata = ?, updated_at = CURRENT_TIMESTAMP "
            "WHERE student_id = ?",
            (json.dumps(metadata), student_id)
        )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logger.error("Error saving preference_metadata for %s: %s", student_id, e)
        return False


# ---------------------------------------------------------------------------
# Legacy placeholder stubs (Sprint 5.2 hooks — fulfilled in 5.2.3)
# ---------------------------------------------------------------------------

def record_learning_signal(student_id, signal_type, data):
    """Fulfilled by db.learning_signal_repository.save_learning_signal (Sprint 5.2.1)."""
    pass

def update_mastery(student_id, topic, score):
    """Reserved for a future sprint."""
    pass

def record_student_preference(student_id, preference_key, preference_value):
    """Fulfilled by profile_update_engine.run_profile_update (Sprint 5.2.3)."""
    pass

def analyze_response(student_id, response_data):
    """Reserved for a future sprint."""
    pass
