"""Zustandsauskunft.

``/healthz`` ist flach: laeuft der Prozess. Der Container-Healthcheck fragt diesen
Endpunkt ab und darf nicht bei jedem Aufruf Datenbank und Sprachmodell belasten.

``/v1/system/status`` ist tief: prueft Datenbank, Sprachmodell und Kalender. Wird vom
Rauchtest und von der UI benutzt.
"""

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from app import VERSION
from app.api.abhaengigkeiten import konfiguration, llama, stt, zeitplaner
from app.config import Einstellungen
from app.db import sitzung
from app.kalender import caldav
from app.llm.client import LlamaKlient
from app.scheduler.jobs import Zeitplaner
from app.stt.klient import SttKlient

_log = logging.getLogger(__name__)

router = APIRouter(tags=["system"])


class Zustand(BaseModel):
    version: str
    datenbank: bool
    sprachmodell: bool
    transkription: bool
    kalender: bool
    zeitplaner: bool
    modell: str


@router.get("/healthz")
async def gesundheit() -> dict[str, str]:
    return {"status": "ok", "version": VERSION}


@router.get("/v1/system/status", response_model=Zustand)
async def status(
    klient: LlamaKlient = Depends(llama),
    transkriptionsklient: SttKlient = Depends(stt),
    einstellungen: Einstellungen = Depends(konfiguration),
    planer: Zeitplaner = Depends(zeitplaner),
) -> Zustand:
    datenbank_ok = False
    try:
        async with sitzung.maschine().connect() as verbindung:
            await verbindung.execute(text("select 1"))
        datenbank_ok = True
    except Exception as fehler:  # noqa: BLE001 - Zustandsauskunft darf nicht scheitern
        _log.warning("Datenbank nicht erreichbar: %s", type(fehler).__name__)

    kalender_ok = await caldav.erreichbar(
        einstellungen.radicale_url,
        einstellungen.radicale_nutzer,
        einstellungen.radicale_passwort.get_secret_value(),
        einstellungen.radicale_kalender,
    )

    return Zustand(
        version=VERSION,
        datenbank=datenbank_ok,
        sprachmodell=await klient.bereit(),
        transkription=await transkriptionsklient.bereit(),
        kalender=kalender_ok,
        zeitplaner=planer.laeuft,
        modell=einstellungen.llama_modell,
    )
