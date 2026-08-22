"""Zeitplaner mit Einprozess-Sperre.

APScheduler laeuft im Anwendungsprozess. Bei mehreren Prozessen wuerde jeder seinen
eigenen Zeitplaner starten und Jobs mehrfach ausloesen, siehe HANDOFF.md 12.12 und
ADR-0005. Der Aufbau verhindert das doppelt:

1. Es gibt genau einen Uvicorn-Prozess, erzwungen durch app/start.py.
2. Zusaetzlich holt sich dieser Prozess eine Beratungssperre in PostgreSQL. Wer sie
   nicht bekommt, startet keinen Zeitplaner und schreibt eine Warnung.

Punkt 2 ist die Absicherung gegen Bedienfehler, etwa einen zweiten Container aus einem
Testlauf. In Phase 1 sind noch keine Jobs registriert.
"""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.db.models import SCHEDULER_SPERRE_ID

_log = logging.getLogger(__name__)


class Zeitplaner:
    def __init__(self, maschine: AsyncEngine, zeitzone: str) -> None:
        self._maschine = maschine
        self._zeitzone = zeitzone
        self._planer: AsyncIOScheduler | None = None
        self._sperrverbindung: AsyncConnection | None = None

    @property
    def laeuft(self) -> bool:
        return self._planer is not None and self._planer.running

    async def starte(self) -> bool:
        """Sperre holen und Zeitplaner starten. Falsch, wenn ein anderer Prozess haelt."""
        verbindung = await self._maschine.connect()
        ergebnis = await verbindung.execute(
            text("select pg_try_advisory_lock(:kennung)"),
            {"kennung": SCHEDULER_SPERRE_ID},
        )
        bekommen = bool(ergebnis.scalar())
        if not bekommen:
            await verbindung.close()
            _log.warning(
                "Zeitplaner nicht gestartet: Sperre %d wird von einem anderen Prozess "
                "gehalten. Es darf nur einen Anwendungsprozess geben.",
                SCHEDULER_SPERRE_ID,
            )
            return False

        self._sperrverbindung = verbindung
        self._planer = AsyncIOScheduler(timezone=self._zeitzone)
        self._registriere_jobs()
        self._planer.start()
        _log.info("Zeitplaner gestartet, Zeitzone %s, %d Jobs", self._zeitzone, len(self._planer.get_jobs()))
        return True

    def _registriere_jobs(self) -> None:
        """Jobs anmelden.

        Phase 1: keine. Ab Phase 2 kommen hier Tagesplan, Tageszusammenfassung und die
        Aufraeumarbeiten fuer Roh-Audio dazu. Jeder Job muss die Ruhezeiten aus
        app/config.py beachten, siehe HANDOFF.md Abschnitt 9 Punkt 7.
        """
        return

    async def beende(self) -> None:
        if self._planer is not None:
            self._planer.shutdown(wait=False)
            self._planer = None
        if self._sperrverbindung is not None:
            await self._sperrverbindung.execute(
                text("select pg_advisory_unlock(:kennung)"),
                {"kennung": SCHEDULER_SPERRE_ID},
            )
            await self._sperrverbindung.close()
            self._sperrverbindung = None
        _log.info("Zeitplaner beendet")
