"""add photo focus area and slideshow display mode

Revision ID: c4e7a1b9d2f0
Revises: b8c1f3d9a7e2
Create Date: 2026-12-24 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4e7a1b9d2f0"
down_revision: str | Sequence[str] | None = "b8c1f3d9a7e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FOCUS_COLUMNS = ("focus_x", "focus_y", "keep_left", "keep_top", "keep_right", "keep_bottom")


def _columns(table: str) -> set[str] | None:
    """Return the column names of a table, or None when the table is missing."""
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return None
    return {c["name"] for c in inspector.get_columns(table)}


def upgrade() -> None:
    """Upgrade schema."""
    photo = _columns("photo")
    if photo is not None:
        for name in FOCUS_COLUMNS:
            if name not in photo:
                op.add_column("photo", sa.Column(name, sa.Float(), nullable=True))

    settings = _columns("appsettings")
    if settings is not None and "display_mode" not in settings:
        op.add_column(
            "appsettings",
            sa.Column("display_mode", sa.String(16), nullable=False, server_default="auto"),
        )


def downgrade() -> None:
    """Downgrade schema."""
    photo = _columns("photo") or set()
    for name in FOCUS_COLUMNS:
        if name in photo:
            op.drop_column("photo", name)

    if "display_mode" in (_columns("appsettings") or set()):
        op.drop_column("appsettings", "display_mode")
