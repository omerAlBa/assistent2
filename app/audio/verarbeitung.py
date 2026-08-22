"""Temporaere Ablage und Normalisierung von hochgeladenem Audio.

Regel 4 verbietet, Roh-Audio zu persistieren. ``temporaere_datei`` ist die einzige
Stelle, an der Roh-Audio auf die Platte geschrieben wird, und garantiert die Loeschung
in einem ``finally``, unabhaengig davon, ob die Verarbeitung erfolgreich war oder eine
Ausnahme geworfen hat. Jeder Aufrufer muss diesen Kontextmanager benutzen, nie selbst
``write_bytes`` auf ein dauerhaftes Verzeichnis aufrufen.

Die Normalisierung existiert wegen HANDOFF.md 12.3: MediaRecorder liefert je nach
Browser Opus in WebM oder Ogg. Statt sich auf die Format-Erkennung des
Transkriptionsdienstes zu verlassen, wird serverseitig immer auf 16 kHz Mono WAV
umgewandelt, bevor das Audio den Dienst erreicht.
"""

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

_log = logging.getLogger(__name__)


class NormalisierungsFehler(RuntimeError):
    """ffmpeg konnte die Datei nicht in das Zielformat wandeln."""


@contextlib.asynccontextmanager
async def temporaere_datei(
    rohbytes: bytes, verzeichnis: Path, endung: str = ".bin"
) -> AsyncIterator[Path]:
    """Bytes in eine Datei mit zufaelligem Namen schreiben, danach immer loeschen.

    Der zufaellige Name verhindert, dass zwei gleichzeitige Anfragen sich eine Datei
    teilen. Die Loeschung im ``finally`` gilt auch dann, wenn im ``with``-Block eine
    Ausnahme auftritt.
    """
    verzeichnis.mkdir(parents=True, exist_ok=True)
    pfad = verzeichnis / f"{uuid.uuid4().hex}{endung}"
    pfad.write_bytes(rohbytes)
    try:
        yield pfad
    finally:
        pfad.unlink(missing_ok=True)


async def normalisiere(quelle: Path, ziel: Path, zeitgrenze_s: float = 60.0) -> None:
    """Beliebiges Audioformat nach 16 kHz Mono WAV wandeln.

    Wirft NormalisierungsFehler bei nicht-null Ruecksprungwert oder Zeitueberschreitung.
    Die Zieldatei zu loeschen bleibt Aufgabe des Aufrufers, siehe ``temporaere_datei``.
    """
    prozess = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-y",
        "-i",
        str(quelle),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-f",
        "wav",
        str(ziel),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(prozess.communicate(), timeout=zeitgrenze_s)
    except TimeoutError as fehler:
        prozess.kill()
        await prozess.wait()
        raise NormalisierungsFehler("Zeitgrenze bei der Audio-Normalisierung ueberschritten") from fehler

    if prozess.returncode != 0:
        # stderr kann Dateipfade enthalten, aber keine Audioinhalte. Nur die
        # Fehlerzeile wird protokolliert, nicht der volle Ausgabepuffer.
        letzte_zeile = stderr.decode(errors="replace").strip().splitlines()[-1:] or [""]
        raise NormalisierungsFehler(
            f"ffmpeg beendet mit Code {prozess.returncode}: {letzte_zeile[0]}"
        )
