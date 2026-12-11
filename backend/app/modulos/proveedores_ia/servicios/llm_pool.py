"""Resolución y rotación segura de múltiples claves/cuentas de proveedores LLM."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import SecretStr

from app.configuracion.settings import Settings
from app.modulos.proveedores_ia.schemas import validate_model

ProviderName = Literal["gemini", "openai", "claude"]

DEFAULT_MODELS: dict[ProviderName, str] = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "claude": "claude-sonnet-4-5",
}

PROVIDER_LABELS: dict[ProviderName, str] = {
    "gemini": "Gemini",
    "openai": "OpenAI",
    "claude": "Claude",
}

PROVIDER_MODEL_OPTIONS: dict[ProviderName, tuple[str, ...]] = {
    "gemini": ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"),
    "openai": ("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"),
    "claude": ("claude-sonnet-4-5", "claude-haiku-4-5"),
}

_ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


@dataclass(frozen=True, slots=True)
class LlmSlot:
    """Cuenta o clave configurada para un proveedor LLM sin exponer credenciales."""

    alias: str
    label: str
    provider: ProviderName
    model: str
    api_key: str = field(repr=False)
    enabled: bool
    reason: str | None = None
    daily_limit: int = 5


def _is_valid_key(raw: str) -> bool:
    return bool(raw) and raw == raw.strip() and all(33 <= ord(char) <= 126 for char in raw)


def parse_provider_keys(
    primary: SecretStr,
    extra: SecretStr,
    *,
    strict_primary: bool = False,
) -> list[tuple[str | None, str]]:
    """Extrae pares (alias_opcional, api_key) sin duplicados desde el entorno backend."""
    entries: list[tuple[str | None, str]] = []
    seen_keys: set[str] = set()

    raw_primary = primary.get_secret_value()
    if raw_primary:
        if strict_primary and not _is_valid_key(raw_primary):
            raise ValueError("Configura la clave del proveedor exclusivamente en el backend")
        if _is_valid_key(raw_primary):
            entries.append((None, raw_primary))
            seen_keys.add(raw_primary)

    raw_extra = extra.get_secret_value().strip()
    if raw_extra:
        for chunk in raw_extra.split(","):
            token = chunk.strip()
            if not token:
                continue
            alias: str | None = None
            secret = token
            if ":" in token:
                candidate_alias, _, candidate_secret = token.partition(":")
                if _ALIAS_PATTERN.fullmatch(candidate_alias.strip()):
                    alias = candidate_alias.strip()
                    secret = candidate_secret.strip()
            if not _is_valid_key(secret):
                raise ValueError("Configura la clave del proveedor exclusivamente en el backend")
            if secret in seen_keys:
                continue
            entries.append((alias, secret))
            seen_keys.add(secret)
    return entries


def provider_confirmed(settings: Settings, provider: ProviderName) -> bool:
    """Verifica el consentimiento de uso gratuito o de pago configurado para el proveedor."""
    if provider == "gemini":
        return bool(getattr(settings, "llm_free_tier_confirmed", False))
    return bool(getattr(settings, "llm_paid_usage_confirmed", False))


def _slot_model(settings: Settings, provider: ProviderName) -> str:
    explicit = str(
        getattr(
            settings,
            {"gemini": "gemini_model", "openai": "openai_model", "claude": "anthropic_model"}[
                provider
            ],
            "",
        )
        or ""
    ).strip()
    if explicit:
        return explicit
    default_model = str(getattr(settings, "llm_model", "") or "").strip()
    if provider == getattr(settings, "llm_default_provider", "gemini") and default_model:
        return default_model
    return DEFAULT_MODELS[provider]


def resolve_llm_slots(settings: Settings) -> list[LlmSlot]:
    """Construye la lista ordenada de cuentas/claves disponibles según el entorno backend."""
    default_provider = getattr(settings, "llm_default_provider", "gemini")
    order: list[ProviderName] = [default_provider]
    for candidate in ("gemini", "openai", "claude"):
        if candidate not in order:
            order.append(candidate)  # type: ignore[arg-type]

    empty = SecretStr("")
    provider_secrets: dict[ProviderName, tuple[SecretStr, SecretStr]] = {
        "gemini": (
            getattr(settings, "gemini_api_key", empty),
            getattr(settings, "gemini_api_keys", empty),
        ),
        "openai": (
            getattr(settings, "openai_api_key", empty),
            getattr(settings, "openai_api_keys", empty),
        ),
        "claude": (
            getattr(settings, "anthropic_api_key", empty),
            getattr(settings, "anthropic_api_keys", empty),
        ),
    }

    slots: list[LlmSlot] = []
    seen_aliases: set[str] = set()
    slot_daily_limit = getattr(settings, "llm_slot_daily_limit", None) or getattr(
        settings, "llm_daily_request_limit", 5
    )

    for provider in order:
        primary, extra = provider_secrets[provider]
        try:
            keys = parse_provider_keys(primary, extra, strict_primary=False)
        except ValueError:
            continue
        if not keys:
            continue

        model = _slot_model(settings, provider)
        model_ok = True
        try:
            validate_model(model)
        except ValueError:
            model_ok = False

        confirmed = provider_confirmed(settings, provider)
        reason: str | None = None
        if not getattr(settings, "llm_enabled", False):
            reason = "Generación desactivada en configuración."
        elif not confirmed:
            reason = "Requiere confirmar uso gratuito o de pago en el backend."
        elif not model_ok:
            reason = "Modelo configurado no válido."

        for index, (custom_alias, secret) in enumerate(keys, start=1):
            slug = (custom_alias or str(index)).lower()
            alias = f"{provider}:{slug}"
            if alias in seen_aliases:
                alias = f"{provider}:{slug}-{index}"
            seen_aliases.add(alias)

            display_account = custom_alias or f"Cuenta {index}"
            label = f"{PROVIDER_LABELS[provider]} · {display_account}"
            slots.append(
                LlmSlot(
                    alias=alias,
                    label=label,
                    provider=provider,
                    model=model,
                    api_key=secret,
                    enabled=reason is None,
                    reason=reason,
                    daily_limit=slot_daily_limit,
                )
            )
    return slots


def settings_for_slot(
    settings: Settings,
    slot: LlmSlot,
    *,
    model_override: str | None = None,
) -> Settings:
    """Devuelve una copia de Settings configurada para operar únicamente con el slot elegido."""
    key_field = {
        "gemini": "gemini_api_key",
        "openai": "openai_api_key",
        "claude": "anthropic_api_key",
    }[slot.provider]
    return settings.model_copy(
        update={
            "llm_default_provider": slot.provider,
            "llm_model": (model_override or slot.model).strip(),
            key_field: SecretStr(slot.api_key),
        }
    )
