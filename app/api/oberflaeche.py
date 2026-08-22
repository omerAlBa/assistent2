"""Routen der Web-Oberflaeche.

Die Oberflaeche funktioniert ohne JavaScript: das Formular ist ein normales
POST-Formular und liefert dann die vollstaendige Seite zurueck. Ist HTMX vorhanden,
wird nur der Antwortteil ausgetauscht. Damit haengt die Bedienbarkeit nicht daran, dass
htmx.min.js lokal vorliegt, siehe app/ui/static/HERKUNFT.md.

Die Verarbeitungsdauer wird immer angezeigt und nicht versteckt, siehe HANDOFF.md
Abschnitt 3.
"""

import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse

from app.api.abhaengigkeiten import konfiguration, llama
from app.config import Einstellungen
from app.llm.client import LlamaFehler, LlamaKlient
from app.ui import vorlagen

_log = logging.getLogger(__name__)

router = APIRouter(tags=["oberflaeche"], include_in_schema=False)


@router.get("/", response_class=HTMLResponse)
async def start(anfrage: Request, einstellungen: Einstellungen = Depends(konfiguration)) -> HTMLResponse:
    return vorlagen.TemplateResponse(
        anfrage,
        "index.html",
        {"modell": einstellungen.llama_modell, "max_zeichen": einstellungen.frage_max_zeichen},
    )


@router.post("/frage", response_class=HTMLResponse)
async def frage_stellen(
    anfrage: Request,
    frage: str = Form(default=""),
    klient: LlamaKlient = Depends(llama),
    einstellungen: Einstellungen = Depends(konfiguration),
) -> HTMLResponse:
    text = frage.strip()
    ergebnis: dict[str, object] = {
        "modell": einstellungen.llama_modell,
        "max_zeichen": einstellungen.frage_max_zeichen,
    }

    if not text:
        ergebnis["fehler"] = "Bitte eine Frage eingeben."
    elif len(text) > einstellungen.frage_max_zeichen:
        ergebnis["fehler"] = (
            f"Die Frage ist zu lang. Erlaubt sind {einstellungen.frage_max_zeichen} Zeichen."
        )
    else:
        try:
            antwort = await klient.frage(text)
        except LlamaFehler as fehler:
            _log.warning("Sprachmodell nicht verfuegbar: %s", fehler)
            ergebnis["fehler"] = "Das Sprachmodell antwortet nicht. Zustand siehe Fusszeile."
        else:
            if antwort.text:
                ergebnis["antwort"] = antwort.text
                ergebnis["latenz_ms"] = antwort.latenz_ms
                ergebnis["tokens_pro_s"] = antwort.tokens_pro_s
                ergebnis["modell"] = antwort.modell
            else:
                ergebnis["fehler"] = "Das Sprachmodell hat nichts Verwertbares geliefert."

    # Mit HTMX wird nur der Antwortteil ersetzt, ohne HTMX die ganze Seite neu geliefert.
    if anfrage.headers.get("HX-Request") == "true":
        return vorlagen.TemplateResponse(anfrage, "teile/antwort.html", ergebnis)
    return vorlagen.TemplateResponse(anfrage, "index.html", ergebnis)
