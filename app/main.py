"""Anwendungsaufbau.

Ein Prozess, ein Zeitplaner, ein Sprachmodellklient. Der Start bricht ab, wenn eine
Einstellung fehlt oder eine TLS-Datei nicht vorhanden ist: ein halb konfigurierter
Dienst ist schlimmer als ein nicht gestarteter.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import VERSION, protokollierung
from app.api import frage, oberflaeche, system
from app.config import einstellungen as lade_einstellungen
from app.db import sitzung
from app.llm.client import LlamaKlient
from app.scheduler.jobs import Zeitplaner
from app.ui import STATISCH_PFAD

_log = logging.getLogger(__name__)


@asynccontextmanager
async def lebenszyklus(anwendung: FastAPI):
    konfiguration = lade_einstellungen()
    protokollierung.einrichten(konfiguration.protokoll_stufe)
    _log.info("punkt %s startet, Zeitzone %s", VERSION, konfiguration.zeitzone)

    maschine = sitzung.einrichten(konfiguration.datenbank_url)
    klient = LlamaKlient(
        basis_url=konfiguration.llama_url,
        modell=konfiguration.llama_modell,
        zeitgrenze_s=konfiguration.llama_zeitgrenze_s,
    )
    planer = Zeitplaner(maschine, konfiguration.zeitzone)

    anwendung.state.einstellungen = konfiguration
    anwendung.state.llama = klient
    anwendung.state.zeitplaner = planer

    await planer.starte()

    try:
        yield
    finally:
        await planer.beende()
        await klient.schliessen()
        await sitzung.beenden()
        _log.info("punkt beendet")


def erzeuge_anwendung() -> FastAPI:
    anwendung = FastAPI(
        title="punkt",
        version=VERSION,
        description="Lokaler Sprachassistent. Keine externen Dienste.",
        lifespan=lebenszyklus,
    )

    anwendung.include_router(system.router)
    anwendung.include_router(frage.router)
    anwendung.include_router(oberflaeche.router)
    anwendung.mount("/static", StaticFiles(directory=str(STATISCH_PFAD)), name="static")

    return anwendung


anwendung = erzeuge_anwendung()
