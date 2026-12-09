"""포트폴리오 원본 md

Revision ID: 6304bfd18ee0
Revises: c3a95f1d7e48
Create Date: 2026-12-10 07:04:38.774351

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6304bfd18ee0"
down_revision: str | None = "c3a95f1d7e48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portfolio_files",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_portfolio_files")),
    )
    # 원본이 파일이던 때 마지막으로 수집한 md 를 그대로 옮긴다. 기억 문서에 원문이 있다.
    op.execute(
        """
        INSERT INTO portfolio_files (name, content)
        SELECT DISTINCT ON (source) substr(source, length('portfolio:') + 1), content
        FROM knowledge_documents
        WHERE source LIKE 'portfolio:%'
        ORDER BY source, created_at DESC
        """
    )


def downgrade() -> None:
    op.drop_table("portfolio_files")
