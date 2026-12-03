from abc import ABC, abstractmethod

class AIProvider(ABC):
    """
    Base interface for all AI providers to ensure consistency.
    """

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True if the provider is configured and available."""
        pass

    @abstractmethod
    def generate(self, prompt: str, system: str = "", max_tokens: int = 1500, temperature: float = 0.7) -> str | None:
        """Generates a single-turn response."""
        pass

    @abstractmethod
    def generate_with_history(self, messages: list[dict], system: str = "", max_tokens: int = 500, temperature: float = 0.8) -> str | None:
        """Generates a multi-turn response using conversation history."""
        pass
