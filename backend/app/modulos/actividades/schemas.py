from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.modulos.contenidos.preparation_schemas import PreparationSource
from app.modulos.contenidos.schemas import EducationalResource, ResourceType

AssignmentStatus = Literal["open", "closed", "cancelled"]


class AssignmentStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: AssignmentStatus
    expected_status: AssignmentStatus


class ActivityEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    instructions: str = Field(max_length=2000)
    due_at: AwareDatetime | None
    expected_due_at: AwareDatetime | None
    expected_title: str
    expected_instructions: str


class AssignmentDraft(BaseModel):
    due_at: AwareDatetime | None = None
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID
    version: Literal["derivadas-v1", "reglas-v1", "resource-v1"]
    resource_id: UUID | None = None
    title: str = Field(min_length=1, max_length=120)
    instructions: str = Field(default="", max_length=2000)
    max_attempts: int | None = Field(default=None, ge=1, le=50)

    @model_validator(mode="after")
    def resource_matches_version(self):
        if (self.version == "resource-v1") != (self.resource_id is not None):
            raise ValueError("Selecciona un recurso generado o un bloque de práctica.")
        return self


class AssignmentSubmission(AssignmentDraft):
    student_email: EmailStr
    batch_id: UUID | None = None
    target_group: str | None = Field(default=None, max_length=20)


class AssignmentAttemptView(BaseModel):
    id: UUID
    source: Literal["practice", "activity"]
    answers: list[int] | None = None
    response_text: str | None = None
    completed: bool = True
    score: int | None = None
    max_score: int | None = None
    created_at: datetime


class AssignmentResult(BaseModel):
    due_at: datetime | None = None
    archived_at: datetime | None = None
    expired: bool = False
    id: UUID
    version: str
    title: str
    instructions: str
    student_email: str
    student_name: str = ""
    created_at: datetime
    status: AssignmentStatus
    status_changed_at: datetime | None
    attempts: int
    max_attempts: int | None = None
    best_score: int | None
    max_score: int | None = None
    completed: bool = False
    last_submitted_at: datetime | None = None
    batch_id: UUID | None = None
    target_group: str | None = None
    resource_id: UUID | None = None
    resource_type: ResourceType | None = None


class AssignmentDetail(AssignmentResult):
    resource: EducationalResource | None = None
    sources: list[PreparationSource] = Field(default_factory=list)
    submissions: list[AssignmentAttemptView] = Field(default_factory=list)


class ActivitySubmissionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID
    answers: list[int] | None = Field(default=None, max_length=30)
    response_text: str | None = Field(default=None, max_length=4000)


class ActivitySubmissionResult(BaseModel):
    id: UUID
    assignment_id: UUID
    resource_type: ResourceType
    answers: list[int] | None = None
    response_text: str | None = None
    completed: bool
    score: int | None = None
    max_score: int | None = None
    created_at: datetime


class BatchStatusChange(BaseModel):
    expected_total: int | None = Field(default=None, ge=1)
    model_config = ConfigDict(extra="forbid")
    status: AssignmentStatus
    expected_status: AssignmentStatus


class BatchSummary(BaseModel):
    total: int
    completed: int
    attempts: int
    average: float | None
    max_score: int | None
    uniform_status: AssignmentStatus | None


class AssignmentPage(BaseModel):
    batches: dict[UUID, BatchSummary] = Field(default_factory=dict)
    items: list[AssignmentResult]
    total: int
    offset: int
    limit: int


class RecipientSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr | None = None
    group: Literal["G3", "G24"] | UUID | None = None


class DeliveryConfirmation(BaseModel):
    selection: RecipientSelection
    recipient_ids: list[UUID] = Field(min_length=1, max_length=200)
    activity: AssignmentDraft
