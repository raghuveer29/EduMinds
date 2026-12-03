"""
EduMinds AI – Integration Engine: Insight Merger
Fuses data from student_context_service, emotional signals, and AI Tutor.
Builds prioritized Learning Objectives for Roadmap 2.0.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from ai.counselor_module.session_manager import get_emotional_summary
from ai.learning_module.document_processor import get_recent_materials_for_user
from services.student_context_service import build_student_context
from ai.mentor_module.revision_planner import get_revision_recommendation
from db.chat_repository import get_ai_tutor_sessions

def merge(session_uuid: str) -> dict:
    """
    Build unified student profile and structured Learning Objectives.
    Returns { success, session_uuid, profile }
    """
    ctx = build_student_context(session_uuid)
    emotional = get_emotional_summary(session_uuid)

    dom_emotion = emotional.get("dominant_emotion", "neutral")
    stress_score = emotional.get("stress_score", 0.0)
    stress_cat = emotional.get("stress_category", "LOW")

    # Fetch AI Tutor metadata
    active_materials = []
    recent_sessions = []
    try:
        active_materials = get_recent_materials_for_user(session_uuid, limit=3)
        tutor_history = get_ai_tutor_sessions(session_uuid)
        if tutor_history:
            recent_sessions = [s["date"] for s in tutor_history[:3]]
    except Exception as e:
        print(f"[InsightMerger] Error fetching tutor context: {e}")

    # Build Prioritized Learning Objectives
    objectives = []
    seen_topics = set()
    
    # Tier 1: Overdue Revision / High Need
    for topic in ctx.get("high_need_topics", []):
        t_low = topic.lower()
        if t_low in seen_topics: continue
        mastery = ctx.get("mastery_signals", {}).get(topic, {})
        objectives.append({
            "topic": topic.title(),
            "source": "High Need",
            "mastery": f"{int(mastery.get('score', 0))}% (Needs Revision)",
            "priority": "Tier 1 (Critical)",
            "reason": "Consistently low scores across multiple attempts"
        })
        seen_topics.add(t_low)
        
    for topic in ctx.get("weak_topics", []):
        t_low = topic.lower()
        if t_low in seen_topics: continue
        mastery = ctx.get("mastery_signals", {}).get(topic, {})
        
        # Consult revision planner to see if it's a prerequisite issue
        rev = get_revision_recommendation(session_uuid, topic)
        if rev and rev.topic:
            rt_low = rev.topic.lower()
            if rt_low not in seen_topics:
                objectives.append({
                    "topic": rev.topic.title(),
                    "source": "Prerequisite Weakness",
                    "mastery": f"{int(rev.mastery_score or 0)}% (Needs Revision)",
                    "priority": "Tier 1 (Critical)",
                    "reason": f"Required prerequisite for {topic}"
                })
                seen_topics.add(rt_low)
        
        objectives.append({
            "topic": topic.title(),
            "source": "Weak Mastery",
            "mastery": f"{int(mastery.get('score', 0))}%",
            "priority": "Tier 2 (High)",
            "reason": "Identified as a weak topic in recent quizzes"
        })
        seen_topics.add(t_low)

    # Tier 3: AI Tutor Study Materials
    for mat in active_materials:
        clean_name = mat.replace('.pdf', '').replace('.docx', '').replace('.txt', '').replace('.md', '').replace('_', ' ')
        c_low = clean_name.lower()
        if c_low in seen_topics: continue
        objectives.append({
            "topic": clean_name.title(),
            "source": "Active Study Material",
            "mastery": "Unknown (In Progress)",
            "priority": "Tier 3 (Medium)",
            "reason": f"Recently uploaded document: {mat}"
        })
        seen_topics.add(c_low)

    # Tier 4: Practice for Strong Topics
    for topic in ctx.get("strong_topics", []):
        t_low = topic.lower()
        if t_low in seen_topics: continue
        mastery = ctx.get("mastery_signals", {}).get(topic, {})
        objectives.append({
            "topic": topic.title(),
            "source": "Strong Mastery",
            "mastery": f"{int(mastery.get('score', 85))}%",
            "priority": "Tier 4 (Low)",
            "reason": "Ready for advanced practice and mock tests"
        })
        seen_topics.add(t_low)

    # If no objectives, provide a fallback
    if not objectives:
        objectives.append({
            "topic": "Core Fundamentals",
            "source": "General Plan",
            "mastery": "N/A",
            "priority": "Tier 3 (Medium)",
            "reason": "No specific learning signals found. Start with basics."
        })

    # Sort objectives by Tier
    tier_order = {"Tier 1 (Critical)": 1, "Tier 2 (High)": 2, "Tier 3 (Medium)": 3, "Tier 4 (Low)": 4}
    objectives.sort(key=lambda x: tier_order.get(x["priority"], 5))

    return {
        "success": True,
        "session_uuid": session_uuid,
        "profile": {
            "student_context": ctx,
            "learning_objectives": objectives,
            "dominant_emotion": dom_emotion,
            "stress_score": round(stress_score, 2),
            "stress_category": stress_cat
        }
    }
