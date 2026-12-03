import json
import logging
import re
from ai.ai_service import ai_service

from dataclasses import dataclass
from .practice_classifier_constants import CLASSIFIER_VERSION

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class PracticeClassification:
    result: str
    confidence: float
    feedback_summary: str
    classifier_version: int

def classify_practice_attempt(topic: str, flow_type: str, practice_type: str, difficulty: str, student_answer: str, mentor_feedback: str) -> PracticeClassification:
    """
    Separate analytics classifier that evaluates a student's practice attempt and the mentor's
    generated response in-memory using Gemini AI, returning structured classification details.
    """
    system_prompt = (
        "You are an expert educational grading assistant.\n"
        "Analyze the following student's practice attempt and the mentor's feedback to classify the result.\n\n"
        "CONTEXT:\n"
        "- Topic: {topic}\n"
        "- Flow Type: {flow_type}\n"
        "- Practice Type: {practice_type}\n"
        "- Difficulty: {difficulty}\n\n"
        "SUBMISSION DETAILS:\n"
        "- Student's Answer/Code: \"{student_answer}\"\n"
        "- Mentor's Feedback: \"{mentor_feedback}\"\n\n"
        "CLASSIFICATION CATEGORIES:\n"
        "1. Correct: The student solved the problem fully correctly.\n"
        "2. Partially Correct: The student has the right general idea but made minor errors.\n"
        "3. Incorrect: The solution is wrong or misses the concept.\n"
        "4. Syntax Error: The code contains python syntax errors (missing colons, brackets, etc.) but logic is mostly correct.\n"
        "5. Incomplete: The student only wrote headers, left it unfinished, or missing statements.\n"
        "6. Ambiguous: The response is unrelated, conversational, or confidence in classification is very low.\n\n"
        "CRITICAL:\n"
        "Choose exactly one result category from the list above.\n"
        "Formulate a brief feedback summary describing what occurred (e.g. 'Missing colon in for loop.', 'Correct understanding of DBMS.') in 120 characters or less.\n"
        "Estimate classification confidence (float between 0.0 and 1.0).\n\n"
        "Return ONLY a raw JSON object formatted exactly as:\n"
        "{{\n"
        "  \"result\": \"<category>\",\n"
        "  \"confidence\": <float>,\n"
        "  \"feedback_summary\": \"<summary>\"\n"
        "}}\n"
        "Do NOT output any markdown blocks, backticks, quotes outside JSON, or extra text."
    ).format(
        topic=topic,
        flow_type=flow_type,
        practice_type=practice_type,
        difficulty=difficulty,
        student_answer=student_answer,
        mentor_feedback=mentor_feedback
    )

    try:
        response_text = ai_service.generate_with_history([{"role": "user", "text": "Classify the attempt."}], system=system_prompt, max_tokens=150).strip()
        
        # Extract JSON substring
        json_match = re.search(r'(\{.*\})', response_text, re.DOTALL)
        if json_match:
            data = json.loads(json_match.group(1))
            
            # Map/sanitize result category to ensure strict matches
            result_raw = str(data.get("result", "Ambiguous")).strip().title()
            # Standardize names
            valid_results = {"Correct", "Partially Correct", "Incorrect", "Syntax Error", "Incomplete", "Ambiguous"}
            result = result_raw if result_raw in valid_results else "Ambiguous"
            
            confidence = float(data.get("confidence", 0.90))
            summary = str(data.get("feedback_summary", ""))[:120]
            
            return PracticeClassification(result, confidence, summary, CLASSIFIER_VERSION)
            
        raise ValueError(f"No valid JSON metadata block found in classifier response: {response_text}")
        
    except Exception as e:
        logger.warning("Practice classification helper failed: %s", e)
        raise e

