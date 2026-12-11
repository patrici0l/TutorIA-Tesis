"""Esquemas de respuesta para cuentas y modelos configurados de IA generativa."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ProviderSlotInfo(BaseModel):
    alias: str
    label: str
    provider: Literal["gemini", "openai", "claude"]
    model: str
    available_models: list[str]
    enabled: bool
    reason: str | None = None
    daily_limit: int
    used: int
    remaining: int
    cooldown_active: bool = False
    busy: bool = False


class ProvidersStatusResponse(BaseModel):
    enabled: bool
    total_daily_limit: int
    total_used: int
    total_remaining: int
    resets_at: datetime
    slots: list[ProviderSlotInfo]
