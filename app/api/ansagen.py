"""Zustellung von Ansagen: live per SSE, sonst zum Nachholen, siehe ADR-0011.

Ausgeloest werden Ansagen nur vom Zeitplaner (Tagesplan, Tageszusammenfassung), nicht
von Bestaetigungen nach einem Diktat: die laufen direkt als Teil der Antwort auf
POST /v1/aufnahme.

Kein Autoplay der Audiodateien im Browser: die meisten Browser blockieren Ton ohne
vorausgehende Nutzerinteraktion. Die UI zeigt einen Abspiel-Knopf statt automatisch
zu starten, siehe app/ui/static/recorder.js.
"""

import asyncio
import base64
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Ansage
from app.db.sitzung import sitzung as sitzung_abhaengigkeit

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/ansagen", tags=["ansagen"])

# Haelt die Verbindung durch Proxys und Browser-Zeitgrenzen hindurch offen, auch wenn
# lange keine echte Ansage kommt.
HERZSCHLAG_INTERVALL_S = 20.0


class AnsageAusgabe(BaseModel):
    id: int
    art: str
    text: str
    audio_base64: str | None
    erstellt_am: str


def _verteiler(anfrage: Request):
    return anfrage.app.state.ansage_verteiler


@router.get("/strom")
async def ansagen_strom(anfrage: Request) -> StreamingResponse:
    verteiler = _verteiler(anfrage)
    warteschlange = verteiler.abonnieren()

    async def ereignisse():
        try:
            while True:
                if await anfrage.is_disconnected():
                    break
                try:
                    ansage_id = await asyncio.wait_for(
                        warteschlange.get(), timeout=HERZSCHLAG_INTERVALL_S
                    )
                    yield f"data: {ansage_id}\n\n"
                except TimeoutError:
                    yield ": herzschlag\n\n"
        finally:
            verteiler.abbestellen(warteschlange)

    return StreamingResponse(
        ereignisse(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/unabgeholt", response_model=list[AnsageAusgabe])
async def unabgeholte_ansagen(
    db: AsyncSession = Depends(sitzung_abhaengigkeit),
) -> list[AnsageAusgabe]:
    ergebnis = await db.execute(
        select(Ansage).where(Ansage.abgeholt_am.is_(None)).order_by(Ansage.erstellt_am)
    )
    return [_zu_ausgabe(zeile) for zeile in ergebnis.scalars()]


@router.get("/{ansage_id}", response_model=AnsageAusgabe)
async def einzelne_ansage(
    ansage_id: int, db: AsyncSession = Depends(sitzung_abhaengigkeit)
) -> AnsageAusgabe:
    zeile = await db.get(Ansage, ansage_id)
    if zeile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ansage nicht gefunden.")
    return _zu_ausgabe(zeile)


@router.post("/{ansage_id}/abgeholt")
async def als_abgeholt_markieren(
    ansage_id: int, db: AsyncSession = Depends(sitzung_abhaengigkeit)
) -> dict[str, str]:
    zeile = await db.get(Ansage, ansage_id)
    if zeile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ansage nicht gefunden.")
    if zeile.abgeholt_am is None:
        zeile.abgeholt_am = datetime.now(zeile.erstellt_am.tzinfo)
        await db.commit()
    return {"status": "ok"}


def _zu_ausgabe(zeile: Ansage) -> AnsageAusgabe:
    return AnsageAusgabe(
        id=zeile.id,
        art=zeile.art,
        text=zeile.text,
        audio_base64=base64.b64encode(zeile.audio).decode("ascii") if zeile.audio else None,
        erstellt_am=zeile.erstellt_am.isoformat(),
    )
