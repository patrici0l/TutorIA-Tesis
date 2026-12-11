"""Plazos y archivo docente, compatibles con entregas anteriores."""

import sqlalchemy as sa

from alembic import op

revision = "0022_gestion_actividades"
down_revision = "0021_paralelos"


def upgrade():
    for name in ("due_at", "archived_at"):
        op.add_column("asignaciones_practica", sa.Column(name, sa.DateTime(timezone=True)))


def downgrade():
    for name in ("due_at", "archived_at"):
        op.drop_column("asignaciones_practica", name)
