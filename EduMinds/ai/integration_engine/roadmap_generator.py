"""
EduMinds AI – Integration Engine: Roadmap Generator
Generates a personalised 7-day study plan from the merged student profile's Learning Objectives.
Rules:
  HIGH stress   → reduced workload + wellness tasks daily
  MEDIUM stress → balanced plan with occasional wellness
  LOW stress    → intensive + advanced tasks
"""
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import config
from ai.integration_engine.insight_merger import merge
from ai.counselor_module.chat_repository import (
    save_roadmap, get_latest_roadmap,
)

from ai.ai_service import ai_service

from datetime import datetime, timedelta

def get_today_date():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Asia/Kolkata")).date()
    except Exception:
        try:
            import pytz
            return datetime.now(pytz.timezone("Asia/Kolkata")).date()
        except Exception:
            return datetime.now().date()

def parse_roadmap_date(generated_at):
    if not generated_at:
        return get_today_date()
    try:
        if isinstance(generated_at, datetime):
            return generated_at.date()
        dt_str = str(generated_at).split('.')[0].replace('T', ' ')
        return datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S").date()
    except Exception:
        try:
            return datetime.strptime(str(generated_at)[:10], "%Y-%m-%d").date()
        except Exception:
            return get_today_date()

_WELLNESS_POOL = [
    {"type": "wellness", "title": "5-min mindful breathing", "duration_min": 5,
     "description": "Box breathing: inhale 4s, hold 4s, exhale 4s. Repeat 5 times."},
    {"type": "wellness", "title": "10-min walk / light movement", "duration_min": 10,
     "description": "Step away from screens. A short walk resets focus and reduces cortisol."},
    {"type": "wellness", "title": "Journaling (mood check-in)", "duration_min": 10,
     "description": "Write 3 things you're grateful for + one challenge you're facing."},
    {"type": "wellness", "title": "Digital detox hour", "duration_min": 60,
     "description": "No social media. Rest your mind and recharge."},
    {"type": "wellness", "title": "Sleep hygiene reminder", "duration_min": 0,
     "description": "Target 7-8 hours tonight. Avoid screens 30 min before bed."},
]

# Priority mapped to max number of activities in the week.
_TIER_CONFIG = {
    "Tier 1 (Critical)": [{"type": "study", "desc": "Deep review of critical concepts"}, 
                          {"type": "practice", "desc": "Targeted practice questions"}, 
                          {"type": "review", "desc": "Final check and error analysis"}],
    "Tier 2 (High)":     [{"type": "review", "desc": "Review weak areas"}, 
                          {"type": "practice", "desc": "Timed practice questions"}],
    "Tier 3 (Medium)":   [{"type": "study", "desc": "Study session on topic"},
                          {"type": "practice", "desc": "Consolidate understanding"}],
    "Tier 4 (Low)":      [{"type": "review", "desc": "Mock test / Advanced practice"}]
}

def _build_tasks(objectives, stress_cat, start_date=None):
    """
    Deterministically map objectives to tasks across 7 days starting from start_date.
    """
    if start_date is None:
        start_date = get_today_date()

    # 1. Select top objectives (HIGH stress: 3, MED: 5, LOW: 7)
    limit = {"HIGH": 3, "MEDIUM": 5, "LOW": 7}.get(stress_cat, 5)
    selected = objectives[:limit]

    # 2. Build task queue based on tier
    task_queue = []
    for obj in selected:
        tier = obj.get("priority", "Tier 3 (Medium)")
        progression = _TIER_CONFIG.get(tier, _TIER_CONFIG["Tier 3 (Medium)"])
        for step in progression:
            # Adjust duration based on stress
            base_min = {"study": 45, "review": 30, "practice": 45}.get(step["type"], 30)
            if stress_cat == "HIGH":
                base_min = int(base_min * 0.8)
            
            task_queue.append({
                "type": step["type"],
                "title": f"{step['type'].capitalize()}: {obj['topic']}",
                "duration_min": base_min,
                "subject": obj['topic'],
                "description": step["desc"],
                "rationale": obj.get("reason", ""),
                "priority": tier,
                "source": obj.get("source", "")
            })
    
    # 3. Distribute across 7 days starting from start_date (Day 1 = start_date)
    roadmap = []
    for i in range(7):
        d = start_date + timedelta(days=i)
        roadmap.append({
            "day": d.strftime("%A"),
            "date": d.strftime("%Y-%m-%d"),
            "day_number": i + 1,
            "focus": "Daily Learning",
            "tasks": [],
            "daily_goal": ""
        })
    
    max_tasks_per_day = {"HIGH": 2, "MEDIUM": 3, "LOW": 5}.get(stress_cat, 3)
    
    day_idx = 0
    # Round-robin distribution
    for task in task_queue:
        # Find the next day with capacity and without this subject already scheduled
        placed = False
        attempts = 0
        while not placed and attempts < 7:
            curr_day = roadmap[day_idx]
            academic_count = sum(1 for t in curr_day["tasks"] if t["type"] != "wellness")
            if academic_count < max_tasks_per_day:
                # check if subject already present today
                if not any(t.get("subject") == task["subject"] for t in curr_day["tasks"]):
                    curr_day["tasks"].append(task)
                    placed = True
            
            day_idx = (day_idx + 1) % 7
            attempts += 1
            
        if not placed:
            # Fallback: Just put it in the day with least tasks
            least_day = min(roadmap, key=lambda x: len(x["tasks"]))
            least_day["tasks"].append(task)
    
    # 4. Add wellness and finalize goals
    for day in roadmap:
        academic_tasks = [t for t in day["tasks"] if t["type"] != "wellness"]
        
        # Wellness injection
        if stress_cat == "HIGH":
            day["tasks"].append(random.choice(_WELLNESS_POOL).copy())
        elif stress_cat == "MEDIUM" and (day.get("day_number") in (3, 6) or day["day"] in ["Wednesday", "Saturday"]):
            day["tasks"].append(random.choice(_WELLNESS_POOL).copy())
            
        if not day["tasks"]:
            day["tasks"].append({"type": "rest", "title": "Rest and recharge",
                          "duration_min": 0, "subject": "N/A",
                          "description": "Take the day off. Rest is part of learning.",
                          "rationale": "Scheduled rest day."})
                          
        subjects_today = list(set([t["subject"] for t in academic_tasks if t.get("subject") and t.get("subject") != "N/A"]))
        if subjects_today:
            day["daily_goal"] = f"Make progress on {', '.join(subjects_today[:2])}."
            day["focus"] = "Focused Learning"
        else:
            day["daily_goal"] = "Rest and recharge."
            day["focus"] = "Wellness & Recovery"
            
    return roadmap


def build_balanced_roadmap_objectives(
    tutor_topics: list[dict],
    mentor_topics: list[dict],
    target_count: int = 7,
) -> list[dict]:
    """
    Select learned topics with a 50:50 AI Tutor / AI Mentor balance.
    Redistributes if one source has fewer topics; never invents unlearned topics.
    """
    t_list = [t for t in (tutor_topics or []) if (t.get("normalized_topic") or t.get("display_topic"))]
    m_list = [m for m in (mentor_topics or []) if (m.get("normalized_topic") or m.get("display_topic"))]

    if not t_list and not m_list:
        return []

    seen: set[str] = set()
    selected: list[dict] = []

    def _add_item(item: dict, source_label: str) -> bool:
        topic_name = (item.get("normalized_topic") or item.get("display_topic") or "").strip()
        if not topic_name:
            return False
        key = topic_name.lower()
        if key in seen:
            return False
        seen.add(key)
        selected.append({
            "topic": topic_name,
            "priority": "Tier 2 (High)" if item.get("interaction_count", 1) > 1 else "Tier 3 (Medium)",
            "reason": f"Learned recently via {source_label}",
            "source": source_label,
        })
        return True

    # Interleave 50:50 from AI Tutor and AI Mentor, redistributing when one runs out
    t_idx, m_idx = 0, 0
    while len(selected) < target_count and (t_idx < len(t_list) or m_idx < len(m_list)):
        if t_idx < len(t_list):
            _add_item(t_list[t_idx], "AI Tutor")
            t_idx += 1
        if len(selected) >= target_count:
            break
        if m_idx < len(m_list):
            _add_item(m_list[m_idx], "AI Mentor")
            m_idx += 1

    return selected


def _rule_based(profile: dict, start_date=None, learned_topics: dict | None = None) -> list[dict]:
    stress_cat = profile.get("stress_category", "LOW")
    if learned_topics is not None:
        objectives = build_balanced_roadmap_objectives(
            learned_topics.get("tutor_topics", []),
            learned_topics.get("mentor_topics", []),
            target_count=7,
        )
    else:
        objectives = profile.get("learning_objectives", [])

    if not objectives:
        if start_date is None:
            start_date = get_today_date()
        return [
            {
                "day": (start_date + timedelta(days=i)).strftime("%A"),
                "date": (start_date + timedelta(days=i)).strftime("%Y-%m-%d"),
                "day_number": i + 1,
                "focus": "No Learned Topics Yet",
                "tasks": [],
                "daily_goal": "Learn topics in AI Tutor or AI Mentor to populate your 7-day roadmap.",
            }
            for i in range(7)
        ]

    return _build_tasks(objectives, stress_cat, start_date=start_date)


_ROADMAP_SYSTEM = (
    "You are an expert academic advisor. Enhance the given deterministically-generated 7-day study roadmap. "
    "The input JSON already contains the perfect non-repetitive schedule of topics and task types based on the student's learning objectives. "
    "Your ONLY job is to improve the 'title', 'description', 'focus', and 'daily_goal' fields to make them more engaging, encouraging, and specific to the 'rationale' provided. "
    "DO NOT change the 'subject', 'type', 'duration_min', 'priority', 'rationale', or the number of tasks. "
    "DO NOT move tasks between days. "
    "Return the updated JSON array exactly matching the original schema. No markdown, no preamble."
)

def _llm_roadmap(profile: dict, base_roadmap: list[dict]):
    if not ai_service.is_available():
        return None
    try:
        # We only pass the base roadmap to the LLM to refine text, preventing structural hallucinations.
        prompt = f"Base Roadmap:\n{json.dumps(base_roadmap, indent=2)}\n\nEnhance the textual fields only. Return JSON array."
        raw = ai_service.generate(prompt, system=_ROADMAP_SYSTEM, max_tokens=3000, temperature=0.5)
        if not raw:
            return None
        data = json.loads(re.sub(r"```json|```", "", raw).strip())
        if isinstance(data, list) and data:
            for i, day in enumerate(data):
                if len(day.get("tasks", [])) != len(base_roadmap[i].get("tasks", [])):
                    return None # Structure broken, reject LLM output
                # Preserve date metadata
                day["date"] = base_roadmap[i].get("date")
                day["day_number"] = base_roadmap[i].get("day_number")
            return data
    except Exception as e:
        print(f"[RoadmapGenerator] Gemini error: {e}")
    return None

def inject_completion_status(session_uuid: str, entries: list, today_idx: int = None) -> list:
    recovery_queue = []
    try:
        from db.student_study_plan_progress_service import get_completed_tasks
        completed_records = get_completed_tasks(session_uuid)
        completed_set = {(r.get("topic", "").strip().lower(), r.get("activity", "").strip().lower()) for r in completed_records}
        for i, day in enumerate(entries):
            for t in day.get("tasks", []):
                topic = (t.get("subject") or "").strip().lower()
                activity = (t.get("type") or "").strip().lower()
                
                if (topic, activity) in completed_set:
                    t["completed"] = True
                else:
                    # Deduce missed status
                    if today_idx is not None and i < today_idx:
                        if t.get("type") not in ("wellness", "rest"):
                            t["missed"] = True
                            if t.get("priority") in ("Tier 1 (Critical)", "Tier 2 (High)"):
                                recovery_queue.append(t)
                                
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Error injecting completion status: {e}")
        
    return recovery_queue

def generate(session_uuid: str) -> dict:
    """
    Build merged profile → generate deterministic roadmap starting from rebuild date → optionally refine with LLM → persist → return JSON.
    """
    start_date = get_today_date()
    merged = merge(session_uuid)
    if not merged.get("success"):
        return {"success": False, "error": "Could not build student profile."}

    profile = merged["profile"]
    stress_cat = profile.get("stress_category", "LOW")

    # 1. Deterministic Scheduler using 50:50 AI Tutor / AI Mentor learned topics
    from db.daily_learning_topic_repository import get_recent_learning_topics
    learned_topics = get_recent_learning_topics(session_uuid, days=7)
    base_roadmap = _rule_based(profile, start_date=start_date, learned_topics=learned_topics)
    
    # 2. LLM Refinement (optional/fallback to base)
    entries = _llm_roadmap(profile, base_roadmap) or base_roadmap
    
    save_roadmap(session_uuid, stress_cat, entries)

    # 3. Inject Completion Status and Calculate Recovery Queue (Day 1 is Day 0)
    today_idx = 0
    recovery_queue = inject_completion_status(session_uuid, entries, today_idx=today_idx)

    total_study = sum(
        t.get("duration_min", 0)
        for day in entries
        for t in day.get("tasks", [])
        if t.get("type") in ("study", "review", "practice")
    )
    wellness_days = sum(
        1 for day in entries
        if any(t.get("type") in ("wellness", "rest") for t in day.get("tasks", []))
    )

    return {
        "success": True,
        "session_uuid": session_uuid,
        "stress_category": stress_cat,
        "learning_objectives_used": len(profile.get("learning_objectives", [])),
        "start_date": start_date.strftime("%Y-%m-%d"),
        "today_index": 0,
        "roadmap": entries,
        "recovery_queue": recovery_queue,
        "summary": {
            "total_days": len(entries),
            "total_study_minutes": total_study,
            "wellness_days": wellness_days,
            "pacing": {"HIGH": "Reduced — prioritising wellbeing",
                       "MEDIUM": "Balanced — steady progress",
                       "LOW": "Intensive — maximum growth"}.get(stress_cat, "Balanced"),
        },
    }
