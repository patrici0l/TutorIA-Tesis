# Expone asignación y consulta de actividades según el rol de la sesión.
from typing import Annotated, Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.base_datos.session import get_session
from app.modulos.actividades import paralelos
from app.modulos.actividades.repository import AssignmentRepository
from app.modulos.actividades.schemas import (
    ActivityEdit,
    ActivitySubmissionDraft,
    ActivitySubmissionResult,
    AssignmentDetail,
    AssignmentPage,
    AssignmentResult,
    AssignmentStatusChange,
    AssignmentSubmission,
    BatchStatusChange,
    DeliveryConfirmation,
    RecipientSelection,
)
from app.modulos.actividades.service import AssignmentService
from app.modulos.autenticacion.router import simulation_students
from app.modulos.usuarios.models import User
from app.nucleo.dependencias.auth import get_current_user, require_client_header

router = APIRouter(prefix="/practice/assignments", tags=["practice"])


router.include_router(paralelos.router)


def get_assignment_service(db: Annotated[Session, Depends(get_session)]):
    return AssignmentService(AssignmentRepository(db))


CurrentUser = Annotated[User, Depends(get_current_user)]
Service = Annotated[AssignmentService, Depends(get_assignment_service)]


@router.post("", response_model=AssignmentResult, dependencies=[Depends(require_client_header)])
def create(submission: AssignmentSubmission, user: CurrentUser, service: Service):
    if submission.target_group not in (None, "G3", "G24"):
        raise HTTPException(422, "Usa el envío por paralelo.")
    return service.create(user, submission)


@router.get("", response_model=AssignmentPage)
def page(
    user: CurrentUser,
    service: Service,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
    pending: bool = False,
    search: Annotated[str, Query(max_length=254)] = "",
    state: Literal["open", "closed", "cancelled"] | None = None,
    kind: Literal["resource", "practice"] | None = None,
    archived: bool = False,
):
    options = {}
    if search or state or kind or archived:
        options = dict(search=search, state=state, kind=kind, archived=archived)
    return service.page(user, offset, limit, pending=pending, **options)


@router.put("/{identifier}/edit", dependencies=[Depends(require_client_header)])
def edit(identifier: UUID, body: ActivityEdit, user: CurrentUser, service: Service):
    return service.manage(user, identifier, edit=body)


@router.post("/{identifier}/archive", dependencies=[Depends(require_client_header)])
def archive(identifier: UUID, archived: bool, user: CurrentUser, service: Service):
    return service.manage(user, identifier, archived=archived)


def resolve_recipients(selection, user, service):
    if user.rol not in ("teacher", "admin"):
        raise HTTPException(403, "Solo un docente puede revisar una entrega.")
    if selection.group:
        roster = simulation_students(user)
        db = service.repository.db
        paralelos.initialize(db, user, roster)
        group = paralelos.owned(db, user, selection.group)
        available = {row["email"].lower() for row in roster}
        emails = paralelos.members(db, group.id)
        if selection.email:
            emails = [email for email in emails if email == selection.email.lower()]
        if not available.issuperset(emails):
            raise HTTPException(409, "Revisa las cuentas del paralelo.")
    else:
        emails = [selection.email] if selection.email else []
    if not emails:
        raise HTTPException(422, "Selecciona un destinatario disponible.")
    recipients = []
    for email in emails:
        student = service.repository.student(email)
        if student is None:
            raise HTTPException(
                422, f"La cuenta {email} debe estar activa y haber iniciado sesión."
            )
        recipients.append(
            dict(
                id=student.id,
                email=student.institutional_email,
                name=f"{student.nombre} {student.apellido}".strip(),
            )
        )
    return recipients


@router.post("/recipients", dependencies=[Depends(require_client_header)])
def preview(selection: RecipientSelection, user: CurrentUser, service: Service):
    return resolve_recipients(selection, user, service)


@router.post("/deliver", dependencies=[Depends(require_client_header)])
def deliver(body: DeliveryConfirmation, user: CurrentUser, service: Service):
    if body.activity.resource_id and user.rol in ("teacher", "admin"):
        resource = service.repository.resource(user.id, body.activity.resource_id)
        if not resource or not service.repository.reusable(resource):
            raise HTTPException(409, "El recurso o sus fuentes ya no están disponibles.")
    recipients = resolve_recipients(body.selection, user, service)
    if [person["id"] for person in recipients] != body.recipient_ids:
        raise HTTPException(409, "Los destinatarios cambiaron. Revisa la entrega de nuevo.")
    group_code = None
    if body.selection.group:
        group = paralelos.owned(service.repository.db, user, body.selection.group)
        group_code = group.code
        course = "Cálculo Diferencial"
        if body.activity.resource_id:
            resource = service.repository.resource(user.id, body.activity.resource_id)
            if not resource:
                raise HTTPException(404, "Revisa el recurso seleccionado.")
            course = resource.request_snapshot.get("course") or ""
        if course.strip().casefold() != group.course.casefold():
            raise HTTPException(409, "La asignatura del recurso debe coincidir con el paralelo.")
    batch_id = body.activity.id
    for person in recipients:
        submission = AssignmentSubmission(
            **{
                **body.activity.model_dump(),
                "id": uuid5(body.activity.id, str(person["id"])),
                "student_email": person["email"],
                "batch_id": batch_id,
                "target_group": group_code,
            }
        )
        service.create(user, submission, commit=False)
    service.repository.db.commit()
    return {"count": len(recipients)}


@router.post("/batch/{batch_id}/status", dependencies=[Depends(require_client_header)])
def change_batch_status(
    batch_id: UUID,
    change: BatchStatusChange,
    user: CurrentUser,
    service: Service,
):
    return service.change_batch_status(user, batch_id, change)


@router.get("/{identifier}", response_model=AssignmentDetail)
def detail(identifier: UUID, user: CurrentUser, service: Service):
    return service.detail(user, identifier)


@router.post(
    "/{identifier}/submit",
    response_model=ActivitySubmissionResult,
    dependencies=[Depends(require_client_header)],
)
def submit_activity(
    identifier: UUID,
    submission: ActivitySubmissionDraft,
    user: CurrentUser,
    service: Service,
):
    return service.submit_activity(user, identifier, submission)


@router.post(
    "/{identifier}/status",
    response_model=AssignmentResult,
    dependencies=[Depends(require_client_header)],
)
def change_status(
    identifier: UUID,
    change: AssignmentStatusChange,
    user: CurrentUser,
    service: Service,
):
    return service.change_status(user, identifier, change)
