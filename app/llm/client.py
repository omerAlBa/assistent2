"""Klient fuer den llama.cpp-Server.

Der Server bietet eine OpenAI-kompatible Schnittstelle. Angesprochen wird ausschliesslich
die lokale Adresse im internen Compose-Netz, siehe Regel 1.

Protokolliert werden nur Laengen und Zeiten, niemals Frage- oder Antworttext, siehe
Regel 9 und app/protokollierung.py.
"""

import logging
import time
from dataclasses import dataclass

import httpx

from app.llm.prompts import SYSTEM_ANTWORT, bereinige_modellausgabe
from app.protokollierung import zusammenfassung

_log = logging.getLogger(__name__)


class LlamaFehler(RuntimeError):
    """Der Sprachmodellserver hat nicht oder nicht verwertbar geantwortet."""


@dataclass(frozen=True)
class Antwort:
    text: str
    latenz_ms: int
    modell: str
    tokens_prompt: int | None = None
    tokens_antwort: int | None = None

    @property
    def tokens_pro_s(self) -> float | None:
        if not self.tokens_antwort or self.latenz_ms <= 0:
            return None
        return round(self.tokens_antwort / (self.latenz_ms / 1000), 2)


class LlamaKlient:
    def __init__(self, basis_url: str, modell: str, zeitgrenze_s: float = 180.0) -> None:
        self._modell = modell
        self._klient = httpx.AsyncClient(
            base_url=basis_url.rstrip("/"),
            timeout=httpx.Timeout(connect=5.0, read=zeitgrenze_s, write=10.0, pool=5.0),
            # Kein Umleitungsverfolgen, es gibt genau einen lokalen Server.
            follow_redirects=False,
        )

    async def schliessen(self) -> None:
        await self._klient.aclose()

    async def bereit(self) -> bool:
        """Wahr, wenn der Server antwortet und ein Modell geladen hat."""
        try:
            antwort = await self._klient.get("/health", timeout=5.0)
        except httpx.HTTPError as fehler:
            _log.warning("llama nicht erreichbar: %s", type(fehler).__name__)
            return False
        return antwort.status_code == 200

    async def frage(
        self,
        frage: str,
        system: str = SYSTEM_ANTWORT,
        max_tokens: int = 512,
        temperatur: float = 0.3,
    ) -> Antwort:
        """Eine Frage stellen und die bereinigte Antwort zurueckgeben.

        Kein Streaming in Phase 1: die Latenz wird gemessen und angezeigt, nicht
        versteckt, siehe HANDOFF.md Abschnitt 3.
        """
        nutzlast = {
            "model": self._modell,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": frage},
            ],
            "max_tokens": max_tokens,
            "temperature": temperatur,
            "stream": False,
        }

        beginn = time.monotonic()
        try:
            rohantwort = await self._klient.post("/v1/chat/completions", json=nutzlast)
            rohantwort.raise_for_status()
        except httpx.TimeoutException as fehler:
            raise LlamaFehler("Zeitgrenze beim Sprachmodell ueberschritten") from fehler
        except httpx.HTTPError as fehler:
            raise LlamaFehler(f"Sprachmodell nicht erreichbar: {type(fehler).__name__}") from fehler
        latenz_ms = int((time.monotonic() - beginn) * 1000)

        try:
            daten = rohantwort.json()
            rohtext = daten["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as fehler:
            raise LlamaFehler("Antwort des Sprachmodells nicht verwertbar") from fehler

        verbrauch = daten.get("usage") or {}
        antwort = Antwort(
            text=bereinige_modellausgabe(rohtext),
            latenz_ms=latenz_ms,
            modell=daten.get("model") or self._modell,
            tokens_prompt=verbrauch.get("prompt_tokens"),
            tokens_antwort=verbrauch.get("completion_tokens"),
        )

        _log.info(
            "frage beantwortet: frage %s, antwort %s, latenz %d ms, tokens/s %s",
            zusammenfassung(frage),
            zusammenfassung(antwort.text),
            antwort.latenz_ms,
            antwort.tokens_pro_s if antwort.tokens_pro_s is not None else "unbekannt",
        )
        return antwort
