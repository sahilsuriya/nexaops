import httpx

from app.ai.providers.base import LLMResult, ProviderTimeout, ProviderUnavailable


class OpenAICompatProvider:
    """Works with any OpenAI-compatible chat API: Groq, OpenAI, and self-hosted gateways."""

    is_mock = False

    def __init__(self, name: str, base_url: str, api_key: str | None, model: str, timeout: float):
        self.name, self.base_url, self.api_key, self.model, self.timeout = name, base_url.rstrip("/"), api_key, model, timeout

    def complete(self, system, user, *, task="", context=None) -> LLMResult:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.name} is selected but no API key is configured")
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}
            return LLMResult(
                text=data["choices"][0]["message"]["content"] or "",
                provider=self.name,
                model=self.model,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeout(f"{self.name} did not respond in time") from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderUnavailable(f"{self.name} returned HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise ProviderUnavailable(f"{self.name} is unreachable or returned an unexpected response") from exc
