from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.models.base import Base


class PracticeAssignment(Base):
    __tablename__ = "asignaciones_practica"
    __table_args__ = (
        UniqueConstraint("id", "student_id", "version", name="uq_assignment_student_version"),
        CheckConstraint("status IN ('open', 'closed', 'cancelled')", name="ck_assignment_status"),
        CheckConstraint(
            "(version = 'resource-v1') = (resource_id IS NOT NULL)",
            name="ck_assignment_resource",
        ),
        CheckConstraint(
            "max_attempts IS NULL OR (max_attempts >= 1 AND max_attempts <= 50)",
            name="ck_assignment_max_attempts",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    teacher_id: Mapped[UUID] = mapped_column(ForeignKey("usuarios.id"), index=True)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("usuarios.id"), index=True)
    version: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[UUID | None] = mapped_column(ForeignKey("generaciones_contenido.id"))
    title: Mapped[str] = mapped_column(String(120))
    instructions: Mapped[str] = mapped_column(String(2000))
    max_attempts: Mapped[int | None] = mapped_column(Integer)
    batch_id: Mapped[UUID | None] = mapped_column(index=True)
    target_group: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(12), server_default="open")
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActivitySubmission(Base):
    __tablename__ = "entregas_actividades"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('QUIZ', 'EXERCISE', 'HINT', 'FEEDBACK', 'EXPLANATION', 'EXAMPLE')",
            name="ck_submission_resource_type",
        ),
        CheckConstraint("score IS NULL OR score >= 0", name="ck_submission_score"),
        CheckConstraint("max_score IS NULL OR max_score >= 0", name="ck_submission_max_score"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    assignment_id: Mapped[UUID] = mapped_column(ForeignKey("asignaciones_practica.id"), index=True)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("usuarios.id"), index=True)
    resource_type: Mapped[str] = mapped_column(String(20))
    answers: Mapped[list[int] | None] = mapped_column(JSONB)
    response_text: Mapped[str | None] = mapped_column(Text)
    completed: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    score: Mapped[int | None] = mapped_column(Integer)
    max_score: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
