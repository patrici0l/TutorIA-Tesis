"""Catálogo de paralelos para cuentas sintéticas locales."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.base_datos.session import get_session
from app.modulos.autenticacion.router import simulation_students
from app.modulos.usuarios.models import User
from app.nucleo.dependencias.auth import get_current_user, require_client_header

router = APIRouter(prefix="/groups", dependencies=[Depends(require_client_header)])
Teacher = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_session)]


class Group(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,19}$")
    course: str = Field(min_length=1, max_length=160)


class Membership(BaseModel):
    email: EmailStr
    active: bool


def enroll(db, identifier, email):
    db.execute(
        text("""
        INSERT INTO matriculas_sinteticas(group_id,email) VALUES (:id,:email)
        ON CONFLICT DO NOTHING
    """),
        {"id": identifier, "email": email.lower()},
    )


def initialize(db, user, roster):
    for code in ("G3", "G24"):
        identifier = db.scalar(
            text("""
            INSERT INTO paralelos(id,teacher_id,code,course,legacy)
            VALUES (:id,:owner,:code,'Cálculo Diferencial',:code)
            ON CONFLICT (teacher_id,legacy) DO NOTHING RETURNING id
        """),
            {"id": uuid4(), "owner": user.id, "code": code},
        )
        if identifier:
            for row in roster:
                if row["group"] == code:
                    enroll(db, identifier, row["email"])


def owned(db, user, identifier):
    group = db.execute(
        text("""
        SELECT * FROM paralelos WHERE teacher_id=:owner
        AND (id::text=:key OR legacy=:key) AND archived_at IS NULL FOR UPDATE
    """),
        {"owner": user.id, "key": str(identifier)},
    ).first()
    if not group:
        raise HTTPException(404, "El paralelo ya no está disponible.")
    return group


def members(db, identifier):
    return list(
        db.scalars(
            text("""
        SELECT email FROM matriculas_sinteticas
        WHERE group_id=:id AND left_at IS NULL ORDER BY email
    """),
            {"id": identifier},
        )
    )


@router.post("/catalog")
def catalog(user: Teacher, db: Database):
    roster = simulation_students(user)
    initialize(db, user, roster)
    groups = (
        db.execute(
            text("""
        SELECT p.id, p.code, p.course, p.legacy,
            coalesce(array_agg(m.email ORDER BY m.email) FILTER (WHERE m.email IS NOT NULL),
                     ARRAY[]::varchar[]) AS emails
        FROM paralelos p LEFT JOIN matriculas_sinteticas m
            ON m.group_id=p.id AND m.left_at IS NULL
        WHERE p.teacher_id=:owner AND p.archived_at IS NULL
        GROUP BY p.id ORDER BY p.legacy NULLS LAST,p.course,p.code
    """),
            {"owner": user.id},
        )
        .mappings()
        .all()
    )
    db.commit()
    return {"groups": [dict(row) for row in groups], "students": roster}


@router.post("")
@router.put("/{identifier}")
def save(body: Group, user: Teacher, db: Database, identifier: UUID | None = None):
    roster = simulation_students(user)
    initialize(db, user, roster)
    params = {
        "id": identifier or uuid4(),
        "owner": user.id,
        "code": body.code.upper(),
        "course": " ".join(body.course.split()),
    }
    try:
        if identifier:
            owned(db, user, identifier)
            db.execute(text("UPDATE paralelos SET code=:code,course=:course WHERE id=:id"), params)
        else:
            db.execute(
                text("""
                INSERT INTO paralelos(id,teacher_id,code,course) VALUES (:id,:owner,:code,:course)
            """),
                params,
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ya existe ese código en la asignatura.") from None
    return {"id": params["id"]}


@router.post("/{identifier}/membership")
def membership(identifier: UUID, body: Membership, user: Teacher, db: Database):
    roster = simulation_students(user)
    owned(db, user, identifier)
    email = body.email.lower()
    if body.active:
        if email not in {r["email"].lower() for r in roster}:
            raise HTTPException(422, "Selecciona una cuenta sintética disponible.")
        enroll(db, identifier, email)
    else:
        db.execute(
            text("""
            UPDATE matriculas_sinteticas SET left_at=now()
            WHERE group_id=:id AND email=:email AND left_at IS NULL
        """),
            {"id": identifier, "email": email},
        )
    db.commit()
    return {"active": body.active}


@router.post("/{identifier}/archive")
def archive(identifier: UUID, user: Teacher, db: Database):
    simulation_students(user)
    owned(db, user, identifier)
    db.execute(text("UPDATE paralelos SET archived_at=now() WHERE id=:id"), {"id": identifier})
    db.commit()
    return {"archived": True}
