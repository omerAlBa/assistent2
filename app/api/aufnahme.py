"""POST /v1/aufnahme: Audio hochladen, transkribieren, Aufgaben und Termine erkennen.

Phase 2, DoD-Punkte 1 bis 6. Ablauf synchron in einer Anfrage, keine externe Queue,
siehe HANDOFF.md Abschnitt 5. Die Anfrage dauert dadurch je nach Laenge des Diktats von
einigen Sekunden bis zu ein paar Minuten; die UI zeigt das an, siehe HANDOFF.md
Abschnitt 3, statt es zu verstecken.

Regel 4 ist hier zentral: das Roh-Audio und die normalisierte Zwischendatei werden in
jedem Fall geloescht, auch wenn Transkription oder Extraktion scheitern. Das erledigt
``app.audio.verarbeitung.temporaere_datei`` per ``finally``, nicht diese Datei selbst.

Kein Klartext-Logging von Transkript- oder Diktatinhalten, siehe Regel 9: alle
Protokollzeilen hier melden nur Zahlen, nie Text.
"""

import asyncio
import base64
import logging
import time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.audio.verarbeitung import NormalisierungsFehler, normalisiere, temporaere_datei
from app.config import Einstellungen
from app.db.models import Aeusserung, Aufgabe, Aufnahme, Notiz, Termin
from app.db.sitzung import sitzung as sitzung_abhaengigkeit
from app.extraktion.parser import ExtraktionsFehler, parse as parse_extraktion
from app.kalender import caldav
from app.llm.client import LlamaFehler, LlamaKlient
from app.llm.prompts import SYSTEM_EXTRAKTION
from app.stt.klient import SttFehler, SttKlient
from app.tts.piper import PiperFehler, PiperKlient

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["aufnahme"])

# Grenze fuer eine Sitzungsaufnahme. Bei typischer Opus-Bitrate deckt das mehrere
# Minuten Sprache ab, siehe HANDOFF.md Funktion 1.
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
TMP_VERZEICHNIS = Path("/tmp/punkt-aufnahmen")


class AufgabeAusgabe(BaseModel):
    text: str
    faellig_am: date | None


class TerminAusgabe(BaseModel):
    titel: str
    beginn: datetime
    ende: datetime | None
    kalender_geschrieben: bool


class AufnahmeAusgabe(BaseModel):
    aufnahme_id: int
    transkript: str
    transkriptions_latenz_ms: int
    aufgaben: list[AufgabeAusgabe]
    termine: list[TerminAusgabe]
    notizen: list[str]
    uebersprungene_eintraege: int
    bestaetigung_text: str
    bestaetigung_audio_base64: str | None
    gesamtdauer_ms: int


def _abhaengigkeiten(anfrage: Request) -> tuple[SttKlient, LlamaKlient, PiperKlient, Einstellungen]:
    zustand = anfrage.app.state
    return zustand.stt, zustand.llama, zustand.piper, zustand.einstellungen


def _bestaetigung_formulieren(anzahl_aufgaben: int, anzahl_termine: int, anzahl_notizen: int) -> str:
    teile: list[str] = []
    if anzahl_aufgaben:
        teile.append(f"{anzahl_aufgaben} Aufgabe{'n' if anzahl_aufgaben != 1 else ''}")
    if anzahl_termine:
        teile.append(f"{anzahl_termine} Termin{'e' if anzahl_termine != 1 else ''}")
    if anzahl_notizen:
        teile.append(f"{anzahl_notizen} Notiz{'en' if anzahl_notizen != 1 else ''}")
    if not teile:
        return "Ich habe nichts Auswertbares im Diktat gefunden."
    return "Erkannt: " + ", ".join(teile) + "."


@router.post("/aufnahme", response_model=AufnahmeAusgabe)
async def aufnahme_verarbeiten(
    anfrage: Request,
    audio: UploadFile,
    db: AsyncSession = Depends(sitzung_abhaengigkeit),
) -> AufnahmeAusgabe:
    stt, llama, piper, einstellungen = _abhaengigkeiten(anfrage)
    zeitzone = ZoneInfo(einstellungen.zeitzone)
    gesamt_beginn = time.monotonic()

    rohbytes = await audio.read()
    if not rohbytes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Keine Audiodaten empfangen.")
    if len(rohbytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Aufnahme zu gross, Grenze liegt bei {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    jetzt = datetime.now(zeitzone)
    aufnahme = Aufnahme(start=jetzt, status="aufgenommen")
    db.add(aufnahme)
    await db.flush()

    async with temporaere_datei(rohbytes, TMP_VERZEICHNIS, endung=".roh") as roh_pfad:
        normalisiert_pfad = roh_pfad.with_suffix(".wav")
        try:
            try:
                await normalisiere(roh_pfad, normalisiert_pfad)
                wav_bytes = normalisiert_pfad.read_bytes()
            except (NormalisierungsFehler, OSError) as fehler:
                await _als_fehler_markieren(db, aufnahme, zeitzone)
                _log.warning("Normalisierung fehlgeschlagen: %s", fehler)
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY, "Audioformat nicht verwertbar."
                ) from fehler

            try:
                transkript = await stt.transkribiere(wav_bytes)
            except SttFehler as fehler:
                await _als_fehler_markieren(db, aufnahme, zeitzone)
                _log.warning("Transkription fehlgeschlagen: %s", fehler)
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE, "Transkription nicht verfuegbar."
                ) from fehler
        finally:
            # Zusaetzlich zur Loeschung des Rohbytes durch temporaere_datei: die
            # normalisierte Zwischendatei ist ebenfalls Roh-Audio im Sinne von Regel 4
            # und darf unter keinem Ausgang liegen bleiben.
            normalisiert_pfad.unlink(missing_ok=True)
    # roh_pfad ist an dieser Stelle garantiert geloescht.

    aufnahme.status = "transkribiert"
    aufnahme.ende = datetime.now(zeitzone)
    aufnahme.dauer_s = (aufnahme.ende - aufnahme.start).total_seconds()
    aufnahme.geloescht_am = aufnahme.ende

    erste_aeusserung_id: int | None = None
    for segment in transkript.segmente:
        aeusserung = Aeusserung(
            aufnahme_id=aufnahme.id,
            text=segment.text,
            ts_start=segment.start,
            ts_ende=segment.ende,
            konfidenz=segment.konfidenz,
        )
        db.add(aeusserung)
        await db.flush()
        if erste_aeusserung_id is None:
            erste_aeusserung_id = aeusserung.id
    await db.commit()

    aufgaben_ausgabe: list[AufgabeAusgabe] = []
    termine_ausgabe: list[TerminAusgabe] = []
    notizen_ausgabe: list[str] = []
    uebersprungen = 0

    if transkript.text and erste_aeusserung_id is not None:
        ergebnis = None
        try:
            antwort = await llama.frage(
                frage=f"Bezugsdatum: {jetzt.date().isoformat()}\nDiktat: {transkript.text}",
                system=SYSTEM_EXTRAKTION,
                max_tokens=700,
                temperatur=0.1,
            )
            ergebnis = parse_extraktion(antwort.text, zeitzone)
        except (LlamaFehler, ExtraktionsFehler) as fehler:
            _log.warning("Extraktion fehlgeschlagen: %s", fehler)

        if ergebnis is not None:
            uebersprungen = ergebnis.uebersprungen

            for erkannt in ergebnis.aufgaben:
                db.add(
                    Aufgabe(
                        text=erkannt.text,
                        faellig_am=erkannt.faellig_am,
                        quelle_aeusserung_id=erste_aeusserung_id,
                    )
                )
                aufgaben_ausgabe.append(AufgabeAusgabe(text=erkannt.text, faellig_am=erkannt.faellig_am))

            for erkannt in ergebnis.termine:
                uid = caldav.leite_uid_ab(erste_aeusserung_id, erkannt.titel, erkannt.beginn)
                geschrieben = False
                try:
                    geschrieben = await caldav.schreibe_termin(
                        einstellungen.radicale_url,
                        einstellungen.radicale_nutzer,
                        einstellungen.radicale_passwort.get_secret_value(),
                        einstellungen.radicale_kalender,
                        uid,
                        erkannt.titel,
                        erkannt.beginn,
                        erkannt.ende,
                    )
                except httpx.HTTPError:
                    geschrieben = False
                db.add(
                    Termin(
                        titel=erkannt.titel,
                        beginn=erkannt.beginn,
                        ende=erkannt.ende,
                        caldav_uid=uid,
                        sync_status="geschrieben" if geschrieben else "fehler",
                        quelle_aeusserung_id=erste_aeusserung_id,
                    )
                )
                termine_ausgabe.append(
                    TerminAusgabe(
                        titel=erkannt.titel,
                        beginn=erkannt.beginn,
                        ende=erkannt.ende,
                        kalender_geschrieben=geschrieben,
                    )
                )

            for notiz_text in ergebnis.notizen:
                db.add(Notiz(text=notiz_text, aufgabe_id=None))
                notizen_ausgabe.append(notiz_text)

            await db.commit()

    bestaetigung_text = _bestaetigung_formulieren(
        len(aufgaben_ausgabe), len(termine_ausgabe), len(notizen_ausgabe)
    )
    bestaetigung_audio_base64: str | None = None
    if einstellungen.sollte_sprechen(jetzt):
        try:
            wav = await asyncio.to_thread(piper.spreche, bestaetigung_text)
            bestaetigung_audio_base64 = base64.b64encode(wav).decode("ascii")
        except PiperFehler as fehler:
            _log.warning("Sprachausgabe der Bestaetigung fehlgeschlagen: %s", fehler)

    return AufnahmeAusgabe(
        aufnahme_id=aufnahme.id,
        transkript=transkript.text,
        transkriptions_latenz_ms=transkript.latenz_ms,
        aufgaben=aufgaben_ausgabe,
        termine=termine_ausgabe,
        notizen=notizen_ausgabe,
        uebersprungene_eintraege=uebersprungen,
        bestaetigung_text=bestaetigung_text,
        bestaetigung_audio_base64=bestaetigung_audio_base64,
        gesamtdauer_ms=int((time.monotonic() - gesamt_beginn) * 1000),
    )


async def _als_fehler_markieren(db: AsyncSession, aufnahme: Aufnahme, zeitzone: ZoneInfo) -> None:
    aufnahme.status = "fehler"
    aufnahme.geloescht_am = datetime.now(zeitzone)
    await db.commit()
