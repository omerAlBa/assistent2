"""Konfiguration aus der Umgebung.

Alle Werte kommen aus /etc/punkt/punkt.env, das der Container ueber env_file erhaelt.
Es gibt bewusst keine Vorgabewerte fuer Zugangsdaten, Pfade oder Namen: ein fehlender
Wert muss den Start abbrechen und darf nicht durch einen Platzhalter ersetzt werden,
siehe HANDOFF.md Abschnitt 11.
"""

from datetime import datetime, time
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Der Port im Container ist fest. PUNKT_PORT und PUNKT_BIND_ADRESSE aus punkt.env
# betreffen ausschliesslich die Veroeffentlichung durch Compose auf der VM.
CONTAINER_PORT = 8443


class Einstellungen(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=False,
        extra="ignore",
    )

    # Datenbank
    datenbank_url: str

    # Sprachmodell
    llama_url: str = "http://llama:8080"
    llama_modell: str
    llama_zeitgrenze_s: float = 180.0

    # Kalender
    radicale_url: str = "http://radicale:5232"
    radicale_kalender: str
    radicale_nutzer: str
    radicale_passwort: SecretStr

    # Transkription, eigener Dienst, siehe ADR-0006.
    stt_url: str = "http://stt:8090"
    stt_zeitgrenze_s: float = 120.0

    # Sprachausgabe, laeuft im Anwendungsprozess, siehe ADR-0006 und HANDOFF.md 3.1.
    piper_stimme_pfad: Path

    # TLS, gegenseitige Authentisierung. Siehe deploy/tls/erzeuge-zertifikate.sh.
    punkt_tls_zertifikat: Path
    punkt_tls_schluessel: Path
    punkt_tls_ca: Path

    # Ruhezeiten. In Phase 1 nur eingelesen, wirksam ab Phase 2.
    ruhezeit_von: time = time(22, 0)
    ruhezeit_bis: time = time(7, 0)

    zeitzone: str = "Europe/Berlin"
    protokoll_stufe: str = "INFO"

    # Laengengrenze fuer eine Frage. Schutz vor versehentlich eingefuegten Textwaenden,
    # die auf dieser Hardware minutenlang rechnen wuerden.
    frage_max_zeichen: int = Field(default=4000, ge=1, le=20000)

    @field_validator("datenbank_url")
    @classmethod
    def _treiber_pruefen(cls, wert: str) -> str:
        if not wert.startswith("postgresql+psycopg://"):
            raise ValueError(
                "DATENBANK_URL muss mit postgresql+psycopg:// beginnen, "
                "der asynchrone Betrieb haengt am psycopg-Treiber"
            )
        return wert

    @field_validator("punkt_tls_zertifikat", "punkt_tls_schluessel", "punkt_tls_ca", "piper_stimme_pfad")
    @classmethod
    def _datei_vorhanden(cls, wert: Path) -> Path:
        if not wert.is_file():
            raise ValueError(f"Datei fehlt: {wert}")
        return wert

    def ist_ruhezeit(self, jetzt: time) -> bool:
        """Wahr, wenn zu diesem Zeitpunkt keine Ansage erfolgen darf.

        Das Fenster darf ueber Mitternacht gehen, der Normalfall ist genau das.
        """
        if self.ruhezeit_von == self.ruhezeit_bis:
            return False
        if self.ruhezeit_von < self.ruhezeit_bis:
            return self.ruhezeit_von <= jetzt < self.ruhezeit_bis
        return jetzt >= self.ruhezeit_von or jetzt < self.ruhezeit_bis

    def sollte_sprechen(self, jetzt: datetime) -> bool:
        """Wahr, wenn zu diesem Zeitpunkt eine Sprachausgabe erfolgen darf.

        Buendelt die Zeitzonen-Behandlung an einer Stelle, damit Aufrufer nicht selbst
        ``timetz().replace(tzinfo=None)`` wiederholen und dabei Fehler machen koennen.
        """
        return not self.ist_ruhezeit(jetzt.timetz().replace(tzinfo=None))


@lru_cache(maxsize=1)
def einstellungen() -> Einstellungen:
    """Einstellungen einmal lesen und behalten. Wirft beim Start, wenn etwas fehlt."""
    return Einstellungen()
