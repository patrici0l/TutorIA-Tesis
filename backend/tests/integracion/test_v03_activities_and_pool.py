from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.base_datos.session import get_session
from app.configuracion.settings import Settings
from app.main import create_app
from app.modulos.actividades.models import PracticeAssignment
from app.modulos.contenidos.models import ContentGeneration
from app.modulos.contenidos.repositorios.generation_claim_repository import (
    GenerationClaimRepository,
)
from app.modulos.contenidos.servicios.generation_trace_service import GenerationTraceService
from app.modulos.contenidos.servicios.resource_validation_service import ResourceValidationService
from app.modulos.proveedores_ia.servicios.llm_pool import resolve_llm_slots
from app.modulos.rag.prompts.educational_prompt import EducationalPromptBuilder
from app.modulos.usuarios.models import User
from app.nucleo.dependencias.auth import get_current_user
from tests.fixtures.content_reference import request, resource, retrieval
from tests.integracion.test_content_trace_database import (
    pytestmark as pytestmark,
)
from tests.integracion.test_content_trace_database import (
    response,
)
from tests.integracion.test_content_trace_database import (
    trace_database as trace_database,
)


def _make_student(db, email: str) -> User:
    student = User(
        institutional_email=email,
        nombre="Estudiante",
        apellido="Prueba",
        rol="student",
        activo=True,
        last_login=datetime.now(UTC),
    )
    db.add(student)
    db.flush()
    return student


def test_resource_submissions_limits_and_pending_visibility(trace_database):
    db, repository, owners = trace_database
    teacher, other_teacher = (db.get(User, owner) for owner in owners)
    student = _make_student(db, f"v03-{uuid4().hex}@example.org")

    trace = GenerationTraceService(repository, ResourceValidationService())
    quiz_id = repository.prepare(
        teacher.id,
        EducationalPromptBuilder().build(request("QUIZ"), retrieval()),
    )
    trace.finish(quiz_id, teacher.id, response("QUIZ", resource("QUIZ")))

    ex_id = repository.prepare(
        teacher.id,
        EducationalPromptBuilder().build(request("EXERCISE"), retrieval()),
    )
    trace.finish(ex_id, teacher.id, response("EXERCISE", resource("EXERCISE")))
    db.commit()

    current = teacher
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: current
    app.dependency_overrides[get_session] = lambda: db
    headers = {"X-Prototipo-Client": "web"}

    with TestClient(app) as client:
        practice_assign_id = str(uuid4())
        quiz_assign_id = str(uuid4())
        ex_assign_id = str(uuid4())

        for payload in (
            {
                "id": practice_assign_id,
                "student_email": student.institutional_email,
                "version": "derivadas-v1",
                "title": "Práctica con límite 1",
                "max_attempts": 1,
            },
            {
                "id": quiz_assign_id,
                "student_email": student.institutional_email,
                "version": "resource-v1",
                "resource_id": str(quiz_id),
                "title": "Quiz IA con límite 2",
                "max_attempts": 2,
            },
            {
                "id": ex_assign_id,
                "student_email": student.institutional_email,
                "version": "resource-v1",
                "resource_id": str(ex_id),
                "title": "Ejercicio escrito",
            },
        ):
            created = client.post("/api/v1/practice/assignments", json=payload, headers=headers)
            assert created.status_code == 200, created.text

        unavailable = client.post(
            "/api/v1/practice/assignments/deliver",
            headers=headers,
            json={
                "selection": {"email": student.institutional_email},
                "recipient_ids": [str(student.id)],
                "activity": {
                    "id": str(uuid4()),
                    "title": "Copia",
                    "version": "resource-v1",
                    "resource_id": str(ex_id),
                },
            },
        )
        assert unavailable.status_code == 409
        assert "fuentes" in unavailable.json()["detail"]

        current = student
        exercise = db.get(PracticeAssignment, UUID(ex_assign_id))
        exercise.due_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        late = client.post(
            f"/api/v1/practice/assignments/{ex_assign_id}/submit",
            headers=headers,
            json={"id": str(uuid4()), "response_text": "Entrega fuera de plazo"},
        )
        assert late.status_code == 409 and "plazo" in late.json()["detail"]
        exercise.due_at = None
        db.commit()
        pending_before = client.get("/api/v1/practice/assignments?pending=true&limit=20")
        assert pending_before.status_code == 200
        pending_ids = {item["id"] for item in pending_before.json()["items"]}
        assert {practice_assign_id, quiz_assign_id, ex_assign_id} <= pending_ids

        # Práctica fija respeta max_attempts=1 e idempotencia.
        first_practice_id = str(uuid4())
        attempt_payload = {
            "id": first_practice_id,
            "version": "derivadas-v1",
            "answers": [0, 2, 3],
            "assignment_id": practice_assign_id,
        }
        assert (
            client.post(
                "/api/v1/practice/attempts", json=attempt_payload, headers=headers
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/practice/attempts", json=attempt_payload, headers=headers
            ).status_code
            == 200
        )
        second_practice = client.post(
            "/api/v1/practice/attempts",
            json={**attempt_payload, "id": str(uuid4())},
            headers=headers,
        )
        assert second_practice.status_code == 409

        # Quiz IA califica en servidor y exige límite 2.
        q_sub_one = {"id": str(uuid4()), "answers": [0, 0, 1]}
        res_one = client.post(
            f"/api/v1/practice/assignments/{quiz_assign_id}/submit",
            json=q_sub_one,
            headers=headers,
        )
        assert res_one.status_code == 200, res_one.text
        assert res_one.json()["score"] == 2
        assert res_one.json()["max_score"] == 3

        res_two = client.post(
            f"/api/v1/practice/assignments/{quiz_assign_id}/submit",
            json={"id": str(uuid4()), "answers": [0, 0, 0]},
            headers=headers,
        )
        assert res_two.status_code == 200
        assert res_two.json()["score"] == 3

        res_three = client.post(
            f"/api/v1/practice/assignments/{quiz_assign_id}/submit",
            json={"id": str(uuid4()), "answers": [0, 0, 0]},
            headers=headers,
        )
        assert res_three.status_code == 409

        # Ejercicio escrito guarda respuesta textual.
        ex_sub = client.post(
            f"/api/v1/practice/assignments/{ex_assign_id}/submit",
            json={"id": str(uuid4()), "response_text": "Aplico f'(x)=3x^2 paso a paso."},
            headers=headers,
        )
        assert ex_sub.status_code == 200
        assert ex_sub.json()["completed"] is True

        # Ya no aparecen en pending=true después de entregar.
        pending_after = client.get("/api/v1/practice/assignments?pending=true&limit=20")
        assert not (
            {practice_assign_id, quiz_assign_id, ex_assign_id}
            & {item["id"] for item in pending_after.json()["items"]}
        )

        # Docente consulta entregas completas sin exponer "answers" en nivel raíz.
        current = teacher
        quiz_detail = client.get(f"/api/v1/practice/assignments/{quiz_assign_id}").json()
        assert "answers" not in quiz_detail
        assert quiz_detail["attempts"] == 2
        assert quiz_detail["best_score"] == 3
        assert len(quiz_detail["submissions"]) == 2

        ex_detail = client.get(f"/api/v1/practice/assignments/{ex_assign_id}").json()
        assert ex_detail["submissions"][0]["response_text"] == "Aplico f'(x)=3x^2 paso a paso."

        current = other_teacher
        assert client.get(f"/api/v1/practice/assignments/{ex_assign_id}").status_code == 404


def test_batch_delivery_and_batch_status_transitions(trace_database, monkeypatch):
    db, _, owners = trace_database
    teacher, other_teacher = (db.get(User, owner) for owner in owners)
    s1 = _make_student(db, f"batch1-{uuid4().hex}@example.org")
    s2 = _make_student(db, f"batch2-{uuid4().hex}@example.org")
    db.commit()

    monkeypatch.setattr(
        "app.modulos.actividades.router.simulation_students",
        lambda _user: [
            {"email": s1.institutional_email, "group": "G3", "nombre": "Uno", "apellido": "G3"},
            {"email": s2.institutional_email, "group": "G3", "nombre": "Dos", "apellido": "G3"},
        ],
    )

    current = teacher
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: current
    app.dependency_overrides[get_session] = lambda: db
    headers = {"X-Prototipo-Client": "web"}
    batch_id = str(uuid4())

    with TestClient(app) as client:
        deliver = client.post(
            "/api/v1/practice/assignments/deliver",
            json={
                "selection": {"group": "G3", "email": None},
                "recipient_ids": [str(s1.id), str(s2.id)]
                if s1.institutional_email < s2.institutional_email
                else [str(s2.id), str(s1.id)],
                "activity": {
                    "id": batch_id,
                    "version": "reglas-v1",
                    "title": "Taller grupal G3",
                    "instructions": "Máximo dos intentos.",
                    "max_attempts": 2,
                },
            },
            headers=headers,
        )
        assert deliver.status_code == 200, deliver.text
        assert deliver.json() == {"count": 2}

        items = client.get("/api/v1/practice/assignments?limit=20").json()["items"]
        batch_rows = [row for row in items if row["batch_id"] == batch_id]
        assert len(batch_rows) == 2
        assert all(row["target_group"] == "G3" and row["max_attempts"] == 2 for row in batch_rows)

        partial = client.get("/api/v1/practice/assignments?limit=1").json()
        assert len(partial["items"]) == 1
        assert partial["batches"][batch_id] == {
            "total": 2,
            "completed": 0,
            "attempts": 0,
            "average": None,
            "max_score": 3,
            "uniform_status": "open",
        }

        wrong_total = client.post(
            f"/api/v1/practice/assignments/batch/{batch_id}/status",
            json={"status": "closed", "expected_status": "open", "expected_total": 1},
            headers=headers,
        )
        assert wrong_total.status_code == 409
        close_res = client.post(
            f"/api/v1/practice/assignments/batch/{batch_id}/status",
            json={"status": "closed", "expected_status": "open"},
            headers=headers,
        )
        assert close_res.status_code == 200
        assert close_res.json() == {"batch_id": batch_id, "updated": 2, "status": "closed"}

        # Estado esperado desactualizado produce conflicto 409.
        stale = client.post(
            f"/api/v1/practice/assignments/batch/{batch_id}/status",
            json={"status": "cancelled", "expected_status": "open"},
            headers=headers,
        )
        assert stale.status_code == 409

        current = other_teacher
        assert (
            client.post(
                f"/api/v1/practice/assignments/batch/{batch_id}/status",
                json={"status": "open", "expected_status": "closed"},
                headers=headers,
            ).status_code
            == 404
        )


def test_claim_repository_slot_usage_isolates_key_aliases(trace_database):
    db, repository, owners = trace_database
    owner = owners[0]
    counter = GenerationClaimRepository(db)
    _, reset = counter.daily_usage()
    started = reset - timedelta(minutes=5)

    settings = Settings(
        _env_file=None,
        app_env="development",
        llm_enabled=True,
        llm_free_tier_confirmed=True,
        llm_default_provider="gemini",
        llm_model="gemini-2.5-flash",
        llm_daily_request_limit=5,
        gemini_api_key="AIzaSlotOne",
        gemini_api_keys="respaldo:AIzaSlotTwo",
    )
    slots = resolve_llm_slots(settings)
    assert [slot.alias for slot in slots] == ["gemini:1", "gemini:respaldo"]
    before = counter.slot_usage(slots)["slots"]

    # Fila histórica sin key_alias solo se atribuye al primer slot de ese proveedor.
    legacy_id = repository.prepare(owner, EducationalPromptBuilder().build(request(), retrieval()))
    legacy_row = db.get(ContentGeneration, legacy_id)
    legacy_row.status = "failed"
    legacy_row.provider = "gemini"
    legacy_row.error_code = "llm_incomplete"
    legacy_row.completed_at = started
    legacy_row.key_alias = None
    legacy_row.generation_started_at = started

    aliased_id = repository.prepare(owner, EducationalPromptBuilder().build(request(), retrieval()))
    aliased_row = db.get(ContentGeneration, aliased_id)
    aliased_row.status = "failed"
    aliased_row.provider = "gemini"
    aliased_row.error_code = "llm_incomplete"
    aliased_row.completed_at = started
    aliased_row.key_alias = "gemini:respaldo"
    aliased_row.generation_started_at = started
    db.commit()

    after = counter.slot_usage(slots)["slots"]
    assert after["gemini:1"]["used"] == before["gemini:1"]["used"] + 1
    assert after["gemini:respaldo"]["used"] == before["gemini:respaldo"]["used"] + 1


def test_management_search_and_deadline(trace_database):
    db, _, owners = trace_database
    teacher, other = (db.get(User, owner) for owner in owners)
    current = teacher
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: current
    app.dependency_overrides[get_session] = lambda: db
    base = "/api/v1/practice/assignments"
    headers = {"X-Prototipo-Client": "web"}
    batch = uuid4()
    students = [_make_student(db, f"test{i}-{uuid4().hex}@example.org") for i in range(7)]
    for student in students:
        db.add(
            PracticeAssignment(
                id=uuid4(),
                teacher_id=teacher.id,
                student_id=student.id,
                batch_id=batch,
                version="reglas-v1",
                title="Taller",
                target_group="G3",
                instructions="",
                status="open",
            )
        )
    db.commit()
    with TestClient(app, headers=headers) as client:
        last = client.get(base, params={"offset": 6}).json()["items"][0]
        result = client.get(
            base, params={"search": last["student_email"], "kind": "practice", "state": "open"}
        ).json()
        assert result["total"] == 1 and result["batches"][str(batch)]["total"] == 7
        path = base + "/" + last["id"]
        future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
        edit = dict(
            title="Nuevo",
            instructions="Resolver",
            due_at=future,
            expected_title="Taller",
            expected_instructions="",
            expected_due_at=None,
        )
        current = other
        assert client.put(path + "/edit", json=edit).status_code == 404
        current = teacher
        assert client.put(path + "/edit", json=edit).json() == {"updated": 7}
        assert client.put(path + "/edit", json=edit).status_code == 409
        assert client.post(path + "/archive?archived=true").status_code == 409
        current = next(s for s in students if s.institutional_email == last["student_email"])
        row = db.get(PracticeAssignment, UUID(last["id"]))
        row.due_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        assert client.get(path).json()["expired"]
        assert client.get(base + "?pending=true").json()["total"] == 0
        attempt = dict(
            id=str(uuid4()), assignment_id=last["id"], version="reglas-v1", answers=[1, 0, 2]
        )
        assert client.post("/api/v1/practice/attempts", json=attempt).status_code == 409
        row.due_at = datetime.fromisoformat(future)
        db.commit()
        assert client.post("/api/v1/practice/attempts", json=attempt).is_success
        current = teacher
        edit.update(
            expected_title="Nuevo",
            expected_instructions="Resolver",
            expected_due_at=future,
            title="Cambio",
        )
        assert client.put(path + "/edit", json=edit).status_code == 409
        edit.update(title="Nuevo", due_at=None)
        assert client.put(path + "/edit", json=edit).is_success
        assert client.post(
            base + f"/batch/{batch}/status", json={"expected_status": "open", "status": "closed"}
        ).is_success
        assert client.post(path + "/archive?archived=true").json() == {"updated": 7}
        assert client.get(base).json()["total"] == 0
        assert client.get(base + "?archived=true").json()["total"] == 7
        assert client.post(path + "/archive?archived=false").is_success
        assert client.get(path).json()["attempts"] == 1
