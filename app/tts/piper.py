"""Sprachausgabe ueber Piper.

Laeuft im Anwendungsprozess, nicht als eigener Dienst: Piper ist leichtgewichtig und im
RAM-Budget aus HANDOFF.md 3.1 der Zeile "FastAPI, APScheduler, Piper" zugeordnet, nicht
der Whisper-Zeile, siehe ADR-0006.

Die Stimme wird im Wartungsfenster geladen wie ein Sprachmodell, siehe
deploy/models/download.sh und deploy/models/HASHES. Kein Nachladen zur Laufzeit,
Regel 1 und Regel 3.

Hinweis: Die Signatur von ``PiperVoice.load`` und ``.synthesize`` wurde ohne
Netzzugang gegen die Dokumentation des piper-tts-Pakets geschrieben und ist nicht
gegen eine installierte Version geprueft. Im Wartungsfenster gegen die tatsaechlich
installierte Fassung verifizieren, siehe requirements.lock.
"""

import io
import logging
import wave

_log = logging.getLogger(__name__)


class PiperFehler(RuntimeError):
    """Die Stimme konnte nicht geladen werden oder die Synthese ist gescheitert."""


class PiperKlient:
    def __init__(self, modell_pfad: str) -> None:
        try:
            from piper import PiperVoice
        except ImportError as fehler:
            raise PiperFehler("Paket piper-tts ist nicht installiert") from fehler

        try:
            self._stimme = PiperVoice.load(modell_pfad)
        except (OSError, ValueError) as fehler:
            raise PiperFehler(f"Piper-Stimme nicht ladbar: {fehler}") from fehler

    def spreche(self, text: str) -> bytes:
        """Text in WAV-Bytes umwandeln.

        Blockierend und CPU-gebunden. Aufrufer in async-Code muessen dies ueber
        ``asyncio.to_thread`` ausfuehren, sonst blockiert es den einzigen
        Uvicorn-Prozess, siehe ADR-0005.
        """
        text = text.strip()
        if not text:
            raise PiperFehler("Leerer Text kann nicht gesprochen werden")
        try:
            puffer = io.BytesIO()
            with wave.open(puffer, "wb") as wav_datei:
                self._stimme.synthesize(text, wav_datei)
            return puffer.getvalue()
        except Exception as fehler:  # noqa: BLE001 - Synthesefehler sind vielfaeltig, alle fuehren zu PiperFehler
            raise PiperFehler(f"Sprachsynthese fehlgeschlagen: {fehler}") from fehler
