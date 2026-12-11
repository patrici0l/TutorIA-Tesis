# Expone preparación, envío explícito, historial privado y cupo de generación.
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy.orm import Session

from app.base_datos.session import get_session
from app.configuracion.settings import Settings, get_settings
from app.modulos.contenidos.adaptation_schemas import PreparationRequest
from app.modulos.contenidos.errors import ContentError
from app.modulos.contenidos.history_schemas import HistoryDetail, HistoryPage
from app.modulos.contenidos.preparation_schemas import PreparationResponse
from app.modulos.contenidos.provider_schemas import ProviderSlotInfo, ProvidersStatusResponse
from app.modulos.contenidos.quota_schemas import GenerationQuota
from app.modulos.contenidos.repositorios.generation_claim_repository import (
    GenerationClaimRepository,
)
from app.modulos.contenidos.repositorios.generation_repository import GenerationRepository
from app.modulos.contenidos.repositorios.history_repository import HistoryRepository
from app.modulos.contenidos.schemas import ContentRequest
from app.modulos.contenidos.servicios.adaptation_service import AdaptationService
from app.modulos.contenidos.servicios.generate_preparation_service import (
    GeneratePreparationService,
    GenerationCommand,
    GenerationResponse,
    generation_enabled,
)
from app.modulos.contenidos.servicios.generation_trace_service import GenerationTraceService
from app.modulos.contenidos.servicios.history_service import HistoryService
from app.modulos.contenidos.servicios.preparation_service import ERRORS, PreparationService
from app.modulos.contenidos.servicios.prepare_content_service import PrepareContentService
from app.modulos.contenidos.servicios.prepare_direct_content_service import (
    PrepareDirectContentService,
)
from app.modulos.contenidos.servicios.resource_validation_service import ResourceValidationService
from app.modulos.perfiles.repositorios.profile_repository import ProfileRepository
from app.modulos.rag.prompts.educational_prompt import EducationalPromptBuilder
from app.modulos.rag.router import get_search_service
from app.modulos.rag.servicios.search_service import SearchService
from app.nucleo.dependencias.auth import require_client_header
from app.nucleo.dependencias.autorizacion import Owner

router = APIRouter(prefix="/content", tags=["content"])


class ComparisonRequest(ContentRequest):
    course: str = Field(min_length=1, max_length=160)


@router.post("/compare", dependencies=[Depends(require_client_header)])
def compare_contexts(request: ComparisonRequest, user: Owner,
                     search: Annotated[SearchService, Depends(get_search_service)],
                     settings: Annotated[Settings, Depends(get_settings)]):
    preparer = PrepareContentService(search, EducationalPromptBuilder())
    cases = []
    for scope in ("direct", "teacher", "teacher_wikipedia"):
        try:
            case = request.model_copy(update={"source_scope": None if scope == "direct" else scope})
            if scope == "direct":
                prepared = PrepareDirectContentService().prepare(case, settings.llm_max_input_chars)
                sources = []
            else:
                prepared = preparer.prepare(case, user.id, settings.llm_max_input_chars)
                sources = json.loads(prepared.sources_json)
            cases.append(dict(scope=scope, status="prepared", sources=[
                dict(title=item["document_title"], sha256=item["text_sha256"],
                     provider=(item.get("external_source") or {}).get("provider"))
                for item in sources
            ], prompt_sha256=prepared.prompt_sha256))
        except ContentError as error:
            if error.code != "content_no_sources":
                raise HTTPException(*ERRORS.get(error.code, (422, "Revisa el caso."))) from None
            cases.append(dict(scope=scope, status="no_sources", sources=[]))
    return cases


@router.get("/providers", response_model=ProvidersStatusResponse)
def providers(
    user: Owner,
    db: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    from app.modulos.proveedores_ia.servicios.llm_pool import (
        PROVIDER_MODEL_OPTIONS,
        resolve_llm_slots,
    )

    slots = resolve_llm_slots(settings)
    usage = GenerationClaimRepository(db).slot_usage(slots)
    slot_usage = usage["slots"]
    enabled_slots = [slot for slot in slots if slot.enabled]
    total_limit = sum(slot.daily_limit for slot in enabled_slots)
    total_used = sum(slot_usage[slot.alias]["used"] for slot in enabled_slots)
    items = [
        ProviderSlotInfo(
            alias=slot.alias,
            label=slot.label,
            provider=slot.provider,
            model=slot.model,
            available_models=list(
                dict.fromkeys([slot.model, *PROVIDER_MODEL_OPTIONS.get(slot.provider, ())])
            ),
            enabled=slot.enabled,
            reason=slot.reason,
            daily_limit=slot.daily_limit,
            used=slot_usage[slot.alias]["used"],
            remaining=slot_usage[slot.alias]["remaining"],
            cooldown_active=slot_usage[slot.alias]["recent"],
            busy=slot_usage[slot.alias]["busy"],
        )
        for slot in slots
    ]
    return ProvidersStatusResponse(
        enabled=generation_enabled(settings),
        total_daily_limit=total_limit,
        total_used=total_used,
        total_remaining=sum(slot_usage[slot.alias]["remaining"] for slot in enabled_slots),
        resets_at=usage["resets_at"],
        slots=items,
    )


@router.get("/quota", response_model=GenerationQuota)
def quota(
    user: Owner,
    db: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    from app.modulos.proveedores_ia.servicios.llm_pool import resolve_llm_slots

    enabled_slots = [slot for slot in resolve_llm_slots(settings) if slot.enabled]
    repo = GenerationClaimRepository(db)
    if len(enabled_slots) > 1:
        usage = repo.slot_usage(enabled_slots)
        daily_limit = sum(slot.daily_limit for slot in enabled_slots)
        used = sum(usage["slots"][slot.alias]["used"] for slot in enabled_slots)
        remaining = sum(usage["slots"][slot.alias]["remaining"] for slot in enabled_slots)
        resets_at = usage["resets_at"]
    else:
        used, resets_at = repo.daily_usage()
        daily_limit = (
            enabled_slots[0].daily_limit if enabled_slots else settings.llm_daily_request_limit
        )
        remaining = max(0, daily_limit - used)
    return GenerationQuota(
        enabled=generation_enabled(settings),
        daily_limit=daily_limit,
        used=used,
        remaining=remaining,
        resets_at=resets_at,
        max_output_tokens=settings.llm_max_output_tokens,
        timeout_seconds=settings.llm_timeout_seconds,
    )


def get_history_service(db: Annotated[Session, Depends(get_session)]):
    return HistoryService(HistoryRepository(db))


@router.get("/history", response_model=HistoryPage)
def history(
    user: Owner,
    service: Annotated[HistoryService, Depends(get_history_service)],
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
):
    return service.page(user.id, offset, limit)


@router.get("/history/{identifier}", response_model=HistoryDetail)
def history_detail(
    identifier: UUID,
    user: Owner,
    service: Annotated[HistoryService, Depends(get_history_service)],
):
    return service.detail(identifier, user.id)


def get_preparation_service(
    db: Annotated[Session, Depends(get_session)],
    search: Annotated[SearchService, Depends(get_search_service)],
):
    return PreparationService(
        PrepareContentService(search, EducationalPromptBuilder()),
        GenerationRepository(db),
        get_settings().llm_max_input_chars,
        adaptation=AdaptationService(ProfileRepository(db)),
    )


@router.post(
    "/prepare",
    response_model=PreparationResponse,
    status_code=201,
    dependencies=[Depends(require_client_header)],
)
def prepare(
    request: PreparationRequest,
    user: Owner,
    service: Annotated[PreparationService, Depends(get_preparation_service)],
):
    return service.prepare(request, user.id)


def get_generation_service(db: Annotated[Session, Depends(get_session)]):
    return GeneratePreparationService(
        GenerationClaimRepository(db),
        GenerationTraceService(GenerationRepository(db), ResourceValidationService()),
        get_settings(),
    )


@router.post(
    "/{identifier}/generate",
    response_model=GenerationResponse,
    dependencies=[Depends(require_client_header)],
)
def generate(
    identifier: UUID,
    user: Owner,
    service: Annotated[GeneratePreparationService, Depends(get_generation_service)],
    command: GenerationCommand = GenerationCommand(),
):
    if command.provider_slot is None and command.preferred_model is None:
        return service.generate(identifier, user.id)
    return service.generate(
        identifier,
        user.id,
        provider_slot=command.provider_slot,
        preferred_model=command.preferred_model,
    )
