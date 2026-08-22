"""POST /v1/frage: Text rein, Antwort raus.

Definition of Done Phase 1, Punkt 10. Die gemessene Latenz steht im Protokoll und
zusaetzlich in der Antwort, damit die UI sie anzeigen kann statt sie zu verstecken,
siehe HANDOFF.md Abschnitt 3.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.abhaengigkeiten import konfiguration, llama
from app.config import Einstellungen
from app.llm.client import LlamaFehler, LlamaKlient

_log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["frage"])


class FrageEingabe(BaseModel):
    frage: str = Field(min_length=1, description="Die Frage in deutscher Sprache")


class FrageAusgabe(BaseModel):
    antwort: str
    latenz_ms: int
    tokens_pro_s: float | None
    modell: str


@router.post("/frage", response_model=FrageAusgabe)
async def stelle_frage(
    eingabe: FrageEingabe,
    klient: LlamaKlient = Depends(llama),
    einstellungen: Einstellungen = Depends(konfiguration),
) -> FrageAusgabe:
    frage = eingabe.frage.strip()
    if not frage:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Die Frage ist leer.",
        )
    if len(frage) > einstellungen.frage_max_zeichen:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"Die Frage ist zu lang. Erlaubt sind {einstellungen.frage_max_zeichen} "
                "Zeichen. Auf dieser Hardware wuerde eine laengere Frage sehr lange rechnen."
            ),
        )

    try:
        antwort = await klient.frage(frage)
    except LlamaFehler as fehler:
        _log.warning("Sprachmodell nicht verfuegbar: %s", fehler)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Das Sprachmodell antwortet nicht.",
        ) from fehler

    if not antwort.text:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Das Sprachmodell hat nichts Verwertbares geliefert.",
        )

    return FrageAusgabe(
        antwort=antwort.text,
        latenz_ms=antwort.latenz_ms,
        tokens_pro_s=antwort.tokens_pro_s,
        modell=antwort.modell,
    )
