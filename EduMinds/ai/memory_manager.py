"""
EduMinds AI - Intelligent Conversation Memory Manager
Extracts and maintains structured session memory.
"""
import json
import logging
from ai.ai_service import ai_service

logger = logging.getLogger(__name__)

def update_conversation_memory(messages: list, current_memory: dict) -> dict:
    """
    Evaluates the conversation history and extracts structured facts.
    """
    if not ai_service.is_available():
        return current_memory
        
    current_memory_json = json.dumps(current_memory, indent=2) if current_memory else "{}"
    
    system_prompt = f"""You are an AI Memory Assistant for a university student counseling system.
Your job is to extract and update structured information from a conversation between a student and an AI Counselor.
    
Current Memory:
{current_memory_json}

Instructions:
1. Update the memory based on the latest messages.
2. Return ONLY a valid JSON object matching the schema below.
3. CRITICAL: You MUST preserve all existing information from Current Memory unless the new messages explicitly contradict or update it (e.g. changing "2nd year" to "3rd year"). Do NOT delete fields just because they aren't mentioned in the recent messages.
4. Latest information MUST overwrite older information if there is a conflict.
5. Do NOT hallucinate or guess. If a field is not mentioned and not in Current Memory, leave it empty.
6. Extract multiple stressors or concerns into the "concerns" list.
7. Extract any other important personal facts (such as names of friends, hobbies, life events) into the "other_facts" list.
8. Output ONLY the JSON string. Do not include markdown formatting like ```json ... ```.

Required JSON Schema:
{{
  "personal_info": {{
    "name": "",
    "year": "",
    "department": "",
    "favorite_subject": ""
  }},
  "concerns": [],
  "emotions": [],
  "goals": [],
  "other_facts": []
}}
"""
    
    # We only need to analyze the last few messages, or the whole history if it's short.
    # To keep token usage low, we pass the messages to generate() directly.
    # We format messages into a single text block.
    
    conversation_text = ""
    for msg in messages[-5:]:  # Analyze up to the last 5 turns
        role = msg.get("role", "unknown")
        content = msg.get("content", msg.get("message", ""))
        conversation_text += f"{role.upper()}: {content}\n"
        
    prompt = f"Analyze the following recent conversation and output the updated JSON memory.\n\nConversation:\n{conversation_text}"
    
    try:
        response = ai_service.generate(prompt, system=system_prompt, max_tokens=800, temperature=0.1)
        
        if response:
            import re
            # Extract JSON block using regex
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                cleaned_response = json_match.group(0)
                try:
                    new_memory = json.loads(cleaned_response)
                    return new_memory
                except json.JSONDecodeError as e:
                    import logging
                    logging.getLogger("memory_pipeline").error(f"JSON decode error: {e}. Raw response: {response}")
            else:
                import logging
                logging.getLogger("memory_pipeline").error(f"No JSON found in response. Raw response: {response}")
                
        return current_memory
    except Exception as e:
        logger.error(f"Failed to update conversation memory: {e}")
        
    return current_memory
