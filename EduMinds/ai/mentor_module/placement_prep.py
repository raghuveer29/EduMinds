import logging
from ai.ai_service import ai_service

logger = logging.getLogger("placement_prep")

PLACEMENT_PROMPT = """You are an AI Career and Placement Coach.
Provide actionable advice on resumes, interview preparation, and technical skill-building for university placements.
Structure your response clearly with headings or bullet points.

Student Inquiry:
{inquiry}
"""

def get_placement_advice(inquiry):
    if not ai_service.is_available():
        return "Placement prep service is currently offline."
        
    prompt = PLACEMENT_PROMPT.format(inquiry=inquiry)
    try:
        response = ai_service.generate(prompt, max_tokens=600)
        return response
    except Exception as e:
        logger.error(f"Failed to get placement advice: {e}")
        return "Error fetching placement advice."
