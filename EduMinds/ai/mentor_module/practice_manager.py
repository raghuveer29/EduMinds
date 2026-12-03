"""
EduMinds AI – Practice Manager  (Sprint 5.3.3)
==============================================
Manages generation and evaluation of small learning activities (MCQ,
Short Answer, Fill in the Blank, Code Prediction, and Mini Coding).

Decides practice type based on topic type:
  - Programming -> Code Prediction, Mini Coding Exercise
  - Theory -> MCQ, Short Answer, Fill in the Blank
  - Revision -> Quick Quiz (MCQ/Short Answer/Fill in the Blank)
  - Exam Mode -> Short Answer

Decides difficulty level based on Student Profile:
  - Beginner -> Easy
  - Intermediate -> Medium
  - Advanced -> Challenge
  - Default -> Easy
"""

import re
import random
import logging

logger = logging.getLogger(__name__)

def format_mcq_response(text: str) -> str:
    """
    Format MCQ practice question response so that each option appears on a separate line
    and ends with 'Reply with A, B, C or D.'
    """
    if not text:
        return text

    # Pattern to find options that are inline (preceded by spaces rather than newline)
    inline_pattern = re.compile(r'(?<!\n)\s+([A-D1-4][\.\)]|\([A-D1-4]\))\s+')
    
    lines = text.split('\n')
    new_lines = []
    has_mcq_options = False
    
    for line in lines:
        # Check if line contains multiple options stuck together (e.g. A) ... B) ...)
        matches = list(re.finditer(r'(?:[A-D1-4][\.\)]|\([A-D1-4]\))', line))
        if len(matches) > 1:
            has_mcq_options = True
            formatted_line = inline_pattern.sub(r'\n\n\1 ', line)
            new_lines.extend(formatted_line.split('\n'))
        else:
            if len(matches) == 1:
                has_mcq_options = True
            new_lines.append(line)

    result = '\n'.join(new_lines)
    
    # If MCQ options were detected, ensure "Reply with A, B, C or D." is present at the end
    if has_mcq_options or re.search(r'\b[A-D][\.\)]\b', result):
        if not re.search(r'Reply with\s+[A-D]', result, re.IGNORECASE):
            result = result.strip() + "\n\nReply with A, B, C or D."

    return result

def get_difficulty(profile: dict | None) -> str:
    """
    Extract student difficulty level from learning profile.
    """
    if not profile:
        return "Easy"
    
    # Check potential profile keys for experience level
    level = (profile.get("difficulty") or profile.get("student_level") or 
             profile.get("level") or profile.get("learning_level") or "Beginner")
    
    level_str = str(level).strip().capitalize()
    if level_str == "Intermediate":
        return "Medium"
    elif level_str == "Advanced":
        return "Challenge"
    return "Easy"

def select_practice_type(flow_type: str, last_practice_type: str | None = None) -> str:
    """
    Select appropriate practice type based on flow type and previous practice type.
    """
    if flow_type == "Exam Answer":
        return "Short Answer"

    if flow_type == "Programming":
        # Programming rotation: Code Prediction <-> Mini Coding Exercise
        if last_practice_type == "Code Prediction":
            return "Mini Coding Exercise"
        return "Code Prediction"
        
    # Theory rotation: MCQ -> Short Answer -> Fill in the Blank -> MCQ -> ...
    if last_practice_type == "MCQ":
        return "Short Answer"
    elif last_practice_type == "Short Answer":
        return "Fill in the Blank"
    return "MCQ"

def get_practice_generation_instruction(topic: str, flow_type: str, profile: dict | None, last_practice_type: str | None = None) -> tuple[str, str]:
    """
    Build prompt instruction for generating a practice question.
    Returns a tuple of (instruction_str, chosen_practice_type).
    """
    difficulty = get_difficulty(profile)
    practice_type = select_practice_type(flow_type, last_practice_type)

    if practice_type == "MCQ":
        instruction = (
            "Generate exactly ONE {} practice activity of type 'MCQ' about {}.\n"
            "Do NOT show the answer or solution. Ask the student to solve it.\n"
            "FORMAT REQUIREMENTS FOR MCQ:\n"
            "Header: 📘 Practice Question\n\n"
            "[Question Text]\n\n"
            "A) [Option A]\n\n"
            "B) [Option B]\n\n"
            "C) [Option C]\n\n"
            "D) [Option D]\n\n"
            "Reply with A, B, C or D.\n"
            "CRITICAL: Each option MUST be on its OWN SEPARATE line. Do NOT format options inline or as a single paragraph."
        ).format(difficulty, topic)
    else:
        instruction = (
            "Generate exactly ONE {} practice activity of type '{}' about {}.\n"
            "Do NOT show the answer or solution. Ask the student to solve it.\n"
            "Keep it concise, friendly, and do not overwhelm the student."
        ).format(difficulty, practice_type, topic)

    logger.debug("Practice Generation: type=%s, diff=%s, topic=%s", practice_type, difficulty, topic)
    return instruction, practice_type

def get_practice_evaluation_instruction(topic: str, flow_type: str) -> str:
    """
    Build prompt instruction for evaluating the student's answer.
    """
    if flow_type == "Programming":
        instruction = (
            "The student is submitting their code or answer to the programming practice question you generated in the previous turn about {}.\n"
            "CRITICAL: Check the student's submission character-by-character for any logic or syntax errors.\n"
            "Format your response using this exact structure:\n\n"
            "If Correct:\n"
            "✅ Correct!\n\n"
            "Explanation\n"
            "<Short explanation of why the code/solution is correct>\n\n"
            "Example\n"
            "<Simple practical code example if applicable>\n\n"
            "Key Takeaway\n"
            "<One-line memory tip>\n\n"
            "If Incorrect:\n"
            "❌ Incorrect\n\n"
            "Correct Answer\n"
            "<Correct fix or syntax>\n\n"
            "Explanation\n"
            "<Why the fix is correct>\n\n"
            "Example\n"
            "<Short working code example>\n\n"
            "Remember\n"
            "<One-line revision tip>"
        ).format(topic)
    else:
        instruction = (
            "The student is answering the practice question you generated in the previous turn about {}.\n"
            "Evaluate their answer thoroughly. Format your response using this exact structure:\n\n"
            "If Correct:\n"
            "✅ Correct!\n\n"
            "Explanation\n"
            "<Short explanation of why the answer is correct>\n\n"
            "Example\n"
            "<Simple practical example if applicable>\n\n"
            "Key Takeaway\n"
            "<One-line memory tip>\n\n"
            "If Incorrect:\n"
            "❌ Incorrect\n\n"
            "Correct Answer\n"
            "<Correct option or solution>\n\n"
            "Explanation\n"
            "<Why the correct answer is right and why their choice was wrong>\n\n"
            "Example\n"
            "<Short practical example>\n\n"
            "Remember\n"
            "<One-line revision tip>"
        ).format(topic)

    logger.debug("Practice Evaluation instruction generated for topic: %s (flow_type: %s)", topic, flow_type)
    return instruction




class PracticeResult:
    def __init__(self, handled: bool, prompt_instruction: str | None = None, next_pending_context: dict | None = None, clear_pending: bool = False):
        self.handled = handled
        self.prompt_instruction = prompt_instruction
        self.next_pending_context = next_pending_context
        self.clear_pending = clear_pending


def handle_practice_state(session: dict | None, user_input: str, learning_profile: dict | None) -> PracticeResult:
    """
    Evaluates the current session's pending context to determine if a practice-related
    action should be executed or if the practice state transitioned, rotating practice types.
    """
    if not session:
        return PracticeResult(handled=False)

    pending_ctx = session.get("pending_context")
    if not pending_ctx or pending_ctx.get("status") != "pending":
        return PracticeResult(handled=False)

    action = pending_ctx.get("action")
    topic = pending_ctx.get("topic", "the concept")
    last_practice_type = pending_ctx.get("last_practice_type")
    flow_type = pending_ctx.get("flow_type", "Explanation")

    if action == "ANSWER_PRACTICE":
        # Student is responding to a practice question we generated
        flow_instruction = get_practice_evaluation_instruction(topic, flow_type)

        return PracticeResult(
            handled=True,
            prompt_instruction=flow_instruction,
            clear_pending=True
        )

    elif action == "PRACTICE":
        # We offered practice, check if student accepted
        from .pending_action_manager import is_continuation_reply
        if is_continuation_reply(user_input):
            from datetime import datetime, timezone
            
            flow_instruction, chosen_type = get_practice_generation_instruction(
                topic, flow_type, learning_profile, last_practice_type
            )
            next_pending = {
                "action": "ANSWER_PRACTICE",
                "topic": topic,
                "flow_type": flow_type,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "pending",
                "expires_after": 1,
                "last_practice_type": chosen_type
            }
            return PracticeResult(
                handled=True,
                prompt_instruction=flow_instruction,
                next_pending_context=next_pending
            )
        else:
            # Student changed topic/declined -> expire
            return PracticeResult(
                handled=False,
                clear_pending=True
            )

    return PracticeResult(handled=False)



