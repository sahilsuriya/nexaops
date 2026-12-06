from dataclasses import dataclass
from typing import Protocol


class LLMError(Exception):
    """Base class. Messages are safe to show to users (never contain keys or document text)."""


class ProviderTimeout(LLMError):
    pass


class ProviderUnavailable(LLMError):
    pass


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    is_mock: bool = False
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMProvider(Protocol):
    name: str
    model: str
    is_mock: bool

    def complete(self, system: str, user: str, *, task: str = "", context: dict | None = None) -> LLMResult:
        """Return a JSON string in LLMResult.text. `task`/`context` are used only by the mock provider."""
        ...
