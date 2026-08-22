"""Klient fuer den Transkriptionsdienst.

Eigener Dienst statt Whisper im Anwendungscontainer, siehe ADR-0006: eigene
Speichergrenze, eigener Neustart ohne den Rest des Stacks anzufassen, dieselbe
Bauweise wie llama und radicale.

Protokolliert werden nur Segmentzahl und Latenz, niemals Transkriptinhalte, siehe
Regel 9.
"""

import logging
import time
from dataclasses import dataclass

import httpx

_log = logging.getLogger(__name__)


class SttFehler(RuntimeError):
    """Der Transkriptionsdienst hat nicht oder nicht verwertbar geantwortet."""


@dataclass(frozen=True)
class Segment:
    text: str
    start: float
    ende: float
    konfidenz: float | None


@dataclass(frozen=True)
class Transkript:
    segmente: list[Segment]
    latenz_ms: int

    @property
    def text(self) -> str:
        return " ".join(segment.text for segment in self.segmente).strip()


class SttKlient:
    def __init__(self, basis_url: str, zeitgrenze_s: float = 120.0) -> None:
        self._klient = httpx.AsyncClient(
            base_url=basis_url.rstrip("/"),
            timeout=httpx.Timeout(connect=5.0, read=zeitgrenze_s, write=30.0, pool=5.0),
            follow_redirects=False,
        )

    async def schliessen(self) -> None:
        await self._klient.aclose()

    async def bereit(self) -> bool:
        try:
            antwort = await self._klient.get("/health", timeout=5.0)
        except httpx.HTTPError as fehler:
            _log.warning("STT-Dienst nicht erreichbar: %s", type(fehler).__name__)
            return False
        return antwort.status_code == 200

    async def transkribiere(self, wav_bytes: bytes) -> Transkript:
        """Bereits normalisiertes 16-kHz-Mono-WAV transkribieren."""
        beginn = time.monotonic()
        try:
            antwort = await self._klient.post(
                "/transkribiere",
                content=wav_bytes,
                headers={"Content-Type": "audio/wav"},
            )
            antwort.raise_for_status()
        except httpx.TimeoutException as fehler:
            raise SttFehler("Zeitgrenze bei der Transkription ueberschritten") from fehler
        except httpx.HTTPError as fehler:
            raise SttFehler(f"STT-Dienst nicht erreichbar: {type(fehler).__name__}") from fehler
        latenz_ms = int((time.monotonic() - beginn) * 1000)

        try:
            daten = antwort.json()
            segmente = [
                Segment(
                    text=eintrag["text"],
                    start=eintrag["start"],
                    ende=eintrag["ende"],
                    konfidenz=eintrag.get("konfidenz"),
                )
                for eintrag in daten["segmente"]
            ]
        except (ValueError, KeyError, TypeError) as fehler:
            raise SttFehler("Antwort des STT-Dienstes nicht verwertbar") from fehler

        _log.info("transkribiert: %d segmente, latenz %d ms", len(segmente), latenz_ms)
        return Transkript(segmente=segmente, latenz_ms=latenz_ms)
