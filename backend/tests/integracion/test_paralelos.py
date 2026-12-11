import pytest
from fastapi import HTTPException

from app.modulos.actividades import paralelos as groups
from app.modulos.usuarios.models import User
from tests.integracion.test_content_trace_database import pytestmark as pytestmark
from tests.integracion.test_content_trace_database import trace_database as trace_database


def test_private_roster_and_history(trace_database, monkeypatch):
    db, _, owners = trace_database
    first, second = [db.get(User, key) for key in owners]
    email = "student@example.org"
    monkeypatch.setattr(
        groups, "simulation_students", lambda user: [{"email": email, "group": "G3"}]
    )
    body = groups.Group(code="A1", course="Cálculo")
    key = groups.save(body, first, db)["id"]
    assert groups.save(body, second, db)["id"] != key
    with pytest.raises(HTTPException) as denied:
        groups.archive(key, second, db)
    assert denied.value.status_code == 404
    with pytest.raises(HTTPException) as duplicate:
        groups.save(body, first, db)
    assert duplicate.value.status_code == 409
    groups.save(groups.Group(code="A1", course="Estadística"), first, db)
    for _ in range(2):
        groups.membership(key, groups.Membership(email=email, active=True), first, db)
    assert groups.members(db, key) == [email]
    original = groups.owned(db, first, "G3")
    groups.membership(original.id, groups.Membership(email=email, active=False), first, db)
    groups.catalog(first, db)
    assert groups.members(db, original.id) == []
    groups.archive(key, first, db)
    assert key not in [row["id"] for row in groups.catalog(first, db)["groups"]]
