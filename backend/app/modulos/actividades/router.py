# Expone asignación y consulta de actividades según el rol de la sesión.
from typing import Annotated
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.base_datos.session import get_session
from app.modulos.actividades.repository import AssignmentRepository
from app.modulos.actividades.schemas import (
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


def get_assignment_service(db: Annotated[Session, Depends(get_session)]):
    return AssignmentService(AssignmentRepository(db))


CurrentUser = Annotated[User, Depends(get_current_user)]
Service = Annotated[AssignmentService, Depends(get_assignment_service)]


@router.post("", response_model=AssignmentResult, dependencies=[Depends(require_client_header)])
def create(submission: AssignmentSubmission, user: CurrentUser, service: Service):
    return service.create(user, submission)


@router.get("", response_model=AssignmentPage)
def page(
    user: CurrentUser,
    service: Service,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
    pending: bool = False,
):
    return service.page(user, offset, limit, pending=pending)


def resolve_recipients(selection, user, service):
    if user.rol not in ("teacher", "admin"):
        raise HTTPException(403, "Solo un docente puede revisar una entrega.")
    if selection.group:
        roster = simulation_students(user)
        emails = sorted(
            row["email"]
            for row in roster
            if row["group"] == selection.group
            and (not selection.email or row["email"].lower() == selection.email.lower())
        )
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
    recipients = resolve_recipients(body.selection, user, service)
    if [person["id"] for person in recipients] != body.recipient_ids:
        raise HTTPException(409, "Los destinatarios cambiaron. Revisa la entrega de nuevo.")
    batch_id = body.activity.id
    for person in recipients:
        submission = AssignmentSubmission(
            **{
                **body.activity.model_dump(),
                "id": uuid5(body.activity.id, str(person["id"])),
                "student_email": person["email"],
                "batch_id": batch_id,
                "target_group": body.selection.group,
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
