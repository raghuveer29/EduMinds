import logging
from .mastery_constants import (
    NEEDS_REVISION_MAX,
    LEARNING_MAX,
    GOOD_MAX,
    MASTERED_MAX
)

logger = logging.getLogger(__name__)

# baseline weight mappings for each evaluation category
RESULT_WEIGHTS = {
    "Correct": 100.0,
    "Partially Correct": 60.0,
    "Syntax Error": 45.0,
    "Incomplete": 30.0,
    "Incorrect": 10.0,
    "Ambiguous": 50.0
}

def calculate_mastery(attempts: list[dict]) -> tuple[float, str]:
    """
    Deterministically calculates a topic mastery score (0-100) and mapping level
    based on historical practice attempts with recency weighting and confidence bounds.
    """
    if not attempts:
        return 0.0, "Needs Revision"

    # Sort attempts oldest to newest (by created_at or fallback id)
    # We sort by created_at, then ID to guarantee stable linear ordering
    sorted_attempts = sorted(attempts, key=lambda x: (x.get("created_at") or "", x.get("id") or 0))
    
    total_score = 0.0
    total_weight = 0.0
    
    for idx, attempt in enumerate(sorted_attempts):
        result = attempt.get("result", "Ambiguous")
        confidence = float(attempt.get("evaluation_confidence", 1.0))
        
        # Resolve baseline weight
        baseline = RESULT_WEIGHTS.get(result, 50.0)
        
        # Adjust score by confidence (lower confidence draws evaluation towards neutral 50.0)
        attempt_score = baseline * confidence + 50.0 * (1.0 - confidence)
        
        # Linear recency weight: recent attempts are weighted more heavily
        weight = float(idx + 1)
        
        total_score += attempt_score * weight
        total_weight += weight

    # Average score
    score = total_score / total_weight
    
    # Bound the final score between 0 and 100
    score = max(0.0, min(100.0, score))
    
    # Determine Level based on Constants
    if score <= NEEDS_REVISION_MAX:
        level = "Needs Revision"
    elif score <= LEARNING_MAX:
        level = "Learning"
    elif score <= GOOD_MAX:
        level = "Good"
    else:
        level = "Mastered"
        
    return round(score, 2), level
