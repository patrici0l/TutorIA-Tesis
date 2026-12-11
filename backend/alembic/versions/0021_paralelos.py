"""Paralelos privados y matrícula sintética."""

from alembic import op

revision = "0021_paralelos"
down_revision = "0020_activities_and_llm_pool"


def upgrade():
    op.execute("""
        CREATE TABLE paralelos (
            id uuid PRIMARY KEY,
            teacher_id uuid NOT NULL REFERENCES usuarios(id),
            code varchar(20) NOT NULL,
            course varchar(160) NOT NULL,
            legacy varchar(3),
            archived_at timestamptz,
            UNIQUE (teacher_id, legacy)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX paralelo_activo ON paralelos(teacher_id,lower(course),lower(code))
        WHERE archived_at IS NULL
    """)
    op.execute("""
        CREATE TABLE matriculas_sinteticas (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            group_id uuid NOT NULL REFERENCES paralelos(id),
            email varchar(254) NOT NULL,
            joined_at timestamptz NOT NULL DEFAULT now(),
            left_at timestamptz
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX matricula_activa ON matriculas_sinteticas(group_id,email)
        WHERE left_at IS NULL
    """)


def downgrade():
    op.drop_table("matriculas_sinteticas")
    op.drop_table("paralelos")
