from typing import List, Optional
from .providers.base import AIProvider
from .providers.grok_provider import GrokProvider
from .providers.gemini_provider import GeminiProvider

class AIService:
    """
    Manages multiple AI providers. Tries providers in order of registration.
    """
    def __init__(self):
        self.providers: List[AIProvider] = []
        # Register providers (Groq first as per original logic, then Gemini)
        self.register_provider(GrokProvider())
        self.register_provider(GeminiProvider())

    def register_provider(self, provider: AIProvider):
        if provider.is_available():
            self.providers.append(provider)

    def is_available(self) -> bool:
        return len(self.providers) > 0

    def get_active_model_name(self) -> str:
        """
        Return the model identifier of the first available provider.
        Used by the Learning Signal extractor to stamp `extractor_model`.
        Returns 'unknown' if no provider is registered.
        """
        if self.providers:
            return getattr(self.providers[0], "model", "unknown")
        return "unknown"

    def generate(self, prompt: str, system: str = "", max_tokens: int = 1500, temperature: float = 0.7) -> Optional[str]:
        import logging
        logger = logging.getLogger("ai_service")
        
        for provider in self.providers:
            try:
                response = provider.generate(prompt, system, max_tokens, temperature)
                if response:
                    return response
            except Exception as e:
                logger.error(f"[{provider.__class__.__name__}] Provider error during generate: {e}")
                
        logger.error("ALL AI providers failed during generate(). Returning None.")
        return None

    def generate_with_history(self, messages: list[dict], system: str = "", max_tokens: int = 500, temperature: float = 0.8) -> Optional[str]:
        import logging
        logger = logging.getLogger("ai_service")
        
        for provider in self.providers:
            try:
                response = provider.generate_with_history(messages, system, max_tokens, temperature)
                if response:
                    return response
            except Exception as e:
                logger.error(f"[{provider.__class__.__name__}] Provider error during generate_with_history: {e}")
                
        logger.error("ALL AI providers failed during generate_with_history(). Returning None.")
        return None

# Singleton instance for the application
ai_service = AIService()
