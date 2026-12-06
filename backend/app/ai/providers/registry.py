import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import LLMProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.openai_compat import OpenAICompatProvider
from app.core.config import Settings, get_settings
from app.models.platform import ProviderSetting

SUPPORTED = ("mock", "groq", "openai", "gemini")


def build_provider(name: str, s: Settings, *, model: str | None = None, endpoint: str | None = None, api_key: str | None = None) -> LLMProvider:
    t = s.llm_timeout_seconds
    if name == "groq":
        return OpenAICompatProvider("groq", endpoint or s.groq_base_url, api_key or s.groq_api_key, model or s.groq_model, t)
    if name == "openai":
        return OpenAICompatProvider("openai", endpoint or s.openai_base_url, api_key or s.openai_api_key, model or s.openai_model, t)
    if name == "gemini":
        return GeminiProvider(api_key or s.gemini_api_key, model or s.gemini_model, t, endpoint)
    return MockLLMProvider()


def provider_for_tenant(db: Session, tenant_id: str) -> LLMProvider:
    """Tenant override (if an admin configured one) -> environment default -> mock."""
    s = get_settings()
    row = db.scalar(select(ProviderSetting).where(ProviderSetting.tenant_id == tenant_id, ProviderSetting.is_active.is_(True)))
    if row and row.provider in SUPPORTED:
        key = os.environ.get(row.secret_ref) if row.secret_ref else None
        return build_provider(row.provider, s, model=row.model, endpoint=row.endpoint, api_key=key)
    return build_provider(s.llm_provider, s)


def describe(provider: LLMProvider) -> dict:
    configured = provider.is_mock or bool(getattr(provider, "api_key", None))
    return {"provider": provider.name, "model": provider.model, "is_mock": provider.is_mock, "configured": configured}
