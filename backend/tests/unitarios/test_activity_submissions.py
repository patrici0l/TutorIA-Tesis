from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_documents import HEADERS
from test_documents import document_app as document_app

from app.modulos.actividades.router import get_assignment_service
from app.modulos.actividades.schemas import ActivitySubmissionDraft, BatchStatusChange
from app.modulos.actividades.service import AssignmentService
from app.modulos.practica.schemas import PracticeSubmission
from app.modulos.practica.service import PracticeService


def test_practice_max_attempts_enforcement_and_idempotency():
    repo = Mock()
    owner = uuid4()
    assignment_id = uuid4()
    attempt_one = uuid4()
    attempt_two = uuid4()

    repo.assignment.return_value = SimpleNamespace(
        id=assignment_id,
        version="derivadas-v1",
        status="open",
        max_attempts=1,
    )
    stored_attempt = SimpleNamespace(
        id=attempt_one,
        version="derivadas-v1",
        answers=[0, 2, 3],
        score=3,
        created_at=datetime.now(UTC),
        assignment_id=assignment_id,
    )

    # Segundo reenvío del mismo intento sigue funcionando aunque ya alcanzó 1/1.
    repo.attempt.return_value = stored_attempt
    service = PracticeService(repo)
    first_sub = PracticeSubmission(
        id=attempt_one, version="derivadas-v1", answers=[0, 2, 3], assignment_id=assignment_id
    )
    assert service.save(owner, first_sub) is stored_attempt

    # Nuevo UUID de intento falla con 409 cuando ya se consumió max_attempts=1.
    repo.attempt.return_value = None
    repo.assignment_attempts_count.return_value = 1
    second_sub = PracticeSubmission(
        id=attempt_two, version="derivadas-v1", answers=[0, 2, 3], assignment_id=assignment_id
    )
    with pytest.raises(HTTPException) as err:
        service.save(owner, second_sub)
    assert err.value.status_code == 409
    assert "límite de 1 intentos" in err.value.detail


def _quiz_resource():
    return {
        "resource_type": "QUIZ",
        "title": "Quiz rápido",
        "questions": [
            {
                "statement": {"text": "Derivada de x^2", "citations": ["S1"]},
                "options": ["2x", "x", "2", "0"],
                "correct_option": 0,
                "explanation": {"text": "Regla de potencia", "citations": ["S1"]},
            },
            {
                "statement": {"text": "Derivada de 5", "citations": ["S1"]},
                "options": ["5", "1", "0", "5x"],
                "correct_option": 2,
                "explanation": {"text": "Constante", "citations": ["S1"]},
            },
        ],
    }


def test_submit_activity_scores_quiz_and_enforces_attempt_limit():
    repo = Mock()
    student = SimpleNamespace(id=uuid4(), rol="student")
    assignment_id = uuid4()
    resource_id = uuid4()
    repo.lock_student_assignment.return_value = SimpleNamespace(
        id=assignment_id,
        student_id=student.id,
        version="resource-v1",
        resource_id=resource_id,
        status="open",
        max_attempts=2,
    )
    repo.submission_by_id.return_value = None
    repo.submission_count.return_value = 1
    repo.db.get.return_value = SimpleNamespace(resource=_quiz_resource())

    def _capture_create(**kwargs):
        return SimpleNamespace(
            id=kwargs["submission_id"],
            assignment_id=kwargs["assignment_id"],
            resource_type=kwargs["resource_type"],
            answers=kwargs["answers"],
            response_text=kwargs["response_text"],
            completed=kwargs["completed"],
            score=kwargs["score"],
            max_score=kwargs["max_score"],
            created_at=datetime.now(UTC),
        )

    repo.create_submission.side_effect = _capture_create

    service = AssignmentService(repo)
    sub_id = uuid4()
    result = service.submit_activity(
        student,
        assignment_id,
        ActivitySubmissionDraft(id=sub_id, answers=[0, 1]),
    )
    assert result.score == 1
    assert result.max_score == 2
    assert result.completed is True

    # Límite alcanzado al intentar una tercera entrega.
    repo.submission_count.return_value = 2
    with pytest.raises(HTTPException) as limit_err:
        service.submit_activity(
            student,
            assignment_id,
            ActivitySubmissionDraft(id=uuid4(), answers=[0, 2]),
        )
    assert limit_err.value.status_code == 409


def test_submit_activity_validates_written_exercise_and_reading_material():
    repo = Mock()
    student = SimpleNamespace(id=uuid4(), rol="student")
    assignment_id = uuid4()
    repo.lock_student_assignment.return_value = SimpleNamespace(
        id=assignment_id,
        student_id=student.id,
        version="resource-v1",
        resource_id=uuid4(),
        status="open",
        max_attempts=None,
    )
    repo.submission_by_id.return_value = None
    repo.db.get.return_value = SimpleNamespace(
        resource={"resource_type": "EXERCISE", "title": "Ejercicio"}
    )
    service = AssignmentService(repo)

    with pytest.raises(HTTPException) as empty_err:
        service.submit_activity(student, assignment_id, ActivitySubmissionDraft(id=uuid4()))
    assert empty_err.value.status_code == 422

    repo.create_submission.side_effect = lambda **kw: SimpleNamespace(
        id=kw["submission_id"],
        assignment_id=kw["assignment_id"],
        resource_type=kw["resource_type"],
        answers=kw["answers"],
        response_text=kw["response_text"],
        completed=kw["completed"],
        score=kw["score"],
        max_score=kw["max_score"],
        created_at=datetime.now(UTC),
    )
    written = service.submit_activity(
        student,
        assignment_id,
        ActivitySubmissionDraft(id=uuid4(), response_text="f'(x) = 3x^2"),
    )
    assert written.response_text == "f'(x) = 3x^2"
    assert written.score is None

    # EXPLANATION admite marcar como completado sin texto obligatorio.
    repo.db.get.return_value = SimpleNamespace(
        resource={"resource_type": "EXPLANATION", "title": "Guía"}
    )
    reading = service.submit_activity(
        student, assignment_id, ActivitySubmissionDraft(id=uuid4())
    )
    assert reading.completed is True
    assert reading.resource_type == "EXPLANATION"


def test_batch_status_change_validates_role_and_concurrency(document_app):
    repo = Mock()
    teacher = SimpleNamespace(id=uuid4(), rol="teacher")
    student = SimpleNamespace(id=uuid4(), rol="student")
    batch_id = uuid4()
    repo.lock_batch.return_value = [
        SimpleNamespace(id=uuid4(), status="open"),
        SimpleNamespace(id=uuid4(), status="open"),
    ]
    service = AssignmentService(repo)

    with pytest.raises(HTTPException) as forbidden:
        service.change_batch_status(
            student, batch_id, BatchStatusChange(status="closed", expected_status="open")
        )
    assert forbidden.value.status_code == 403

    res = service.change_batch_status(
        teacher, batch_id, BatchStatusChange(status="closed", expected_status="open")
    )
    assert res == {"batch_id": str(batch_id), "updated": 2, "status": "closed"}

    repo.lock_batch.return_value = [SimpleNamespace(id=uuid4(), status="cancelled")]
    with pytest.raises(HTTPException) as conflict:
        service.change_batch_status(
            teacher, batch_id, BatchStatusChange(status="closed", expected_status="open")
        )
    assert conflict.value.status_code == 409

    # Prueba rápida del router HTTP sin token de cliente y autenticación.
    client, _, app, owner, _, _ = document_app
    mock_svc = Mock()
    mock_svc.submit_activity.return_value = SimpleNamespace(
        id=uuid4(),
        assignment_id=batch_id,
        resource_type="QUIZ",
        answers=[0, 2],
        response_text=None,
        completed=True,
        score=2,
        max_score=2,
        created_at=datetime.now(UTC),
    )
    app.dependency_overrides[get_assignment_service] = lambda: mock_svc
    owner.rol = "student"
    http_resp = client.post(
        f"/api/v1/practice/assignments/{batch_id}/submit",
        json={"id": str(uuid4()), "answers": [0, 2]},
        headers=HEADERS,
    )
    assert http_resp.status_code == 200
    assert http_resp.json()["score"] == 2
    app.dependency_overrides.clear()
