import requests
import config
from .base import AIProvider

class GrokProvider(AIProvider):
    _GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
    
    def __init__(self, model: str = None):
        self.model = model or getattr(config, "GROK_MODEL", "openai/gpt-oss-20b")

    def is_available(self) -> bool:
        return bool(config.GROK_API_KEY)

    def generate(self, prompt: str, system: str = "", max_tokens: int = 1500, temperature: float = 0.7) -> str | None:
        if not self.is_available():
            return None

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {config.GROK_API_KEY}",
            "Content-Type": "application/json",
        }

        try:
            r = requests.post(self._GROQ_URL, headers=headers, json=payload, timeout=20)
            if r.status_code == 200:
                data = r.json()
                return data["choices"][0]["message"]["content"].strip()
            else:
                print(f"[Groq] HTTP {r.status_code}: {r.text[:300]}")
                return None
        except Exception as e:
            print(f"[Groq] Error: {e}")
            return None

    def generate_with_history(self, messages: list[dict], system: str = "", max_tokens: int = 500, temperature: float = 0.8) -> str | None:
        if not self.is_available():
            return None

        formatted = []
        if system:
            formatted.append({"role": "system", "content": system})
        for m in messages:
            role = m.get("role", "user")
            if role == "model":
                role = "assistant"
            content = m.get("text", m.get("content", m.get("message", "")))
            if content:
                formatted.append({"role": role, "content": content})

        if not formatted or formatted[-1]["role"] not in ("user",):
            return None  # safety check

        payload = {
            "model": self.model,
            "messages": formatted,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {config.GROK_API_KEY}",
            "Content-Type": "application/json",
        }

        try:
            r = requests.post(self._GROQ_URL, headers=headers, json=payload, timeout=20)
            if r.status_code == 200:
                data = r.json()
                return data["choices"][0]["message"]["content"].strip()
            else:
                print(f"[Groq] HTTP {r.status_code}: {r.text[:300]}")
                return None
        except Exception as e:
            print(f"[Groq] Error: {e}")
            return None
