import logging
from db.topic_mastery_repository import get_all_mastery
from .topic_prerequisites import PREREQUISITE_MAP

logger = logging.getLogger(__name__)

class RevisionRecommendation:
    def __init__(self, should_revise: bool, topic: str | None = None, mastery_score: float | None = None, mastery_level: str | None = None, priority: float | None = None, reason: str | None = None):
        self.should_revise = should_revise
        self.topic = topic
        self.mastery_score = mastery_score
        self.mastery_level = mastery_level
        self.priority = priority
        self.reason = reason

def get_revision_recommendation(student_id: str, current_topic: str) -> RevisionRecommendation | None:
    """
    Core planning authority that identifies if a student has weak prerequisite topics
    or a weakest concept overall that needs revision before a new lesson begins.
    """
    try:
        # Fetch student mastery details
        mastery_records = get_all_mastery(student_id)
        if not mastery_records:
            return None

        # Filter: Keep ONLY weak topics ("Needs Revision" and "Learning")
        weak_records = {}
        for rec in mastery_records:
            level = rec.get("mastery_level")
            if level in {"Needs Revision", "Learning"}:
                weak_records[rec.get("topic").lower()] = rec

        if not weak_records:
            return None

        # Identify candidate topics for revision
        candidate_rec = None
        
        # 1. Check prerequisites mapping
        prereqs = []
        for k, v in PREREQUISITE_MAP.items():
            if k.lower() == current_topic.lower():
                prereqs = v
                break
                
        # Find if any prerequisite is weak
        weak_prereqs = []
        for p in prereqs:
            p_lower = p.lower()
            if p_lower in weak_records:
                weak_prereqs.append(weak_records[p_lower])
                
        if weak_prereqs:
            # Recommending the prerequisite with highest priority
            candidate_rec = select_highest_priority(weak_prereqs)
        else:
            # 2. Fallback to student's weakest topic overall
            candidate_rec = select_highest_priority(list(weak_records.values()))

        if candidate_rec:
            topic = candidate_rec.get("topic")
            score = candidate_rec.get("mastery_score")
            level = candidate_rec.get("mastery_level")
            priority = calculate_priority(score, level)
            
            # Developer Logging requirement
            logger.info(
                "Revision Recommendation\n\nStudent:\n%s\n\nCurrent Topic:\n%s\n\nSuggested Revision:\n%s\n\nMastery:\n%d\n\nPriority:\n%d\n\nReason:\n%s",
                student_id, current_topic, topic, int(round(score)), int(round(priority)), level
            )
            
            return RevisionRecommendation(
                should_revise=True,
                topic=topic,
                mastery_score=score,
                mastery_level=level,
                priority=priority,
                reason=level
            )
            
        return None
    except Exception as e:
        logger.warning("Revision planner failed: %s", e)
        return None

def calculate_priority(score: float, level: str) -> float:
    """
    Computes priority score where Needs Revision is higher than Learning,
    and within the same level, lower mastery score gets higher priority.
    """
    if level == "Needs Revision":
        return 100.0 - score  # Range: 61 - 100
    elif level == "Learning":
        return 70.0 - score   # Range: 1 - 30
    return 0.0

def select_highest_priority(records: list[dict]) -> dict | None:
    """
    Find and return the record with the highest calculated priority score.
    """
    if not records:
        return None
        
    highest_record = None
    highest_priority = -1.0
    
    for rec in records:
        score = rec.get("mastery_score", 0.0)
        level = rec.get("mastery_level", "Needs Revision")
        priority = calculate_priority(score, level)
        
        if priority > highest_priority:
            highest_priority = priority
            highest_record = rec
            
    return highest_record
