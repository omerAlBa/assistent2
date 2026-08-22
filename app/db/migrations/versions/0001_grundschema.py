"""Grundschema nach HANDOFF.md Abschnitt 7.

Revision: 0001
Vorgaenger: keiner

Die Vektorspalte in ``notiz`` wird von Hand typisiert. Alembic erkennt den pgvector-Typ
nicht selbst, siehe HANDOFF.md 12.8. Deshalb der ausdrueckliche Import von ``Vector``
und die Erweiterung vor dem Anlegen der Tabelle.

Kein Index auf ``notiz.embedding``: ein ivfflat-Index braucht Daten zum Anlernen und
waere bei wenigen Notizen langsamer als ein vollstaendiger Durchlauf. Kommt als eigene
Migration, wenn genug Notizen vorliegen.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EINBETTUNG_DIMENSION = 768


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "aufnahme",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ende", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dauer_s", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="aufgenommen"),
        sa.Column("geloescht_am", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status in ('aufgenommen', 'transkribiert', 'fehler', 'geloescht')",
            name="ck_aufnahme_status",
        ),
        sa.CheckConstraint("ende is null or ende >= start", name="ck_aufnahme_zeitfolge"),
    )

    op.create_table(
        "aeusserung",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("aufnahme_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("ts_start", sa.Float(), nullable=True),
        sa.Column("ts_ende", sa.Float(), nullable=True),
        sa.Column("konfidenz", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["aufnahme_id"], ["aufnahme.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "ts_ende is null or ts_start is null or ts_ende >= ts_start",
            name="ck_aeusserung_zeitfolge",
        ),
    )
    op.create_index("ix_aeusserung_aufnahme", "aeusserung", ["aufnahme_id"])

    op.create_table(
        "aufgabe",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("faellig_am", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="offen"),
        sa.Column("prioritaet", sa.SmallInteger(), nullable=False, server_default="2"),
        sa.Column("quelle_aeusserung_id", sa.BigInteger(), nullable=True),
        sa.Column("erstellt_am", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["quelle_aeusserung_id"], ["aeusserung.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status in ('offen', 'erledigt', 'verworfen')", name="ck_aufgabe_status"
        ),
        sa.CheckConstraint("prioritaet between 1 and 3", name="ck_aufgabe_prioritaet"),
    )
    op.create_index("ix_aufgabe_offen", "aufgabe", ["status", "faellig_am"])

    op.create_table(
        "termin",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("titel", sa.Text(), nullable=False),
        sa.Column("beginn", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ende", sa.DateTime(timezone=True), nullable=True),
        sa.Column("caldav_uid", sa.String(length=200), nullable=False),
        sa.Column("sync_status", sa.String(length=20), nullable=False, server_default="offen"),
        sa.Column("quelle_aeusserung_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["quelle_aeusserung_id"], ["aeusserung.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        # Eindeutig, damit eine erneute Auswertung derselben Aufnahme keinen zweiten
        # Kalendereintrag erzeugt, siehe HANDOFF.md 12.7.
        sa.UniqueConstraint("caldav_uid", name="uq_termin_caldav_uid"),
        sa.CheckConstraint(
            "sync_status in ('offen', 'geschrieben', 'fehler', 'konflikt')",
            name="ck_termin_sync_status",
        ),
        sa.CheckConstraint("ende is null or ende >= beginn", name="ck_termin_zeitfolge"),
    )
    op.create_index("ix_termin_beginn", "termin", ["beginn"])

    op.create_table(
        "notiz",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        # Typangabe von Hand, siehe Modulbeschreibung und ADR-0007.
        sa.Column("embedding", Vector(EINBETTUNG_DIMENSION), nullable=True),
        sa.Column("aufgabe_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "aktualisiert_am", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["aufgabe_id"], ["aufgabe.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notiz_aufgabe", "notiz", ["aufgabe_id"])

    op.create_table(
        "korrektur",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("typ", sa.String(length=20), nullable=False),
        sa.Column("original", sa.Text(), nullable=False),
        sa.Column("korrigiert", sa.Text(), nullable=False),
        sa.Column("kontext_json", postgresql.JSONB(), nullable=True),
        sa.Column("erstellt_am", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "typ in ('transkript', 'aufgabe', 'termin', 'notiz')", name="ck_korrektur_typ"
        ),
    )
    op.create_index("ix_korrektur_typ", "korrektur", ["typ", "erstellt_am"])

    op.create_table(
        "einstellung",
        sa.Column("schluessel", sa.String(length=100), nullable=False),
        sa.Column("wert", sa.Text(), nullable=False),
        sa.Column(
            "aktualisiert_am", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("schluessel"),
    )


def downgrade() -> None:
    op.drop_table("einstellung")
    op.drop_index("ix_korrektur_typ", table_name="korrektur")
    op.drop_table("korrektur")
    op.drop_index("ix_notiz_aufgabe", table_name="notiz")
    op.drop_table("notiz")
    op.drop_index("ix_termin_beginn", table_name="termin")
    op.drop_table("termin")
    op.drop_index("ix_aufgabe_offen", table_name="aufgabe")
    op.drop_table("aufgabe")
    op.drop_index("ix_aeusserung_aufnahme", table_name="aeusserung")
    op.drop_table("aeusserung")
    op.drop_table("aufnahme")
    # Die Erweiterung bleibt. Sie zu entfernen wuerde fremde Objekte treffen, falls
    # jemand sie ausserhalb dieses Schemas benutzt.
