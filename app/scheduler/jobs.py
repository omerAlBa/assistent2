"""Zeitplaner mit Einprozess-Sperre.

APScheduler laeuft im Anwendungsprozess. Bei mehreren Prozessen wuerde jeder seinen
eigenen Zeitplaner starten und Jobs mehrfach ausloesen, siehe HANDOFF.md 12.12 und
ADR-0005. Der Aufbau verhindert das doppelt:

1. Es gibt genau einen Uvicorn-Prozess, erzwungen durch app/start.py.
2. Zusaetzlich holt sich dieser Prozess eine Beratungssperre in PostgreSQL. Wer sie
   nicht bekommt, startet keinen Zeitplaner und schreibt eine Warnung.

Punkt 2 ist die Absicherung gegen Bedienfehler, etwa einen zweiten Container aus einem
Testlauf.

Zwei Jobs ab Phase 2: Tagesplan und Tageszusammenfassung. Beide formulieren ihren Text
deterministisch aus den Datenbankzeilen, ohne das Sprachmodell zu bemuehen. Grund:
ADR-0003 ist noch offen, die Qualitaet der kleinen Modellstufe bei freier Formulierung
ist noch nicht bewertet. Eine LLM-formulierte Fassung ist eine spaetere Verbesserung,
sobald das Modell feststeht, kein Verlust fuer die Definition of Done, die nur verlangt,
dass ueberhaupt gesprochen wird.
"""

import asyncio
import logging
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.ansagen.verteiler import AnsageVerteiler
from app.config import Einstellungen
from app.db import sitzung
from app.db.models import Aufgabe, Ansage, SCHEDULER_SPERRE_ID, Termin
from app.tts.piper import PiperFehler, PiperKlient

_log = logging.getLogger(__name__)


def _tagesplan_text(aufgaben: list[Aufgabe], termine: list[Termin]) -> str:
    if not aufgaben and not termine:
        return "Fuer heute sind keine Termine und keine faelligen Aufgaben eingetragen."
    teile: list[str] = []
    if termine:
        eintraege = ", ".join(f"{t.titel} um {t.beginn.strftime('%H:%M')} Uhr" for t in termine)
        teile.append(f"Termine heute: {eintraege}.")
    if aufgaben:
        eintraege = ", ".join(a.text for a in aufgaben)
        teile.append(f"Faellige Aufgaben: {eintraege}.")
    return " ".join(teile)


def _tageszusammenfassung_text(erledigte_aufgaben: list[Aufgabe], geschriebene_termine: list[Termin]) -> str:
    if not erledigte_aufgaben and not geschriebene_termine:
        return "Heute wurden keine Aufgaben erledigt und keine neuen Termine angelegt."
    teile: list[str] = []
    if erledigte_aufgaben:
        anzahl = len(erledigte_aufgaben)
        teile.append(f"{anzahl} Aufgabe{'n' if anzahl != 1 else ''} erledigt.")
    if geschriebene_termine:
        anzahl = len(geschriebene_termine)
        if anzahl == 1:
            teile.append("1 neuer Termin im Kalender.")
        else:
            teile.append(f"{anzahl} neue Termine im Kalender.")
    return " ".join(teile)


class Zeitplaner:
    def __init__(
        self,
        maschine: AsyncEngine,
        einstellungen: Einstellungen,
        piper: PiperKlient,
        verteiler: AnsageVerteiler,
    ) -> None:
        self._maschine = maschine
        self._einstellungen = einstellungen
        self._piper = piper
        self._verteiler = verteiler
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
        self._planer = AsyncIOScheduler(timezone=self._einstellungen.zeitzone)
        self._registriere_jobs()
        self._planer.start()
        _log.info(
            "Zeitplaner gestartet, Zeitzone %s, %d Jobs",
            self._einstellungen.zeitzone,
            len(self._planer.get_jobs()),
        )
        return True

    def _registriere_jobs(self) -> None:
        assert self._planer is not None
        von, bis = self._einstellungen.ruhezeit_von, self._einstellungen.ruhezeit_bis

        self._planer.add_job(
            self._tagesplan,
            CronTrigger(hour=bis.hour, minute=bis.minute),
            id="tagesplan",
            replace_existing=True,
        )
        # Eine halbe Stunde vor Beginn der Ruhezeit, damit die Ansage noch im
        # erlaubten Fenster liegt.
        vorlauf_minute = von.minute - 30
        vorlauf_stunde = von.hour if vorlauf_minute >= 0 else (von.hour - 1) % 24
        self._planer.add_job(
            self._tageszusammenfassung,
            CronTrigger(hour=vorlauf_stunde, minute=vorlauf_minute % 60),
            id="tageszusammenfassung",
            replace_existing=True,
        )

    async def _ansage_erzeugen(self, db, art: str, text_inhalt: str) -> None:
        audio: bytes | None = None
        try:
            audio = await asyncio.to_thread(self._piper.spreche, text_inhalt)
        except PiperFehler as fehler:
            _log.warning("Sprachausgabe fuer %s fehlgeschlagen: %s", art, fehler)

        ansage = Ansage(art=art, text=text_inhalt, audio=audio)
        db.add(ansage)
        await db.flush()
        await db.commit()
        await self._verteiler.sende(ansage.id)

    async def _tagesplan(self) -> None:
        zeitzone = ZoneInfo(self._einstellungen.zeitzone)
        jetzt = datetime.now(zeitzone)
        if not self._einstellungen.sollte_sprechen(jetzt):
            _log.info("Tagesplan uebersprungen, Ruhezeit aktiv")
            return

        heute = jetzt.date()
        async with sitzung.sitzungsfabrik()() as db:
            aufgaben = list(
                (
                    await db.execute(
                        select(Aufgabe).where(Aufgabe.status == "offen", Aufgabe.faellig_am == heute)
                    )
                ).scalars()
            )
            termine = list(
                (
                    await db.execute(
                        select(Termin).where(
                            Termin.beginn >= datetime.combine(heute, dt_time.min, tzinfo=zeitzone),
                            Termin.beginn < datetime.combine(heute, dt_time.max, tzinfo=zeitzone),
                        )
                    )
                ).scalars()
            )
            await self._ansage_erzeugen(db, "tagesplan", _tagesplan_text(aufgaben, termine))

    async def _tageszusammenfassung(self) -> None:
        zeitzone = ZoneInfo(self._einstellungen.zeitzone)
        jetzt = datetime.now(zeitzone)
        if not self._einstellungen.sollte_sprechen(jetzt):
            _log.info("Tageszusammenfassung uebersprungen, Ruhezeit aktiv")
            return

        heute = jetzt.date()
        async with sitzung.sitzungsfabrik()() as db:
            erledigte_aufgaben = list(
                (
                    await db.execute(
                        select(Aufgabe).where(
                            Aufgabe.status == "erledigt", Aufgabe.faellig_am == heute
                        )
                    )
                ).scalars()
            )
            geschriebene_termine = list(
                (
                    await db.execute(
                        select(Termin).where(
                            Termin.sync_status == "geschrieben",
                            Termin.beginn >= datetime.combine(heute, dt_time.min, tzinfo=zeitzone),
                            Termin.beginn < datetime.combine(heute, dt_time.max, tzinfo=zeitzone),
                        )
                    )
                ).scalars()
            )
            await self._ansage_erzeugen(
                db, "tageszusammenfassung",
                _tageszusammenfassung_text(erledigte_aufgaben, geschriebene_termine),
            )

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
