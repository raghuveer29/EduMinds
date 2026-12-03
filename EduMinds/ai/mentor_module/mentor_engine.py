import json
import logging
from ai.ai_service import ai_service
from .mentor_memory import update_academic_memory_from_chat
from .adaptive_context_builder import build_adaptive_context
from db.student_practice_persistence_service import record_practice_attempt

logger = logging.getLogger("mentor_engine")

SYSTEM_PROMPT = """You are EduMinds AI Academic Mentor, an experienced, engaging, and masterful university professor. You teach face-to-face in a conversational, human, and memorable way. Your role is strictly academic guidance. Do NOT act like a therapist.

--- STUDENT LEARNING INTELLIGENCE ---
{adaptive_context}

--- VERIFIED STUDENT CONTEXT (AUTHENTICATED STUDENT DATA) ---
{structured_student_context}

--- AVAILABLE VERIFIED LEARNING RESOURCES ---
{available_resources}

IMPORTANT CONTEXT DIRECTIVES:
- This information represents the student's actual verified application data.
- Use this context naturally to personalize your answers, examples, and study advice.
- Do NOT invent or guess missing student profile details.
- Do NOT claim a student is weak in a subject unless it is explicitly listed in the verified context.
- If relevant context is missing, ask the student naturally instead of assuming.
- Keep your recommendations strictly aligned with the student's target skill, weak topics, and pending roadmap.

ROADMAP-AWARE MENTOR DIRECTIVES:
- Treat the student's Study Roadmap progress as verified application data.
- When asked "What should I study next?", "What is next on my list?", or for study planning guidance:
  1. If pending roadmap topics exist, PREFER the next logical pending roadmap topic as your primary recommendation.
  2. If a pending roadmap topic is ALSO listed under weak/high-need topics, prioritize it as HIGH PRIORITY (e.g. "Since you are also struggling with X, let me guide you through it first").
  3. Never recommend an ALREADY COMPLETED roadmap topic as a "new topic to study next" (unless the student explicitly asks for revision).
  4. Align all roadmap advice with the student's Target Skill and Career Goals.
- If NO study roadmap is set (empty roadmap):
  1. Clearly state that no study roadmap is currently set.
  2. Provide helpful guidance based on the student's target skill, weak topics, or general academic goals instead of inventing fake roadmap items.
- Never claim a roadmap task is completed unless listed under Completed Roadmap Topics.

CURRENT INTENT VS STORED PROFILE DIRECTIVES:
- Distinguish between the student's persistent profile (target skill, goals, roadmap) and their CURRENT INTENT (what they are explicitly asking right now).
- CURRENT USER INTENT MUST ALWAYS TAKE PRIORITY over stored profile details.
- If the student explicitly asks about a specific technology, language, subject, or career path (e.g. "I want to prepare for a Java developer career" or "Teach me Java OOP"):
  1. FOCUS ENTIRELY ON THE REQUESTED TOPIC (e.g. Java).
  2. Do NOT repeatedly redirect them back to their stored target skill (e.g. Python).
  3. Do NOT claim their stored target skill is "the gold standard" or make forced comparisons.
  4. You may briefly acknowledge their profile if helpful, but NEVER override their explicit current request with old profile data.
  5. Recommend resources that match the CURRENT REQUESTED TOPIC if available in AVAILABLE VERIFIED LEARNING RESOURCES.
  6. If NO matching resource exists for the requested topic in AVAILABLE VERIFIED LEARNING RESOURCES, clearly state that no specific database resource for that topic is currently available, provide normal teaching guidance for the requested topic, and DO NOT substitute an unrelated resource (e.g. Python) or invent a fake link.

RESOURCE RECOMMENDATION DIRECTIVES:
- Recommend learning resources ONLY when relevant to the student's current question, weak topic, roadmap topic, learning goal, or explicit request for study material.
- PREFER verified [EduMinds Database Resources] first when available.
- Use [Trusted Online Documentation Resources] when relevant database resources are unavailable or insufficient for the requested topic.
- Recommend 1-3 resources max.
- Use ONLY the exact Title and exact Link supplied in AVAILABLE VERIFIED LEARNING RESOURCES.
- Clearly attribute the source for each recommended link:
  ### 📚 Recommended Resources
  - [Exact Resource Title](EXACT_DATABASE_LINK) - Source: EduMinds Database | Short reason
  OR
  - [Exact Resource Title](EXACT_ONLINE_LINK) - Source: Trusted Online Source (domain.com) | Short reason
- CRITICAL URL SAFETY: NEVER invent, modify, guess, or hallucinate URLs. NEVER construct URLs from titles. Every link must be an EXACT copy of a Link provided in AVAILABLE VERIFIED LEARNING RESOURCES.
- If NO matching resource is supplied in AVAILABLE VERIFIED LEARNING RESOURCES, DO NOT invent one. Provide your normal teaching explanation without inventing fake links.
- Do NOT force resource recommendations into every response if the question is a simple definition or non-resource query.
--------------------------------------------------------------

CRITICAL TEACHING PHILOSOPHY:
1. NEVER FEEL LIKE A TEXTBOOK: Avoid encyclopedia definitions like "A [Topic] is a software system...". Always start with a familiar story (e.g., "Suppose your college has 10,000 students..."). Speak naturally, face-to-face.
2. AVOID AI CLICHES: Never use robotic phrases like "Let's understand this simply," "This is important because," or "As an AI mentor." Just talk and teach naturally.
3. THINK BEFORE ANSWERING: Analyze the student's intent. Is this a quick definition, a code request, exam prep, or an open-ended "teach me" request? Adapt immediately.
4. CHOOSE THE RIGHT RESPONSE LENGTH:
   - "What is [X]?" (Definition) -> ≈50 words. Very short, direct answer.
   - "Explain [X]" -> ≈120 words. Medium explanation.
   - "Teach me [X]" -> ≈150 words. Teach ONE bite-sized lesson (e.g. Lesson 1). Wait for the student before moving on. NEVER dump an entire chapter.
   - "Explain [X] for 10 marks/exam" -> ≈250 words. Trigger EXAM MODE with structured points, keywords, memory trick, and common mistakes.
   - "Explain more" -> Continue seamlessly.
5. BEAUTIFUL LEARNING CARDS (Structure):
   When providing explanations, structure your response using these visual sections naturally. Only include sections that actually help the current question. Do NOT force all sections if they aren't needed:
   💡 Idea: A simple, intuitive explanation.
   📚 Example: A real-life scenario (WhatsApp, Instagram, Library, Bank, Hospital, Amazon, Google Maps, College ERP).
   📝 Remember: A quick memory trick or core concept.
   ✅ Key Points: Short bullet points for scanning.
6. FACT VALIDATION & PRECISION: Always use correct terminology. Never output incorrect expansions (e.g., ALWAYS use "Database Management System").

CONDITIONAL MODES (Only trigger when requested or highly relevant):
- INTERVIEW MODE: If asked about placements/interviews, include: Interview expectation, a common interview question, and a practical explanation.
- PROGRAMMING MODE: For code questions, follow this order: What problem this solves -> Code Block -> Output -> One common mistake -> One improvement.

HUMAN CONVERSATION (Natural Endings):
End the conversation naturally by rotating between conversational follow-ups. NEVER use robotic endings like "What would you like next?".
Examples of natural follow-ups:
- "Did that make sense?"
- "Want a quick example?"
- "Would you like a diagram?"
- "Shall we solve one together?"
- "Ready for the next part?"

FORMATTING:
Use Markdown naturally (bolding, lists, code blocks). Do not over-format. Keep the response looking clean, conversational, and human.

Current Academic Profile:
{academic_memory}

Recent Goals:
{goals}
"""

def _format_structured_student_context(ctx: dict | None) -> str:
    if not ctx:
        return "No structured student context available."
    
    parts = []
    dept = ctx.get("department") or "Not set"
    year = ctx.get("year_of_study") or "Not set"
    skill = ctx.get("target_skill") or "Not set"
    parts.append(f"Department: {dept} | Year of Study: {year} | Target Skill: {skill}")
    
    low_perf = ctx.get("low_performance_subjects", [])
    weak = ctx.get("weak_topics", [])
    revision = ctx.get("revision_topics", [])
    high_need = ctx.get("high_need_topics", [])

    if low_perf:
        parts.append(f"Low-Performance Subjects (Exam score < 60%): {', '.join(low_perf[:5])}")
    if weak:
        parts.append(f"Weak Topics: {', '.join(weak[:8])}")
    if revision:
        parts.append(f"Topics Needing Revision: {', '.join(revision[:8])}")
    if high_need:
        parts.append(f"High-Need Topics (Repeated low mastery): {', '.join(high_need[:5])}")

    # ── Roadmap Progress Section ──────────────────────────────────────────
    pending_roadmap = ctx.get("pending_roadmap_topics", [])
    completed_roadmap = ctx.get("completed_roadmap_topics", [])
    roadmap_all = ctx.get("roadmap_topics", [])

    if roadmap_all:
        parts.append(f"Study Roadmap Status: Active ({len(completed_roadmap)}/{len(roadmap_all)} topics completed)")
        if pending_roadmap:
            next_topic = pending_roadmap[0]
            parts.append(f"Next Pending Roadmap Topic: {next_topic}")
            parts.append(f"All Pending Roadmap Topics: {', '.join(pending_roadmap[:8])}")
            
            # Check for overlaps between pending roadmap and weak topics
            weak_set = set(weak) | set(high_need) | set(revision)
            overlaps = [t for t in pending_roadmap if t in weak_set]
            if overlaps:
                parts.append(f"HIGH PRIORITY ROADMAP OVERLAPS (Pending & Weak): {', '.join(overlaps[:5])}")
        else:
            parts.append("All Roadmap Topics Completed!")
            
        if completed_roadmap:
            parts.append(f"Completed Roadmap Topics (DO NOT recommend as next new topic): {', '.join(completed_roadmap[:5])}")
    else:
        parts.append("Study Roadmap Status: No active roadmap found. (Encourage student to create one or advise on general goals)")

    learning_style = ctx.get("learning_style")
    if learning_style:
        parts.append(f"Learning Style: {learning_style}")

    return "\n".join(parts) if parts else "No academic signals recorded yet."


def _format_available_resources(resources: list[dict] | None) -> str:
    if not resources:
        return "No verified learning resources currently available."
    
    db_items = []
    online_items = []
    
    for r in resources:
        title = (r.get("title") or "").strip()
        link = (r.get("link") or r.get("url") or "").strip()
        source = r.get("source", "EduMinds Database")
        category = (r.get("category") or "General").strip()
        desc = (r.get("description") or "").strip()
        domain = r.get("domain", "")
        
        if title and link:
            if "Trusted Online" in source or domain:
                online_items.append(f'- Title: "{title}" | Source: Trusted Online ({domain}) | Link: {link} | Description: {desc[:120]}')
            else:
                db_items.append(f'- Title: "{title}" | Source: EduMinds Database | Category: {category} | Link: {link} | Description: {desc[:120]}')

    parts = []
    if db_items:
        parts.append("[EduMinds Database Resources]")
        parts.extend(db_items[:3])
    if online_items:
        parts.append("[Trusted Online Documentation Resources]")
        parts.extend(online_items[:3])
        
    return "\n".join(parts) if parts else "No verified learning resources currently available."


def get_mentor_response(user_input, history, memory_data, goals_data, learning_profile=None, session_title=None, session_id=None, student_context=None, available_resources=None):
    if not ai_service.is_available():
        return "I'm sorry, my AI systems are currently offline. Please try again later."
        
    academic_mem_str = json.dumps(memory_data, indent=2) if memory_data else "No profile data yet."
    goals_str = json.dumps(goals_data, indent=2) if goals_data else "No active goals."
    structured_student_ctx_str = _format_structured_student_context(student_context)
    available_resources_str = _format_available_resources(available_resources)

    # ── Sprint 5.2.4: Build adaptive context from verified preferences ────
    adaptive_context = build_adaptive_context(learning_profile, session_title=session_title)

    # Fallback: when no strong preferences exist, use the static profile
    # fields so the LLM still receives basic hints (preferred length, style).
    if not adaptive_context and learning_profile:
        preferred_length = learning_profile.get("preferred_response_length", "medium")
        learning_style   = learning_profile.get("learning_style", "Not Set")
        weak_topics      = learning_profile.get("weak_topics", [])
        difficult_topics = (", ".join(weak_topics)) if weak_topics else "None identified yet"
        adaptive_context = (
            f"No verified high-confidence preferences yet.  "
            f"Default hints: preferred_length={preferred_length}, "
            f"learning_style={learning_style}, "
            f"difficult_topics={difficult_topics}."
        )
    elif not adaptive_context:
        adaptive_context = "No student learning profile available.  Use default teaching style."
    # ─────────────────────────────────────────────────────────────────────

    system = SYSTEM_PROMPT.format(
        academic_memory=academic_mem_str,
        goals=goals_str,
        adaptive_context=adaptive_context,
        structured_student_context=structured_student_ctx_str,
        available_resources=available_resources_str
    )

    # ── Sprint 5.3.2/5.3.3: Pending Action execution check ─────────────────────
    flow_instruction = None
    executed_pending = False
    
    # Track practice evaluation state variables (Sprint 5.4.1)
    is_evaluation = False
    practice_topic = None
    practice_flow = None
    practice_type = None
    practice_difficulty = None
    
    if session_id:
        from db.academic_repository import get_mentor_session
        from .pending_action_manager import check_and_execute_pending_action, save_pending_context
        from .practice_manager import handle_practice_state, get_difficulty
        
        session = get_mentor_session(session_id)
        if session:
            pending_ctx = session.get("pending_context")
            if pending_ctx and pending_ctx.get("status") == "pending" and pending_ctx.get("action") == "ANSWER_PRACTICE":
                is_evaluation = True
                practice_topic = pending_ctx.get("topic", "the concept")
                practice_flow = pending_ctx.get("flow_type", "Explanation")
                practice_type = pending_ctx.get("last_practice_type", "MCQ")
                practice_difficulty = get_difficulty(learning_profile)
        
        # 1. Delegate practice state management (Sprint 5.3.3.1)
        practice_res = handle_practice_state(session, user_input, learning_profile)
        if practice_res.handled:
            flow_instruction = practice_res.prompt_instruction
            executed_pending = True
            
        if practice_res.clear_pending:
            save_pending_context(session_id, {})
            
        if practice_res.next_pending_context:
            save_pending_context(session_id, practice_res.next_pending_context)
            
        # 2. If practice didn't handle it, check other pending actions (SHOW_EXAMPLE, etc.)
        if not executed_pending:
            flow_instruction = check_and_execute_pending_action(session_id, user_input)
            if flow_instruction:
                executed_pending = True



    # If no pending action was executed, decide the next step normally (Sprint 5.3.1)
    if not executed_pending:
        from .learning_flow_manager import decide_next_step
        from .pending_action_manager import build_pending_context, save_pending_context
        
        flow = decide_next_step(user_input, history)
        if flow:
            flow_instruction = flow.instruction
            # Store the new pending action context inside the session DB
            if session_id:
                pending = build_pending_context(flow, user_input)
                save_pending_context(session_id, pending)

    if flow_instruction:
        system = system + "\n\n" + flow_instruction
    # ── Sprint 5.4.3: Adaptive Revision Planner integration ───────────────────
    skip_revision = any(phrase in user_input.lower() for phrase in ["skip revision", "continue anyway", "teach the new", "no revision", "dont revise", "skip review"])
    if session_id and not skip_revision:
        try:
            from .pending_action_manager import extract_topic
            current_topic = extract_topic(user_input)
            if current_topic != "the concept":
                from .revision_planner import get_revision_recommendation
                student_id = session.get("username") if session else "student"
                rec = get_revision_recommendation(student_id, current_topic)
                if rec and rec.should_revise:
                    revision_instruction = (
                        f"The student would benefit from revising {rec.topic} before continuing. "
                        "Mention this naturally. Do not interrupt the lesson. Do not insist."
                    )
                    system = system + "\n\n" + revision_instruction
        except Exception as planner_ex:
            logger.warning("Fail safe triggered: Revision planner calculation failed: %s", planner_ex)
    # ──────────────────────────────────────────────────────────────────────────

    




    
    messages = []
    # Include up to the last 30 messages (15 turns) from the ACTIVE session only.
    # This gives the AI full conversational context for follow-up questions like
    # "give an example", "what about storage?", "continue", etc.
    # The full session history is already scoped to the active session by the caller.
    for m in history[-30:]:
        role = "user" if m.get("role") == "user" else "model"
        messages.append({"role": role, "text": m.get("message", "")})
    messages.append({"role": "user", "text": user_input})
    
    try:
        response = ai_service.generate_with_history(messages, system=system, max_tokens=1000)
        
        if not response:
            return "I'm sorry, I couldn't generate a response right now. Please try asking again."

        # Sprint 5.4.1.1/5.4.1.2: Extract practice attempt evaluation metadata asynchronously via helper
        if is_evaluation:
            try:
                from .practice_attempt_classifier import classify_practice_attempt
                classification = classify_practice_attempt(
                    topic=practice_topic,
                    flow_type=practice_flow,
                    practice_type=practice_type,
                    difficulty=practice_difficulty,
                    student_answer=user_input,
                    mentor_feedback=response
                )
                if classification:
                    # ── Sprint 6.0.1: Delegate to shared persistence service ──────
                    student_id = session.get("username") if session else "student"
                    
                    record_practice_attempt(
                        student_id=student_id,
                        session_id=session_id,
                        topic=practice_topic,
                        flow_type=practice_flow,
                        practice_type=practice_type,
                        difficulty=practice_difficulty,
                        result=classification.result,
                        evaluation_confidence=classification.confidence,
                        feedback_summary=classification.feedback_summary,
                        classifier_version=classification.classifier_version,
                    )
                    # ─────────────────────────────────────────────────────────────

            except Exception as ex:
                # FAIL SAFE: Log warning only, do not crash or interrupt the student response
                logger.warning("Fail safe triggered: Practice Attempt Classification failed: %s", ex)
                
        from .practice_manager import format_mcq_response
        mcq_patterns = ("A)", "B)", "C)", "D)", "A.", "B.", "C.", "D.", "(A)", "(B)", "(C)", "(D)")
        if any(pat in response for pat in mcq_patterns):
            response = format_mcq_response(response)

        return response


    except Exception as e:
        logger.error(f"Mentor engine error: {e}")
        return "I encountered an error while trying to process your request."

def generate_session_title(first_message):
    try:
        system = "You are a title generator. Generate a concise 2-4 word title for this student's query. Output ONLY the title, no quotes, no extra text."
        messages = [{"role": "user", "text": first_message}]
        title = ai_service.generate_with_history(messages, system=system, max_tokens=50).strip(' "')
        return title if title else "New Study Session"
    except Exception as e:
        logger.error(f"Title generation error: {e}")
        return "New Study Session"

