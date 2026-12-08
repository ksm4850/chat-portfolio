"""안내 기록 구간 시간

Revision ID: c3a95f1d7e48
Revises: b7c41e9d2a50
Create Date: 2026-12-09 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3a95f1d7e48"
down_revision: str | None = "b7c41e9d2a50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("guide_logs", sa.Column("prepare_ms", sa.Float(), nullable=True))
    op.add_column("guide_logs", sa.Column("retrieval_ms", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("guide_logs", "retrieval_ms")
    op.drop_column("guide_logs", "prepare_ms")
