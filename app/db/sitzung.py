"""Datenbankverbindung.

Ein Prozess, ein kleiner Pool. Die VM hat 8 GB und PostgreSQL steht bei
max_connections=20; ein grosser Pool bringt hier nichts und kostet Speicher.
"""

import logging
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

_log = logging.getLogger(__name__)

_maschine: AsyncEngine | None = None
_sitzungsfabrik: async_sessionmaker[AsyncSession] | None = None


def einrichten(datenbank_url: str) -> AsyncEngine:
    """Verbindung aufbauen. Genau einmal beim Start aufrufen."""
    global _maschine, _sitzungsfabrik
    if _maschine is not None:
        return _maschine

    _maschine = create_async_engine(
        datenbank_url,
        pool_size=5,
        max_overflow=2,
        pool_pre_ping=True,
        pool_recycle=1800,
        # Kein echo. Es wuerden Anweisungen samt Inhalten protokolliert, Regel 9.
        echo=False,
    )
    _sitzungsfabrik = async_sessionmaker(_maschine, expire_on_commit=False)
    _log.info("Datenbankverbindung eingerichtet")
    return _maschine


async def beenden() -> None:
    global _maschine, _sitzungsfabrik
    if _maschine is not None:
        await _maschine.dispose()
        _log.info("Datenbankverbindung geschlossen")
    _maschine = None
    _sitzungsfabrik = None


def maschine() -> AsyncEngine:
    if _maschine is None:
        raise RuntimeError("Datenbank nicht eingerichtet")
    return _maschine


async def sitzung() -> AsyncIterator[AsyncSession]:
    """Abhaengigkeit fuer FastAPI."""
    if _sitzungsfabrik is None:
        raise RuntimeError("Datenbank nicht eingerichtet")
    async with _sitzungsfabrik() as offen:
        yield offen


def sitzungsfabrik() -> async_sessionmaker[AsyncSession]:
    """Fuer Aufrufer ausserhalb von FastAPI, etwa den Zeitplaner.

    Dort gibt es kein Depends, also braucht es die Fabrik selbst statt des
    generator-basierten ``sitzung()``.
    """
    if _sitzungsfabrik is None:
        raise RuntimeError("Datenbank nicht eingerichtet")
    return _sitzungsfabrik
