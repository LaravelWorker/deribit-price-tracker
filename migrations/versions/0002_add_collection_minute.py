"""Одна запись на тикер в минуту.

Для старых записей минута по часам сборщика неизвестна, она остаётся пустой.
Пустые значения в PostgreSQL не считаются равными и уникальность не нарушают.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("prices", sa.Column("collection_minute", sa.BigInteger(), nullable=True))
    op.create_unique_constraint(
        "uq_prices_ticker_collection_minute", "prices", ["ticker", "collection_minute"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_prices_ticker_collection_minute", "prices", type_="unique")
    op.drop_column("prices", "collection_minute")
