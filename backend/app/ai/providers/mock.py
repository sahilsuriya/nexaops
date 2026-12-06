"""Deterministic mock provider.

It never pretends to be a model: every summary is prefixed as demo output, and the result is flagged
is_mock so the UI and run history show it. Each workflow registers a handler that renders the
already-computed deterministic facts into the output schema.
"""

import json
from collections.abc import Callable

from app.ai.providers.base import LLMResult, ProviderUnavailable

DEMO_PREFIX = "[Demo output — built-in mock provider, not a real AI model] "
_HANDLERS: dict[str, Callable[[dict], dict]] = {}


def mock_handler(task: str):
    def deco(fn: Callable[[dict], dict]):
        _HANDLERS[task] = fn
        return fn

    return deco


class MockLLMProvider:
    name = "mock"
    model = "mock-deterministic-1"
    is_mock = True

    def complete(self, system, user, *, task="", context=None) -> LLMResult:
        handler = _HANDLERS.get(task)
        if handler is None:
            raise ProviderUnavailable(f"Mock provider has no handler for task '{task}'")
        data = handler(context or {})
        if isinstance(data.get("summary"), str):
            data["summary"] = DEMO_PREFIX + data["summary"]
        text = json.dumps(data)
        return LLMResult(text, self.name, self.model, True, len(user) // 4, len(text) // 4)
