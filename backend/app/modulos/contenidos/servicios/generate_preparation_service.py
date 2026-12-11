# Envía una preparación reservada una sola vez y persiste su resultado o fallo.
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

from app.configuracion.settings import Settings
from app.modulos.contenidos.cost_schemas import CostBasis
from app.modulos.contenidos.errors import ContentError
from app.modulos.contenidos.execution_schemas import ExecutionConfiguration
from app.modulos.contenidos.generation_messages import generation_failure_message
from app.modulos.contenidos.repositorios.generation_claim_repository import (
    GenerationClaimRepository,
)
from app.modulos.contenidos.schemas import EducationalResource
from app.modulos.contenidos.servicios.generation_trace_service import GenerationTraceService
from app.modulos.proveedores_ia.errors import ProviderError
from app.modulos.proveedores_ia.schemas import GenerationTarget
from app.modulos.proveedores_ia.servicios.llm_factory import create_provider


class GenerationCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider_slot: str | None = None
    preferred_model: str | None = None


class GenerationResponse(BaseModel):
    id: UUID
    status: Literal["succeeded", "failed"]
    resource: EducationalResource | None = None
    message: str | None = None


def generation_enabled(settings: Settings):
    from app.modulos.proveedores_ia.servicios.llm_pool import resolve_llm_slots

    if not settings.llm_enabled:
        return False
    slots = resolve_llm_slots(settings)
    if slots:
        return any(slot.enabled for slot in slots)
    default_provider = getattr(settings, "llm_default_provider", "gemini")
    free_confirmed = bool(getattr(settings, "llm_free_tier_confirmed", False))
    paid_confirmed = bool(getattr(settings, "llm_paid_usage_confirmed", False))
    return (default_provider == "gemini" and free_confirmed) or (
        default_provider in ("openai", "claude") and paid_confirmed
    )


class GeneratePreparationService:
    def __init__(
        self, claim: GenerationClaimRepository, trace: GenerationTraceService, settings: Settings
    ):
        self.claim, self.trace, self.settings = claim, trace, settings

    def generate(
        self,
        identifier: UUID,
        owner: UUID,
        provider_slot: str | None = None,
        preferred_model: str | None = None,
    ):
        from app.modulos.proveedores_ia.servicios.llm_factory import create_provider_for_slot
        from app.modulos.proveedores_ia.servicios.llm_pool import (
            PROVIDER_MODEL_OPTIONS,
            resolve_llm_slots,
        )

        if not generation_enabled(self.settings):
            raise HTTPException(503, "La generación aún no está habilitada para este proveedor.")

        slots = resolve_llm_slots(self.settings)
        enabled_slots = [slot for slot in slots if slot.enabled]
        requested_slot = None if provider_slot in (None, "", "auto") else provider_slot.strip()
        requested_model = None if not preferred_model else preferred_model.strip()

        if requested_slot is None and requested_model is None and len(enabled_slots) <= 1:
            try:
                provider = create_provider(self.settings)
            except ProviderError:
                raise HTTPException(
                    503, "La generación no está disponible. Revisa la configuración local."
                ) from None
            target = GenerationTarget(
                provider=self.settings.llm_default_provider,
                requested_model=self.settings.llm_model,
            )
            claim_kwargs: dict = {}
            if len(enabled_slots) == 1:
                claim_kwargs["key_alias"] = enabled_slots[0].alias
        else:
            if requested_slot is not None:
                matched = next((slot for slot in slots if slot.alias == requested_slot), None)
                if matched is None:
                    raise HTTPException(
                        422, "La cuenta de generación seleccionada no existe en el servidor."
                    )
                if not matched.enabled:
                    raise HTTPException(
                        503,
                        matched.reason
                        or "La generación no está habilitada para la cuenta elegida.",
                    )
                chosen_slot = matched
                if requested_model is not None:
                    allowed = set(PROVIDER_MODEL_OPTIONS.get(chosen_slot.provider, ())) | {
                        chosen_slot.model
                    }
                    if requested_model not in allowed:
                        raise HTTPException(
                            422,
                            "El modelo seleccionado no pertenece al proveedor elegido.",
                        )
                    chosen_model = requested_model
                else:
                    chosen_model = chosen_slot.model
            else:
                candidates = enabled_slots
                if requested_model is not None:
                    candidates = [
                        slot
                        for slot in enabled_slots
                        if requested_model in PROVIDER_MODEL_OPTIONS.get(slot.provider, ())
                        or requested_model == slot.model
                    ]
                    if not candidates:
                        raise HTTPException(
                            422, "Ninguna cuenta activa admite el modelo seleccionado."
                        )
                usage = self.claim.slot_usage(candidates)["slots"]
                ready = [
                    (idx, slot, usage[slot.alias]["used"])
                    for idx, slot in enumerate(candidates)
                    if usage[slot.alias]["used"] < slot.daily_limit
                    and not usage[slot.alias]["recent"]
                    and not usage[slot.alias]["busy"]
                ]
                if ready:
                    _, chosen_slot, _ = min(ready, key=lambda item: (item[2], item[0]))
                elif any(usage[slot.alias]["used"] < slot.daily_limit for slot in candidates):
                    raise HTTPException(
                        429,
                        "Espera un minuto antes de generar otro recurso.",
                        headers={"Retry-After": "60"},
                    )
                else:
                    raise HTTPException(
                        429, "Se alcanzó el límite diario de generación. Continúa mañana."
                    )
                chosen_model = requested_model or chosen_slot.model

            try:
                provider = create_provider_for_slot(
                    self.settings, chosen_slot, model_override=chosen_model
                )
            except ProviderError:
                raise HTTPException(
                    503, "La generación no está disponible. Revisa la configuración local."
                ) from None

            first_for_provider = next(
                (slot.alias for slot in slots if slot.provider == chosen_slot.provider),
                None,
            )
            target = GenerationTarget(provider=chosen_slot.provider, requested_model=chosen_model)
            claim_kwargs = dict(
                key_alias=chosen_slot.alias,
                slot_only=True,
                include_legacy_unaliased=(chosen_slot.alias == first_for_provider),
            )
            daily_limit = chosen_slot.daily_limit
            cost_basis = (
                CostBasis(requested_model=target.requested_model)
                if target.provider == "gemini"
                else None
            )
            request = self.claim.claim(
                identifier,
                owner,
                target,
                daily_limit,
                cost_basis=cost_basis,
                execution_configuration=ExecutionConfiguration(
                    max_input_chars=self.settings.llm_max_input_chars,
                    max_output_tokens=self.settings.llm_max_output_tokens,
                    timeout_seconds=self.settings.llm_timeout_seconds,
                ),
                **claim_kwargs,
            )
            try:
                result = provider.generate(request)
            except ProviderError as error:
                self.trace.fail(identifier, owner, error.code, metadata=error.metadata)
                return GenerationResponse(
                    id=identifier,
                    status="failed",
                    message=generation_failure_message(error.code),
                )
            except Exception:
                self.trace.fail(identifier, owner, "generation_interrupted")
                return GenerationResponse(
                    id=identifier,
                    status="failed",
                    message="La generación se interrumpió. No se reintentó.",
                )
            try:
                resource = self.trace.finish(identifier, owner, result)
            except ContentError:
                return GenerationResponse(
                    id=identifier,
                    status="failed",
                    message=(
                        "La respuesta no superó la validación de formato y citas. "
                        "No se publicará como recurso."
                    ),
                )
            return GenerationResponse(id=identifier, status="succeeded", resource=resource)

        # Ruta estándar de una sola cuenta/configuración.
        cost_basis = (
            CostBasis(requested_model=target.requested_model)
            if target.provider == "gemini"
            else None
        )
        request = self.claim.claim(
            identifier,
            owner,
            target,
            self.settings.llm_daily_request_limit,
            cost_basis=cost_basis,
            execution_configuration=ExecutionConfiguration(
                max_input_chars=self.settings.llm_max_input_chars,
                max_output_tokens=self.settings.llm_max_output_tokens,
                timeout_seconds=self.settings.llm_timeout_seconds,
            ),
            **claim_kwargs,
        )
        try:
            result = provider.generate(request)
        except ProviderError as error:
            self.trace.fail(identifier, owner, error.code, metadata=error.metadata)
            return GenerationResponse(
                id=identifier,
                status="failed",
                message=generation_failure_message(error.code),
            )
        except Exception:
            self.trace.fail(identifier, owner, "generation_interrupted")
            return GenerationResponse(
                id=identifier,
                status="failed",
                message="La generación se interrumpió. No se reintentó.",
            )
        try:
            resource = self.trace.finish(identifier, owner, result)
        except ContentError:
            return GenerationResponse(
                id=identifier,
                status="failed",
                message=(
                    "La respuesta no superó la validación de formato y citas. "
                    "No se publicará como recurso."
                ),
            )
        return GenerationResponse(id=identifier, status="succeeded", resource=resource)
