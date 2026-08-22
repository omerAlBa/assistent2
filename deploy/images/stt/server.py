"""Minimaler Transkriptionsdienst.

Eigener Dienst statt Whisper im Anwendungscontainer, siehe ADR-0006: eigene
Speichergrenze, eigener Neustart ohne den Rest des Stacks anzufassen, dieselbe
Bauweise wie llama und radicale.

Kein Klartext-Logging von Transkriptinhalten, siehe Regel 9 im Hauptprojekt: dieser
Dienst protokolliert nur Segmentzahl und Dauer.

Nimmt ausschliesslich bereits normalisiertes 16-kHz-Mono-WAV entgegen. Die
Format-Normalisierung (HANDOFF.md 12.3, MediaRecorder liefert je nach Browser Opus in
WebM oder Ogg) geschieht bewusst im Anwendungscontainer, nicht hier: dieser Dienst soll
nicht von Browser-Eigenheiten abhaengen.
"""

import io
import logging
import os
import time

from faster_whisper import WhisperModel
from fastapi import FastAPI, Request, Response

logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(message)s")
_log = logging.getLogger("stt")

MODELL_PFAD = os.environ["WHISPER_MODELL_PFAD"]
COMPUTE_TYPE = os.environ.get("WHISPER_COMPUTE_TYPE", "int8")
THREADS = int(os.environ.get("WHISPER_THREADS", "4"))
SPRACHE = "de"
# Domain-Prompt gegen falsche Interpunktion in freier deutscher Rede, siehe
# HANDOFF.md 12.5.
PROMPT = (
    "Diktat auf Deutsch mit Terminen, Aufgaben und Notizen. "
    "Korrekte Gross- und Kleinschreibung, Satzzeichen nach Sinn."
)

app = FastAPI()
modell: WhisperModel | None = None


@app.on_event("startup")
def laden() -> None:
    global modell
    _log.info("lade Modell aus %s, compute_type=%s, threads=%d", MODELL_PFAD, COMPUTE_TYPE, THREADS)
    modell = WhisperModel(MODELL_PFAD, device="cpu", compute_type=COMPUTE_TYPE, cpu_threads=THREADS)
    _log.info("Modell geladen")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok" if modell is not None else "laedt"}


@app.post("/transkribiere")
async def transkribiere(anfrage: Request) -> dict | Response:
    if modell is None:
        return Response(status_code=503, content="Modell noch nicht geladen")

    rohbytes = await anfrage.body()
    beginn = time.monotonic()
    segmente_iter, info = modell.transcribe(
        io.BytesIO(rohbytes),
        language=SPRACHE,
        initial_prompt=PROMPT,
        vad_filter=True,
    )
    segmente = [
        {
            "text": segment.text.strip(),
            "start": segment.start,
            "ende": segment.end,
            "konfidenz": (
                round(pow(2.718281828, segment.avg_logprob), 4)
                if segment.avg_logprob is not None
                else None
            ),
        }
        for segment in segmente_iter
    ]
    dauer_ms = int((time.monotonic() - beginn) * 1000)
    _log.info(
        "transkribiert: %d segmente, %d ms, sprachwahrscheinlichkeit %.2f",
        len(segmente),
        dauer_ms,
        getattr(info, "language_probability", 0.0),
    )
    return {"segmente": segmente}
