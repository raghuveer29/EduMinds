import json
import logging
from ai.ai_service import ai_service
from database_manager import save_study_plan, get_latest_study_plan

logger = logging.getLogger("study_planner")

PLANNER_PROMPT = """You are an AI Study Planner. 
Create a highly structured study plan based on the student's academic profile and goals.
Return the plan ONLY as a valid JSON array of objects.
Do not include markdown or text outside the JSON.

JSON Schema:
[
  {{
    "todays_goal": "A clear goal for today",
    "topics": ["Topic 1", "Topic 2"],
    "estimated_time": "e.g., 2 hours",
    "priority": "High/Medium/Low",
    "practice_tasks": ["Task 1", "Task 2"],
    "revision_reminder": "What to revise from yesterday",
    "tomorrows_goal": "A brief goal for tomorrow"
  }}
]

Student Profile:
{academic_memory}

Student Goals:
{goals}
"""

def generate_study_plan(username, memory_data, goals_data):
    if not ai_service.is_available():
        return None
        
    academic_mem_str = json.dumps(memory_data, indent=2) if memory_data else "{}"
    goals_str = json.dumps(goals_data, indent=2) if goals_data else "[]"
    
    prompt = PLANNER_PROMPT.format(academic_memory=academic_mem_str, goals=goals_str)
    
    try:
        response = ai_service.generate(prompt, max_tokens=800, temperature=0.3)
        if response:
            cleaned = response.strip()
            if cleaned.startswith("```json"): cleaned = cleaned[7:]
            if cleaned.startswith("```"): cleaned = cleaned[3:]
            if cleaned.endswith("```"): cleaned = cleaned[:-3]
            
            plan_json = json.loads(cleaned.strip())
            # Save it to DB
            save_study_plan(username, plan_json)
            return plan_json
    except Exception as e:
        logger.error(f"Failed to generate study plan: {e}")
        
    return None
