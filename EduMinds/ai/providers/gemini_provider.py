import requests
import config
from .base import AIProvider

class GeminiProvider(AIProvider):
    def __init__(self, model: str = None):
        self.model = model or getattr(config, "GEMINI_MODEL", "gemini-2.0-flash")

    def is_available(self) -> bool:
        return bool(config.GEMINI_API_KEY)

    def generate(self, prompt: str, system: str = "", max_tokens: int = 1500, temperature: float = 0.7) -> str | None:
        if not self.is_available():
            return None
        
        url = (f"https://generativelanguage.googleapis.com/v1beta/"
               f"models/{self.model}:generateContent?key={config.GEMINI_API_KEY}")
        parts = [{"text": f"{system}\n\n{prompt}" if system else prompt}]
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        }
        try:
            r = requests.post(url, json=payload, timeout=getattr(config, "GEMINI_TIMEOUT", 45))
            if r.status_code == 200:
                resp_json = r.json()
                try:
                    return resp_json["candidates"][0]["content"]["parts"][0]["text"].strip()
                except KeyError:
                    import logging
                    finish_reason = resp_json.get("candidates", [{}])[0].get("finishReason", "UNKNOWN")
                    logging.getLogger("ai_service").error(f"[Gemini] Generation stopped prematurely. Finish Reason: {finish_reason}")
                    return None
                
            import logging
            logging.getLogger("ai_service").error(f"[Gemini] HTTP {r.status_code}: {r.text}")
            raise Exception(f"Gemini API returned {r.status_code}")
        except Exception as e:
            import logging
            logging.getLogger("ai_service").error(f"[Gemini] Error: {e}")
            raise e

    def generate_with_history(self, messages: list[dict], system: str = "", max_tokens: int = 500, temperature: float = 0.8) -> str | None:
        if not self.is_available():
            return None
            
        url = (f"https://generativelanguage.googleapis.com/v1beta/"
               f"models/{self.model}:generateContent?key={config.GEMINI_API_KEY}")
        contents = []
        for m in messages:
            role = "user" if m.get("role") == "user" else "model"
            contents.append({"role": role, "parts": [{"text": m.get("text", m.get("message", m.get("content", "")))}]})
        payload = {
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        }
        if system:
            payload["system_instruction"] = {"parts": [{"text": system}]}
        try:
            r = requests.post(url, json=payload, timeout=getattr(config, "GEMINI_TIMEOUT", 45))
            if r.status_code == 200:
                resp_json = r.json()
                try:
                    return resp_json["candidates"][0]["content"]["parts"][0]["text"].strip()
                except KeyError:
                    import logging
                    finish_reason = resp_json.get("candidates", [{}])[0].get("finishReason", "UNKNOWN")
                    logging.getLogger("ai_service").error(f"[Gemini] Generation stopped prematurely. Finish Reason: {finish_reason}")
                    return None
            
            import logging
            logging.getLogger("ai_service").error(f"[Gemini] HTTP {r.status_code}: {r.text}")
            
            # Since the provider failed, we raise an exception so that ai_service can log it and fall back
            raise Exception(f"Gemini API returned {r.status_code}")
        except Exception as e:
            import logging
            logging.getLogger("ai_service").error(f"[Gemini] Error: {e}")
            raise e

