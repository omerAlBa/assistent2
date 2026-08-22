"""Protokollierung mit Inhaltssperre.

Regel 9 verbietet Klartext-Protokollierung von Transkript- und Frageinhalten. Verlassen
kann man sich dabei nicht auf Disziplin allein, deshalb zwei Massnahmen:

1. ``zusammenfassung`` liefert eine inhaltsfreie Beschreibung eines Textes. Wo etwas
   ueber einen Text protokolliert werden soll, wird diese Funktion benutzt.
2. ``InhaltsSperre`` ist eine Notbremse im Protokollpfad: sie entfernt Zeilenumbrueche
   und Steuerzeichen und kuerzt lange Meldungen. Damit wird ein versehentlich
   durchgereichter Transkriptblock nicht vollstaendig in das Journal geschrieben.

Massnahme 2 ersetzt Massnahme 1 nicht. Sie begrenzt nur den Schaden.
"""

import logging
import re
import sys

MELDUNG_MAX_ZEICHEN = 500
_STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def zusammenfassung(text: str) -> str:
    """Inhaltsfreie Beschreibung eines Textes fuer das Protokoll.

    Gibt niemals Teile des Textes zurueck, auch keine gekuerzten.
    """
    zeichen = len(text)
    woerter = len(text.split())
    return f"{zeichen} zeichen, {woerter} woerter"


class InhaltsSperre(logging.Filter):
    """Kuerzt und entschaerft Protokollmeldungen. Siehe Modulbeschreibung."""

    def __init__(self, max_zeichen: int = MELDUNG_MAX_ZEICHEN) -> None:
        super().__init__()
        self.max_zeichen = max_zeichen

    def filter(self, record: logging.LogRecord) -> bool:
        meldung = record.getMessage()
        bereinigt = _STEUERZEICHEN.sub("", meldung).replace("\n", " ").replace("\r", " ")
        if len(bereinigt) > self.max_zeichen:
            bereinigt = bereinigt[: self.max_zeichen] + " [gekuerzt]"
        record.msg = bereinigt
        record.args = ()
        return True


def einrichten(stufe: str = "INFO") -> None:
    """Protokollierung einrichten. Ausgabe nach stdout, das Journal sammelt sie ein."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    handler.addFilter(InhaltsSperre())

    wurzel = logging.getLogger()
    wurzel.handlers = [handler]
    wurzel.setLevel(stufe.upper())

    # Uvicorn bringt eigene Handler mit, die die Sperre umgehen wuerden.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        protokoll = logging.getLogger(name)
        protokoll.handlers = []
        protokoll.propagate = True

    # Der Zugriffsprotokollierer schreibt vollstaendige Pfade. Fragen werden per POST
    # im Koerper uebergeben, nicht im Pfad, damit ist das unkritisch. Bleibt auf INFO.
    logging.getLogger("httpx").setLevel("WARNING")
    logging.getLogger("apscheduler").setLevel("INFO")
