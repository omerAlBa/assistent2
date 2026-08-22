"""Datenmodell nach HANDOFF.md Abschnitt 7.

Grundsaetze:

- Alle Zeitpunkte sind zeitzonenbehaftet (``timestamptz``). Naive lokale Zeit ist
  verboten, siehe HANDOFF.md 12.6.
- Zulaessige Zustaende stehen als CHECK in der Datenbank, nicht nur im Python-Code.
  Ein falscher Zustand soll beim Schreiben scheitern, nicht beim Lesen auffallen.
- ``termin.caldav_uid`` ist eindeutig. Die UID wird deterministisch aus der
  Quell-Aeusserung abgeleitet, damit eine erneute Auswertung derselben Aufnahme keinen
  zweiten Kalendereintrag erzeugt, siehe HANDOFF.md 12.7.
- ``korrektur`` wird nie still verworfen. Sie ist die spaetere Lerngrundlage.
"""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Dimension der Notiz-Einbettung. Das Einbettungsmodell ist noch nicht gewaehlt,
# siehe ADR-0007. Eine Aenderung braucht eine neue Migration.
EINBETTUNG_DIMENSION = 768

AUFNAHME_STATUS = ("aufgenommen", "transkribiert", "fehler", "geloescht")
AUFGABE_STATUS = ("offen", "erledigt", "verworfen")
TERMIN_SYNC_STATUS = ("offen", "geschrieben", "fehler", "konflikt")
KORREKTUR_TYP = ("transkript", "aufgabe", "termin", "notiz")
ANSAGE_ART = ("bestaetigung", "tagesplan", "tageszusammenfassung")


def _liste(werte: tuple[str, ...]) -> str:
    return ", ".join(f"'{wert}'" for wert in werte)


class Basis(DeclarativeBase):
    pass


class Aufnahme(Basis):
    """Eine Aufnahmesitzung. Das Roh-Audio wird nie gespeichert, siehe Regel 4."""

    __tablename__ = "aufnahme"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ende: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dauer_s: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="aufgenommen")
    # Zeitpunkt, an dem das Roh-Audio geloescht wurde. Muss nach der Transkription
    # gesetzt sein; der Test dazu ist Pflicht, siehe HANDOFF.md Abschnitt 9 Punkt 3.
    geloescht_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    aeusserungen: Mapped[list["Aeusserung"]] = relationship(
        back_populates="aufnahme", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(f"status in ({_liste(AUFNAHME_STATUS)})", name="ck_aufnahme_status"),
        CheckConstraint("ende is null or ende >= start", name="ck_aufnahme_zeitfolge"),
    )


class Aeusserung(Basis):
    """Ein Transkriptabschnitt einer Aufnahme."""

    __tablename__ = "aeusserung"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    aufnahme_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("aufnahme.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Sekunden ab Beginn der Aufnahme, nicht Uhrzeit.
    ts_start: Mapped[float | None] = mapped_column(Float)
    ts_ende: Mapped[float | None] = mapped_column(Float)
    konfidenz: Mapped[float | None] = mapped_column(Float)

    aufnahme: Mapped[Aufnahme] = relationship(back_populates="aeusserungen")

    __table_args__ = (
        Index("ix_aeusserung_aufnahme", "aufnahme_id"),
        CheckConstraint(
            "ts_ende is null or ts_start is null or ts_ende >= ts_start",
            name="ck_aeusserung_zeitfolge",
        ),
    )


class Aufgabe(Basis):
    __tablename__ = "aufgabe"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    faellig_am: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="offen")
    # 1 hoch, 2 normal, 3 niedrig
    prioritaet: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2)
    quelle_aeusserung_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("aeusserung.id", ondelete="SET NULL")
    )
    erstellt_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(f"status in ({_liste(AUFGABE_STATUS)})", name="ck_aufgabe_status"),
        CheckConstraint("prioritaet between 1 and 3", name="ck_aufgabe_prioritaet"),
        Index("ix_aufgabe_offen", "status", "faellig_am"),
    )


class Termin(Basis):
    __tablename__ = "termin"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    titel: Mapped[str] = mapped_column(Text, nullable=False)
    beginn: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ende: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Deterministisch aus der Quell-Aeusserung abgeleitet, siehe HANDOFF.md 12.7.
    caldav_uid: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    sync_status: Mapped[str] = mapped_column(String(20), nullable=False, default="offen")
    quelle_aeusserung_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("aeusserung.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(
            f"sync_status in ({_liste(TERMIN_SYNC_STATUS)})", name="ck_termin_sync_status"
        ),
        CheckConstraint("ende is null or ende >= beginn", name="ck_termin_zeitfolge"),
        Index("ix_termin_beginn", "beginn"),
    )


class Notiz(Basis):
    __tablename__ = "notiz"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Kein Index in der ersten Migration: ein ivfflat-Index braucht Daten zum Anlernen
    # und ist bei wenigen Notizen langsamer als ein vollstaendiger Durchlauf.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EINBETTUNG_DIMENSION))
    aufgabe_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("aufgabe.id", ondelete="SET NULL")
    )
    aktualisiert_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (Index("ix_notiz_aufgabe", "aufgabe_id"),)


class Korrektur(Basis):
    """Eine Korrektur des Nutzers. Wird nie still verworfen."""

    __tablename__ = "korrektur"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    typ: Mapped[str] = mapped_column(String(20), nullable=False)
    original: Mapped[str] = mapped_column(Text, nullable=False)
    korrigiert: Mapped[str] = mapped_column(Text, nullable=False)
    kontext_json: Mapped[dict | None] = mapped_column(JSONB)
    erstellt_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(f"typ in ({_liste(KORREKTUR_TYP)})", name="ck_korrektur_typ"),
        Index("ix_korrektur_typ", "typ", "erstellt_am"),
    )


class Einstellung(Basis):
    """Laufzeiteinstellungen, die der Nutzer in der UI aendern kann."""

    __tablename__ = "einstellung"

    schluessel: Mapped[str] = mapped_column(String(100), primary_key=True)
    wert: Mapped[str] = mapped_column(Text, nullable=False)
    aktualisiert_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Ansage(Basis):
    """Eine vom Zeitplaner erzeugte Ansage, siehe ADR-0011.

    Bestaetigungen nach einem Diktat laufen nicht ueber diese Tabelle, sondern direkt
    als Teil der Antwort auf POST /v1/aufnahme: sie sind eine Reaktion auf eine
    Nutzeraktion, keine unaufgeforderte Ansage.
    """

    __tablename__ = "ansage"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    art: Mapped[str] = mapped_column(String(30), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    audio: Mapped[bytes | None] = mapped_column(LargeBinary)
    erstellt_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Gesetzt, sobald ein Browser die Ansage empfangen oder abgeholt hat. Ohne
    # Verbindung bei der Erzeugung wird sie beim naechsten Seitenaufruf nachgeholt,
    # siehe ADR-0011.
    abgeholt_am: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(f"art in ({_liste(ANSAGE_ART)})", name="ck_ansage_art"),
        Index("ix_ansage_unabgeholt", "abgeholt_am"),
    )


# Sperre fuer den Scheduler. Nur ein Prozess darf Jobs ausloesen, siehe ADR-0005 und
# HANDOFF.md 12.12. Der Wert ist beliebig, aber fest.
SCHEDULER_SPERRE_ID = 4711
