# Selecciona un adaptador explícito sin cambiar de proveedor ante fallos.
import httpx

from app.configuracion.settings import Settings
from app.modulos.proveedores_ia.claude.claude_provider import ClaudeProvider
from app.modulos.proveedores_ia.errors import ProviderError
from app.modulos.proveedores_ia.gemini.gemini_provider import GeminiProvider
from app.modulos.proveedores_ia.interfaces.llm_provider import LLMProvider
from app.modulos.proveedores_ia.openai.openai_provider import OpenAIProvider
from app.modulos.proveedores_ia.servicios.request_limiter import LLM_LIMITER, RequestLimiter

_SLOT_LIMITERS: dict[str, RequestLimiter] = {}


def get_slot_limiter(slot_alias: str) -> RequestLimiter:
    limiter = _SLOT_LIMITERS.get(slot_alias)
    if limiter is None:
        limiter = RequestLimiter()
        _SLOT_LIMITERS[slot_alias] = limiter
    return limiter


def create_provider(
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
    limiter: RequestLimiter = LLM_LIMITER,
) -> LLMProvider:
    if not settings.llm_enabled:
        raise ProviderError("llm_disabled")
    try:
        settings.validate_llm()
    except ValueError:
        raise ProviderError("llm_not_configured") from None
    adapters = {"gemini": GeminiProvider, "openai": OpenAIProvider, "claude": ClaudeProvider}
    return adapters[settings.llm_default_provider](settings, transport=transport, limiter=limiter)


def create_provider_for_slot(
    settings: Settings,
    slot,
    *,
    model_override: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> LLMProvider:
    from app.modulos.proveedores_ia.servicios.llm_pool import settings_for_slot

    scoped = settings_for_slot(settings, slot, model_override=model_override)
    limiter = get_slot_limiter(slot.alias)
    return create_provider(scoped, transport=transport, limiter=limiter)
