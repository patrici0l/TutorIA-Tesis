# Reserva el cupo global en PostgreSQL antes de permitir una llamada externa.
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.modulos.contenidos.access_models import LearningAccess
from app.modulos.contenidos.cost_schemas import CostBasis
from app.modulos.contenidos.execution_schemas import ExecutionConfiguration
from app.modulos.contenidos.models import ContentGeneration
from app.modulos.documentos.models import Document
from app.modulos.proveedores_ia.schemas import GenerationRequest, GenerationTarget
from app.modulos.rag.models import DocumentChunk
from app.modulos.rag.repositorios.search_repository import SearchRepository
from app.modulos.usuarios.models import User


class GenerationClaimRepository:
    def __init__(self, db: Session):
        self.db = db

    def slot_usage(self, slots):
        """Calcula el consumo diario y la disponibilidad reciente por cuenta/clave."""
        now = self.db.scalar(select(func.clock_timestamp())).astimezone(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        rows = self.db.execute(
            select(
                ContentGeneration.key_alias,
                ContentGeneration.provider,
                ContentGeneration.generation_started_at,
                ContentGeneration.status,
            ).where(ContentGeneration.generation_started_at >= day_start)
        ).all()
        busy_rows = self.db.execute(
            select(ContentGeneration.key_alias, ContentGeneration.provider).where(
                ContentGeneration.status == "generating"
            )
        ).all()
        first_by_provider: dict[str, str] = {}
        for slot in slots:
            first_by_provider.setdefault(slot.provider, slot.alias)
        fallback_alias = slots[0].alias if slots else None

        counts = {slot.alias: 0 for slot in slots}
        recent = {slot.alias: False for slot in slots}
        busy = {slot.alias: False for slot in slots}

        def _owner_alias(key_alias: str | None, provider: str | None) -> str | None:
            if key_alias and key_alias in counts:
                return key_alias
            if key_alias is None:
                return first_by_provider.get(provider or "", fallback_alias)
            return None

        for key_alias, provider, started_at, _status in rows:
            target_alias = _owner_alias(key_alias, provider)
            if target_alias is None:
                continue
            counts[target_alias] += 1
            if started_at is not None:
                started_utc = (
                    started_at.astimezone(UTC)
                    if started_at.tzinfo
                    else started_at.replace(tzinfo=UTC)
                )
                if started_utc > now - timedelta(seconds=60):
                    recent[target_alias] = True

        for key_alias, provider in busy_rows:
            target_alias = _owner_alias(key_alias, provider)
            if target_alias is not None:
                busy[target_alias] = True

        return {
            "now": now,
            "resets_at": day_start + timedelta(days=1),
            "slots": {
                slot.alias: {
                    "used": counts[slot.alias],
                    "remaining": max(0, slot.daily_limit - counts[slot.alias]),
                    "recent": recent[slot.alias],
                    "busy": busy[slot.alias],
                }
                for slot in slots
            },
        }

    def daily_usage(self):
        now = self.db.scalar(select(func.clock_timestamp())).astimezone(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        used = self.db.scalar(
            select(func.count())
            .select_from(ContentGeneration)
            .where(ContentGeneration.generation_started_at >= day_start)
        )
        return used, day_start + timedelta(days=1)

    def claim(
        self,
        identifier: UUID,
        owner: UUID,
        target: GenerationTarget,
        daily_limit: int,
        cost_basis: CostBasis | None = None,
        execution_configuration: ExecutionConfiguration | None = None,
        *,
        key_alias: str | None = None,
        slot_only: bool = False,
        include_legacy_unaliased: bool = False,
    ):
        try:
            # Serializa reservas de todos los docentes para respetar el cupo compartido.
            self.db.execute(text("SELECT pg_advisory_xact_lock(739117)"))
            now = self.db.scalar(select(func.clock_timestamp())).astimezone(UTC)
            self.db.execute(
                update(ContentGeneration)
                .where(
                    ContentGeneration.status == "generating",
                    ContentGeneration.generation_started_at < now - timedelta(seconds=90),
                )
                .values(status="failed", error_code="generation_interrupted", completed_at=now)
            )
            record = self.db.scalar(
                select(ContentGeneration).where(
                    ContentGeneration.id == identifier,
                    ContentGeneration.owner_id == owner,
                )
            )
            if record is None:
                raise HTTPException(404, "Preparación no disponible.")
            if record.status != "prepared":
                raise HTTPException(
                    409, "Esta preparación ya fue enviada. Prepara un nuevo recurso para continuar."
                )
            snapshots = record.sources_snapshot
            courses = {source.get("course") for source in snapshots}
            if len(courses) != 1 or None in courses:
                raise HTTPException(422, "Vuelve a preparar el recurso indicando su asignatura.")
            course = next(iter(courses))
            corpus_owner = owner
            if record.learning_access_id is not None:
                access = self.db.scalar(
                    select(LearningAccess)
                    .where(
                        LearningAccess.id == record.learning_access_id,
                        LearningAccess.student_id == owner,
                        LearningAccess.course == course,
                        LearningAccess.revoked_at.is_(None),
                    )
                    .with_for_update()
                )
                teacher = self.db.get(User, access.teacher_id) if access else None
                if teacher is None or not teacher.activo or teacher.rol not in {"teacher", "admin"}:
                    raise HTTPException(403, "Tu acceso a esta asignatura ya no está disponible.")
                corpus_owner = access.teacher_id
            sources = {UUID(source["document_id"]) for source in snapshots}
            available = set(
                self.db.scalars(
                    select(Document.id)
                    .join(DocumentChunk)
                    .where(
                        Document.id.in_(sources),
                        *SearchRepository.eligibility(corpus_owner, course),
                    )
                )
            )
            if not sources or sources != available:
                raise HTTPException(422, "Las fuentes cambiaron. Vuelve a preparar el recurso.")
            # Una preparación antigua no autoriza enviar texto retirado o reprocesado.
            for source in snapshots:
                current = self.db.execute(
                    select(Document, DocumentChunk)
                    .join(DocumentChunk)
                    .where(
                        Document.id == UUID(source["document_id"]),
                        DocumentChunk.id == UUID(source["id"]),
                        *SearchRepository.eligibility(corpus_owner, course),
                    )
                ).first()
                if current is None or (
                    current[0].sha256 != source["document_sha256"]
                    or not source.get("published_at")
                    or current[0].published_at != datetime.fromisoformat(source["published_at"])
                    or current[0].processing_version != source["processing_version"]
                    or current[1].source_sha256 != source["source_sha256"]
                    or current[1].text != source["text"]
                ):
                    raise HTTPException(422, "Las fuentes cambiaron. Vuelve a preparar el recurso.")
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if slot_only and key_alias is not None:
                today_rows = self.db.execute(
                    select(
                        ContentGeneration.key_alias,
                        ContentGeneration.provider,
                        ContentGeneration.generation_started_at,
                    ).where(ContentGeneration.generation_started_at >= day_start)
                ).all()
                busy_rows = self.db.execute(
                    select(ContentGeneration.key_alias, ContentGeneration.provider).where(
                        ContentGeneration.status == "generating"
                    )
                ).all()

                def _matches(row_alias: str | None, row_provider: str | None) -> bool:
                    if row_alias == key_alias:
                        return True
                    if include_legacy_unaliased and row_alias is None:
                        return row_provider in (target.provider, None)
                    return False

                count = sum(1 for r_alias, r_prov, _ in today_rows if _matches(r_alias, r_prov))
                recent = sum(
                    1
                    for r_alias, r_prov, started_at in today_rows
                    if _matches(r_alias, r_prov)
                    and started_at is not None
                    and (
                        started_at.astimezone(UTC)
                        if started_at.tzinfo
                        else started_at.replace(tzinfo=UTC)
                    )
                    > now - timedelta(seconds=60)
                )
                busy = sum(1 for r_alias, r_prov in busy_rows if _matches(r_alias, r_prov))
            else:
                count = self.db.scalar(
                    select(func.count())
                    .select_from(ContentGeneration)
                    .where(
                        ContentGeneration.generation_started_at >= day_start,
                    )
                )
                recent = self.db.scalar(
                    select(func.count())
                    .select_from(ContentGeneration)
                    .where(
                        ContentGeneration.generation_started_at > now - timedelta(seconds=60),
                    )
                )
                busy = self.db.scalar(
                    select(func.count())
                    .select_from(ContentGeneration)
                    .where(
                        ContentGeneration.status == "generating",
                    )
                )
            if count >= daily_limit:
                raise HTTPException(
                    429, "Se alcanzó el límite diario de generación. Continúa mañana."
                )
            if recent or busy:
                raise HTTPException(
                    429,
                    "Espera un minuto antes de generar otro recurso.",
                    headers={"Retry-After": "60"},
                )
            payload = GenerationRequest(instructions=record.instructions, prompt=record.prompt)
            record.status = "generating"
            record.generation_started_at = now
            record.provider = target.provider
            record.requested_model = target.requested_model
            record.key_alias = key_alias
            record.cost_basis = cost_basis.model_dump(mode="json") if cost_basis else None
            record.execution_configuration = (
                execution_configuration.model_dump(mode="json") if execution_configuration else None
            )
            # Confirma la reserva antes de salir a red; un fallo posterior también consume cupo.
            self.db.commit()
            return payload
        except Exception:
            self.db.rollback()
            raise
