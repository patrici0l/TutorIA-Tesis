"""Add multi-API slot tracking, assignment limits, batch metadata, and activity submissions."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0020_activities_and_llm_pool"
down_revision = "0019_student_content"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "generaciones_contenido",
        sa.Column("key_alias", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_generaciones_contenido_key_alias",
        "generaciones_contenido",
        ["key_alias"],
    )

    op.add_column(
        "asignaciones_practica",
        sa.Column("max_attempts", sa.Integer(), nullable=True),
    )
    op.add_column(
        "asignaciones_practica",
        sa.Column("batch_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "asignaciones_practica",
        sa.Column("target_group", sa.String(length=20), nullable=True),
    )
    op.create_check_constraint(
        "ck_assignment_max_attempts",
        "asignaciones_practica",
        "max_attempts IS NULL OR (max_attempts >= 1 AND max_attempts <= 50)",
    )
    op.create_index(
        "ix_asignaciones_practica_batch_id",
        "asignaciones_practica",
        ["batch_id"],
    )

    op.create_table(
        "entregas_actividades",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "assignment_id",
            sa.Uuid(),
            sa.ForeignKey("asignaciones_practica.id"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Uuid(),
            sa.ForeignKey("usuarios.id"),
            nullable=False,
        ),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("answers", postgresql.JSONB(), nullable=True),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("completed", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("max_score", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "resource_type IN ('QUIZ', 'EXERCISE', 'HINT', 'FEEDBACK', 'EXPLANATION', 'EXAMPLE')",
            name="ck_submission_resource_type",
        ),
        sa.CheckConstraint("score IS NULL OR score >= 0", name="ck_submission_score"),
        sa.CheckConstraint("max_score IS NULL OR max_score >= 0", name="ck_submission_max_score"),
    )
    op.create_index(
        "ix_entregas_actividades_assignment_id",
        "entregas_actividades",
        ["assignment_id"],
    )
    op.create_index(
        "ix_entregas_actividades_student_id",
        "entregas_actividades",
        ["student_id"],
    )


def downgrade():
    op.drop_index("ix_entregas_actividades_student_id", table_name="entregas_actividades")
    op.drop_index("ix_entregas_actividades_assignment_id", table_name="entregas_actividades")
    op.drop_table("entregas_actividades")

    op.drop_index("ix_asignaciones_practica_batch_id", table_name="asignaciones_practica")
    op.drop_constraint("ck_assignment_max_attempts", "asignaciones_practica", type_="check")
    op.drop_column("asignaciones_practica", "target_group")
    op.drop_column("asignaciones_practica", "batch_id")
    op.drop_column("asignaciones_practica", "max_attempts")

    op.drop_index("ix_generaciones_contenido_key_alias", table_name="generaciones_contenido")
    op.drop_column("generaciones_contenido", "key_alias")
