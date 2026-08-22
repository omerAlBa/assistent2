"""Tabelle ansage fuer die Zustellung unaufgeforderter Ansagen, siehe ADR-0011.

Revision: 0002
Vorgaenger: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ansage",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("art", sa.String(length=30), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("audio", sa.LargeBinary(), nullable=True),
        sa.Column("erstellt_am", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("abgeholt_am", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "art in ('bestaetigung', 'tagesplan', 'tageszusammenfassung')", name="ck_ansage_art"
        ),
    )
    op.create_index("ix_ansage_unabgeholt", "ansage", ["abgeholt_am"])


def downgrade() -> None:
    op.drop_index("ix_ansage_unabgeholt", table_name="ansage")
    op.drop_table("ansage")
