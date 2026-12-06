import httpx

from app.ai.providers.base import LLMResult, ProviderTimeout, ProviderUnavailable


class GeminiProvider:
    is_mock = False
    name = "gemini"

    def __init__(self, api_key: str | None, model: str, timeout: float, base_url: str | None = None):
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self.base_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")

    def complete(self, system, user, *, task="", context=None) -> LLMResult:
        if not self.api_key:
            raise ProviderUnavailable("gemini is selected but no API key is configured")
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        try:
            resp = httpx.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                json=body,
                headers={"x-goog-api-key": self.api_key},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usageMetadata") or {}
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            return LLMResult(text, "gemini", self.model, False, usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("gemini did not respond in time") from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderUnavailable(f"gemini returned HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise ProviderUnavailable("gemini is unreachable or returned an unexpected response") from exc
