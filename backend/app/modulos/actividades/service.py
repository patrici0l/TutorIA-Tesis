# Valida destinatario, recurso propio y cambios de estado sin sobrescribir conflictos.
from datetime import UTC, datetime

from fastapi import HTTPException

from app.modulos.actividades.schemas import AssignmentPage


class AssignmentService:
    def __init__(self, repository):
        self.repository = repository

    def create(self, user, submission, *, commit=True):
        if user.rol not in ("teacher", "admin"):
            raise HTTPException(403, "Solo un docente puede asignar actividades.")
        if getattr(submission, "due_at", None) and submission.due_at <= datetime.now(UTC):
            raise HTTPException(422, "Selecciona una fecha límite futura.")
        if submission.resource_id is not None:
            resource = self.repository.resource(user.id, submission.resource_id)
            if resource is None:
                raise HTTPException(404, "Selecciona un recurso propio generado correctamente.")
        student = self.repository.student(str(submission.student_email))
        if student is None:
            raise HTTPException(
                422,
                "No hay una cuenta de estudiante activa con ese correo. "
                "Debe iniciar sesión antes de recibir actividades.",
            )
        row = self.repository.create(user.id, student.id, submission, commit=commit)
        if (
            row.teacher_id != user.id
            or row.student_id != student.id
            or any(
                getattr(row, key, None) != getattr(submission, key, None)
                for key in (
                    "version",
                    "title",
                    "instructions",
                    "resource_id",
                    "max_attempts",
                    "batch_id",
                    "target_group",
                    "due_at",
                )
            )
        ):
            raise HTTPException(
                409,
                "Esta solicitud ya fue utilizada. Actualiza las actividades antes de crear otra.",
            )
        return self.detail(user, row.id)

    def detail(self, user, identifier):
        row = self.repository.detail(user, identifier)
        if row is None:
            raise HTTPException(404, "Actividad no disponible.")
        return row

    def manage(self, user, identifier, *, edit=None, archived=None):
        if user.rol not in ("teacher", "admin"):
            raise HTTPException(403, "Solo el docente puede gestionar la actividad.")
        original = self.detail(user, identifier)
        if original["batch_id"]:
            rows = self.repository.lock_batch(user.id, original["batch_id"])
        else:
            rows = [self.repository.lock_owned(user.id, identifier)]
        if not rows or not all(rows):
            raise HTTPException(404, "Actividad no disponible.")
        now = datetime.now(UTC)
        if edit is None:
            if archived and any(row.status == "open" for row in rows):
                raise HTTPException(409, "Cierra la actividad para todos antes de archivarla.")
            for row in rows:
                row.archived_at = now if archived else None
        else:
            if any(
                row.archived_at
                or row.title != edit.expected_title
                or row.instructions != edit.expected_instructions
                or row.due_at != edit.expected_due_at
                for row in rows
            ):
                raise HTTPException(409, "La actividad cambió. Actualiza el seguimiento.")
            if edit.due_at != edit.expected_due_at and edit.due_at and edit.due_at <= now:
                raise HTTPException(422, "Selecciona una fecha límite futura.")
            if edit.title != edit.expected_title or edit.instructions != edit.expected_instructions:
                if any(row.status != "open" or (row.due_at and row.due_at <= now) for row in rows):
                    raise HTTPException(409, "Solo puedes editar actividades abiertas y vigentes.")
                if self.repository.has_submissions([row.id for row in rows]):
                    raise HTTPException(409, "Ya hay entregas. Solo puedes cambiar el plazo.")
            for row in rows:
                row.title = edit.title
                row.instructions = edit.instructions
                row.due_at = edit.due_at
        self.repository.db.commit()
        return {"updated": len(rows)}

    @staticmethod
    def check_status(rows, status):
        for row in rows:
            if getattr(row, "archived_at", None):
                raise HTTPException(409, "Restaura la actividad antes de cambiar su estado.")
            if (
                status == "open"
                and getattr(row, "due_at", None)
                and row.due_at <= datetime.now(UTC)
            ):
                raise HTTPException(409, "Amplía o retira el plazo antes de reabrir.")

    def change_status(self, user, identifier, change):
        if user.rol not in ("teacher", "admin"):
            raise HTTPException(403, "Solo un docente puede cambiar el estado de una actividad.")
        row = self.repository.lock_owned(user.id, identifier)
        if row is None:
            raise HTTPException(404, "Actividad no disponible.")
        # Repetir un cambio ya aplicado es seguro; una pantalla desactualizada no lo sobrescribe.
        if row.status != change.status and row.status != change.expected_status:
            raise HTTPException(
                409, "El estado cambió. Actualiza las actividades antes de continuar."
            )
        self.check_status([row], change.status)
        self.repository.change_status(row, change.status)
        return self.detail(user, identifier)

    def change_batch_status(self, user, batch_id, change):
        if user.rol not in ("teacher", "admin"):
            raise HTTPException(403, "Solo un docente puede cambiar el estado de una actividad.")
        rows = self.repository.lock_batch(user.id, batch_id)
        if not rows:
            raise HTTPException(404, "Grupo de entregas no disponible.")
        if change.expected_total is not None and len(rows) != change.expected_total:
            raise HTTPException(409, "Los destinatarios cambiaron. Actualiza el seguimiento.")
        if any(
            row.status != change.status and row.status != change.expected_status for row in rows
        ):
            raise HTTPException(
                409,
                "El estado de al menos un destinatario cambió. Actualiza antes de continuar.",
            )
        self.check_status(rows, change.status)
        self.repository.change_batch_status(rows, change.status)
        return {"batch_id": str(batch_id), "updated": len(rows), "status": change.status}

    def submit_activity(self, user, identifier, draft):
        if user.rol != "student":
            raise HTTPException(403, "Solo un estudiante puede registrar entregas.")
        assignment = self.repository.lock_student_assignment(user.id, identifier)
        if assignment is None:
            raise HTTPException(404, "Actividad no disponible.")
        if assignment.version != "resource-v1" or assignment.resource_id is None:
            raise HTTPException(
                409, "Esta actividad se resuelve mediante el cuestionario de práctica."
            )

        existing = self.repository.submission_by_id(draft.id)
        if existing is not None:
            if (
                existing.student_id == user.id
                and existing.assignment_id == assignment.id
                and existing.answers == draft.answers
                and existing.response_text == draft.response_text
            ):
                return existing
            raise HTTPException(409, "Esta entrega ya se registró con otro contenido.")

        if getattr(assignment, "due_at", None) and assignment.due_at <= datetime.now(UTC):
            raise HTTPException(409, "El plazo de entrega terminó.")
        if assignment.status != "open":
            raise HTTPException(
                409,
                "La actividad está cerrada o cancelada y no admite nuevas entregas.",
            )
        if assignment.max_attempts is not None:
            used = self.repository.submission_count(user.id, assignment.id)
            if used >= assignment.max_attempts:
                raise HTTPException(
                    409,
                    f"Alcanzaste el límite de {assignment.max_attempts} "
                    "intentos para esta actividad.",
                )

        from app.modulos.contenidos.models import ContentGeneration

        content = self.repository.db.get(ContentGeneration, assignment.resource_id)
        if content is None or not content.resource:
            raise HTTPException(404, "El recurso asociado ya no está disponible.")

        resource = content.resource
        resource_type = resource.get("resource_type")
        if resource_type == "QUIZ":
            questions = resource.get("questions", [])
            if (
                not questions
                or draft.answers is None
                or len(draft.answers) != len(questions)
                or any(not isinstance(ans, int) or ans < 0 or ans > 3 for ans in draft.answers)
            ):
                raise HTTPException(422, "Responde todas las preguntas del quiz antes de enviarlo.")
            clean_answers = list(draft.answers)
            score = sum(
                1
                for ans, question in zip(clean_answers, questions)
                if ans == question.get("correct_option")
            )
            max_score = len(questions)
            clean_text = draft.response_text
        elif resource_type in ("EXERCISE", "HINT", "FEEDBACK"):
            if not draft.response_text:
                raise HTTPException(
                    422, "Escribe tu respuesta o procedimiento antes de enviar la entrega."
                )
            clean_answers = None
            score = None
            max_score = None
            clean_text = draft.response_text
        else:
            clean_answers = None
            score = None
            max_score = None
            clean_text = draft.response_text

        return self.repository.create_submission(
            submission_id=draft.id,
            assignment_id=assignment.id,
            student_id=user.id,
            resource_type=resource_type,
            answers=clean_answers,
            response_text=clean_text,
            completed=True,
            score=score,
            max_score=max_score,
        )

    def page(self, user, offset, limit, pending=False, **filters):
        rows, total = self.repository.page(user, offset, limit, pending=pending, **filters)
        batches = {}
        if user.rol in ("teacher", "admin"):
            batches = self.repository.batch_summaries(
                user, {r["batch_id"] for r in rows if r["batch_id"]}
            )
        return AssignmentPage(items=rows, total=total, offset=offset, limit=limit, batches=batches)
