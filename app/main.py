"""Anwendungsaufbau.

Ein Prozess, ein Zeitplaner, ein Sprachmodellklient. Der Start bricht ab, wenn eine
Einstellung fehlt oder eine TLS-Datei nicht vorhanden ist: ein halb konfigurierter
Dienst ist schlimmer als ein nicht gestarteter.

Piper wird synchron beim Start geladen (Konstruktoraufruf, kein I/O danach), STT und
Sprachmodell werden nur per HTTP angesprochen und muessen beim Start nicht bereit
sein, siehe deren jeweilige ``bereit()``-Methode.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import VERSION, protokollierung
from app.ansagen.verteiler import AnsageVerteiler
from app.api import ansagen, aufnahme, frage, oberflaeche, system
from app.config import einstellungen as lade_einstellungen
from app.db import sitzung
from app.llm.client import LlamaKlient
from app.scheduler.jobs import Zeitplaner
from app.stt.klient import SttKlient
from app.tts.piper import PiperFehler, PiperKlient
from app.ui import STATISCH_PFAD

_log = logging.getLogger(__name__)


@asynccontextmanager
async def lebenszyklus(anwendung: FastAPI):
    konfiguration = lade_einstellungen()
    protokollierung.einrichten(konfiguration.protokoll_stufe)
    _log.info("punkt %s startet, Zeitzone %s", VERSION, konfiguration.zeitzone)

    maschine = sitzung.einrichten(konfiguration.datenbank_url)
    llama_klient = LlamaKlient(
        basis_url=konfiguration.llama_url,
        modell=konfiguration.llama_modell,
        zeitgrenze_s=konfiguration.llama_zeitgrenze_s,
    )
    stt_klient = SttKlient(
        basis_url=konfiguration.stt_url,
        zeitgrenze_s=konfiguration.stt_zeitgrenze_s,
    )
    try:
        piper_klient = PiperKlient(str(konfiguration.piper_stimme_pfad))
    except PiperFehler as fehler:
        _log.error("Piper-Stimme nicht ladbar, Start abgebrochen: %s", fehler)
        raise

    verteiler = AnsageVerteiler()
    planer = Zeitplaner(maschine, konfiguration, piper_klient, verteiler)

    anwendung.state.einstellungen = konfiguration
    anwendung.state.llama = llama_klient
    anwendung.state.stt = stt_klient
    anwendung.state.piper = piper_klient
    anwendung.state.ansage_verteiler = verteiler
    anwendung.state.zeitplaner = planer

    await planer.starte()

    try:
        yield
    finally:
        await planer.beende()
        await llama_klient.schliessen()
        await stt_klient.schliessen()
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
    anwendung.include_router(aufnahme.router)
    anwendung.include_router(ansagen.router)
    anwendung.include_router(oberflaeche.router)
    anwendung.mount("/static", StaticFiles(directory=str(STATISCH_PFAD)), name="static")

    return anwendung


anwendung = erzeuge_anwendung()
