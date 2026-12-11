# Restringe actividades a docente o destinatario y conserva resultados y material.
from uuid import UUID

from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.modulos.actividades.models import ActivitySubmission, PracticeAssignment
from app.modulos.contenidos.models import ContentGeneration
from app.modulos.documentos.models import Document
from app.modulos.practica.models import PracticeAttempt
from app.modulos.rag.models import DocumentChunk
from app.modulos.rag.repositorios.search_repository import SearchRepository
from app.modulos.usuarios.models import User


class AssignmentRepository:
    def __init__(self, db):
        self.db = db

    def student(self, email):
        return self.db.scalar(
            select(User).where(
                func.lower(User.institutional_email) == email.lower(),
                User.rol == "student",
                User.activo.is_(True),
            )
        )

    def create(self, teacher, student, submission, *, commit=True):
        values = submission.model_dump(exclude={"student_email"})
        self.db.execute(
            insert(PracticeAssignment)
            .values(**values, teacher_id=teacher, student_id=student)
            .on_conflict_do_nothing(index_elements=["id"])
        )
        row = self.db.get(PracticeAssignment, submission.id)
        if commit:
            self.db.commit()
        return row

    def resource(self, teacher, identifier):
        return self.db.scalar(
            select(ContentGeneration).where(
                ContentGeneration.id == identifier,
                ContentGeneration.owner_id == teacher,
                ContentGeneration.status == "succeeded",
            )
        )

    def reusable(self, resource):
        snapshots = resource.sources_snapshot or []
        if not snapshots:
            return True
        sources = {UUID(s["document_id"]) for s in snapshots}
        available = self.db.scalars(
            select(Document.id)
            .join(DocumentChunk)
            .where(
                Document.id.in_(sources),
                *SearchRepository.eligibility(resource.owner_id, snapshots[0]["course"]),
            )
            .with_for_update(read=True, of=Document)
        )
        return set(available) == sources

    def scope(self, user):
        return (
            PracticeAssignment.student_id == user.id
            if user.rol == "student"
            else PracticeAssignment.teacher_id == user.id
        )

    def lock_owned(self, teacher, identifier):
        return self.db.scalar(
            select(PracticeAssignment)
            .where(PracticeAssignment.id == identifier, PracticeAssignment.teacher_id == teacher)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def lock_batch(self, teacher, batch_id):
        return self.db.scalars(
            select(PracticeAssignment)
            .where(
                PracticeAssignment.teacher_id == teacher,
                PracticeAssignment.batch_id == batch_id,
            )
            .order_by(PracticeAssignment.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()

    def lock_student_assignment(self, student_id, identifier):
        return self.db.scalar(
            select(PracticeAssignment)
            .where(
                PracticeAssignment.id == identifier,
                PracticeAssignment.student_id == student_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def submission_by_id(self, submission_id):
        return self.db.get(ActivitySubmission, submission_id)

    def submission_count(self, student_id, assignment_id):
        return (
            self.db.scalar(
                select(func.count())
                .select_from(ActivitySubmission)
                .where(
                    ActivitySubmission.student_id == student_id,
                    ActivitySubmission.assignment_id == assignment_id,
                )
            )
            or 0
        )

    def create_submission(
        self,
        *,
        submission_id,
        assignment_id,
        student_id,
        resource_type,
        answers,
        response_text,
        completed,
        score,
        max_score,
    ):
        self.db.execute(
            insert(ActivitySubmission)
            .values(
                id=submission_id,
                assignment_id=assignment_id,
                student_id=student_id,
                resource_type=resource_type,
                answers=answers,
                response_text=response_text,
                completed=completed,
                score=score,
                max_score=max_score,
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        row = self.db.get(ActivitySubmission, submission_id)
        self.db.commit()
        return row

    def change_status(self, row, status):
        if row.status != status:
            row.status = status
            row.status_changed_at = func.now()
        self.db.commit()

    def change_batch_status(self, rows, status):
        for row in rows:
            if row.status != status:
                row.status = status
                row.status_changed_at = func.now()
        self.db.commit()

    def query(self, user):
        practice_attempts = (
            select(func.count())
            .where(PracticeAttempt.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        practice_best = (
            select(func.max(PracticeAttempt.score))
            .where(PracticeAttempt.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        practice_last = (
            select(func.max(PracticeAttempt.created_at))
            .where(PracticeAttempt.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        activity_attempts = (
            select(func.count())
            .where(ActivitySubmission.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        activity_best = (
            select(func.max(ActivitySubmission.score))
            .where(ActivitySubmission.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        activity_max_score = (
            select(func.max(ActivitySubmission.max_score))
            .where(ActivitySubmission.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        activity_last = (
            select(func.max(ActivitySubmission.created_at))
            .where(ActivitySubmission.assignment_id == PracticeAssignment.id)
            .scalar_subquery()
        )
        attempts_expr = case(
            (PracticeAssignment.version == "resource-v1", activity_attempts),
            else_=practice_attempts,
        )
        best_expr = case(
            (PracticeAssignment.version == "resource-v1", activity_best),
            else_=practice_best,
        )
        max_score_expr = case(
            (PracticeAssignment.version == "resource-v1", activity_max_score),
            else_=literal(3),
        )
        last_expr = case(
            (PracticeAssignment.version == "resource-v1", activity_last),
            else_=practice_last,
        )
        return (
            select(
                PracticeAssignment.id,
                PracticeAssignment.version,
                PracticeAssignment.resource_id,
                select(ContentGeneration.resource["resource_type"].as_string())
                .where(ContentGeneration.id == PracticeAssignment.resource_id)
                .scalar_subquery()
                .label("resource_type"),
                PracticeAssignment.title,
                PracticeAssignment.instructions,
                PracticeAssignment.max_attempts,
                PracticeAssignment.batch_id,
                PracticeAssignment.target_group,
                PracticeAssignment.created_at,
                PracticeAssignment.status,
                PracticeAssignment.status_changed_at,
                PracticeAssignment.due_at,
                PracticeAssignment.archived_at,
                (
                    PracticeAssignment.due_at.is_not(None)
                    & (PracticeAssignment.due_at <= func.now())
                ).label("expired"),
                User.institutional_email.label("student_email"),
                func.trim(func.concat(User.nombre, " ", User.apellido)).label("student_name"),
                attempts_expr.label("attempts"),
                best_expr.label("best_score"),
                max_score_expr.label("max_score"),
                (attempts_expr > 0).label("completed"),
                last_expr.label("last_submitted_at"),
            )
            .join(User, User.id == PracticeAssignment.student_id)
            .where(self.scope(user))
        )

    def detail(self, user, identifier):
        row = (
            self.db.execute(self.query(user).where(PracticeAssignment.id == identifier))
            .mappings()
            .first()
        )
        if row is None:
            return None
        result = dict(row)
        if row["resource_id"] is not None:
            # El acceso depende de la asignación, no de un recurso indicado por el alumno.
            resource = self.db.get(ContentGeneration, row["resource_id"])
            result.update(resource=resource.resource, sources=resource.sources_snapshot)
        if row["version"] == "resource-v1":
            entries = self.db.scalars(
                select(ActivitySubmission)
                .where(ActivitySubmission.assignment_id == identifier)
                .order_by(ActivitySubmission.created_at.desc(), ActivitySubmission.id.desc())
            ).all()
            result["submissions"] = [
                {
                    "id": item.id,
                    "source": "activity",
                    "answers": item.answers,
                    "response_text": item.response_text,
                    "completed": item.completed,
                    "score": item.score,
                    "max_score": item.max_score,
                    "created_at": item.created_at,
                }
                for item in entries
            ]
        else:
            entries = self.db.scalars(
                select(PracticeAttempt)
                .where(PracticeAttempt.assignment_id == identifier)
                .order_by(PracticeAttempt.created_at.desc(), PracticeAttempt.id.desc())
            ).all()
            result["submissions"] = [
                {
                    "id": item.id,
                    "source": "practice",
                    "answers": item.answers,
                    "response_text": None,
                    "completed": True,
                    "score": item.score,
                    "max_score": 3,
                    "created_at": item.created_at,
                }
                for item in entries
            ]
        return result

    def batch_summaries(self, user, batch_ids):
        if not batch_ids:
            return {}
        assignments = self.query(user).where(PracticeAssignment.batch_id.in_(batch_ids)).subquery()
        a = assignments.c
        query = select(
            a.batch_id,
            func.count().label("total"),
            func.count().filter(a.attempts > 0).label("completed"),
            func.sum(a.attempts).label("attempts"),
            func.avg(a.best_score).label("average"),
            func.max(a.max_score).label("max_score"),
            case((func.min(a.status) == func.max(a.status), func.min(a.status))).label(
                "uniform_status"
            ),
        ).group_by(a.batch_id)
        return {row["batch_id"]: row for row in self.db.execute(query).mappings()}

    def has_submissions(self, ids):
        return self.db.scalar(
            select(
                or_(
                    select(PracticeAttempt.id)
                    .where(PracticeAttempt.assignment_id.in_(ids))
                    .exists(),
                    select(ActivitySubmission.id)
                    .where(ActivitySubmission.assignment_id.in_(ids))
                    .exists(),
                )
            )
        )

    def page(
        self, user, offset, limit, pending=False, search="", state=None, kind=None, archived=False
    ):
        filters = []
        if pending:
            filters = [
                PracticeAssignment.status == "open",
                ~select(PracticeAttempt.id)
                .where(PracticeAttempt.assignment_id == PracticeAssignment.id)
                .exists(),
                ~select(ActivitySubmission.id)
                .where(ActivitySubmission.assignment_id == PracticeAssignment.id)
                .exists(),
            ]
            filters.append(
                or_(PracticeAssignment.due_at.is_(None), PracticeAssignment.due_at > func.now())
            )
        a = PracticeAssignment
        if user.rol in ("teacher", "admin"):
            filters.append(a.archived_at.is_not(None) if archived else a.archived_at.is_(None))
            if search.strip():
                term = search.strip()
                filters.append(
                    or_(
                        *(
                            field.icontains(term, autoescape=True)
                            for field in (
                                a.title,
                                a.target_group,
                                User.institutional_email,
                                func.concat(User.nombre, " ", User.apellido),
                            )
                        )
                    )
                )
            if state:
                filters.append(a.status == state)
            if kind:
                filters.append(
                    a.resource_id.is_not(None) if kind == "resource" else a.resource_id.is_(None)
                )
        rows = (
            self.db.execute(
                self.query(user)
                .where(*filters)
                .order_by(PracticeAssignment.created_at.desc(), PracticeAssignment.id.desc())
                .offset(offset)
                .limit(limit)
            )
            .mappings()
            .all()
        )
        total = self.db.scalar(
            select(func.count())
            .select_from(a)
            .join(User, User.id == a.student_id)
            .where(self.scope(user), *filters)
        )
        return rows, total
