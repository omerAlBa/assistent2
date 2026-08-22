"""Extraktion von Aufgaben, Terminen und Notizen aus der LLM-JSON-Ausgabe.

Das Sprachmodell liefert manchmal ein einzelnes fehlerhaftes Element in einer sonst
gueltigen Liste, etwa einen Termin ohne auswertbares Datum. Ein einzelnes kaputtes
Element darf nicht die ganze Extraktion verwerfen, deshalb wird jedes Element einzeln
geprueft und ein fehlerhaftes uebersprungen statt die Funktion abbrechen zu lassen.

Naive lokale Zeit wird nie weitergereicht, siehe HANDOFF.md 12.6: ein Zeitpunkt ohne
Zeitzonenangabe in der Modellausgabe wird mit der konfigurierten Zeitzone versehen,
nicht unveraendert durchgereicht.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

_log = logging.getLogger(__name__)


class ExtraktionsFehler(RuntimeError):
    """Die Modellausgabe war insgesamt kein auswertbares JSON-Objekt."""


@dataclass(frozen=True)
class ErkannteAufgabe:
    text: str
    faellig_am: date | None


@dataclass(frozen=True)
class ErkannterTermin:
    titel: str
    beginn: datetime
    ende: datetime | None


@dataclass
class ExtraktionsErgebnis:
    aufgaben: list[ErkannteAufgabe] = field(default_factory=list)
    termine: list[ErkannterTermin] = field(default_factory=list)
    notizen: list[str] = field(default_factory=list)
    uebersprungen: int = 0


def _datum(wert: object) -> date | None:
    if not wert or not isinstance(wert, str):
        return None
    try:
        return date.fromisoformat(wert)
    except ValueError:
        return None


def _zeitpunkt(wert: object, zeitzone: ZoneInfo) -> datetime | None:
    if not wert or not isinstance(wert, str):
        return None
    try:
        roh = datetime.fromisoformat(wert)
    except ValueError:
        return None
    if roh.tzinfo is None:
        roh = roh.replace(tzinfo=zeitzone)
    return roh


def parse(rohtext: str, zeitzone: ZoneInfo) -> ExtraktionsErgebnis:
    """LLM-Antworttext in ein ExtraktionsErgebnis umwandeln.

    Wirft ExtraktionsFehler nur, wenn ueberhaupt kein JSON-Objekt vorliegt. Einzelne
    fehlerhafte Eintraege innerhalb eines gueltigen Objekts werden gezaehlt und
    uebersprungen, siehe Modulbeschreibung.
    """
    if not rohtext.strip():
        raise ExtraktionsFehler("Leere Modellausgabe")
    try:
        daten = json.loads(rohtext)
    except ValueError as fehler:
        raise ExtraktionsFehler(f"Kein gueltiges JSON: {fehler}") from fehler
    if not isinstance(daten, dict):
        raise ExtraktionsFehler("JSON ist kein Objekt")

    ergebnis = ExtraktionsErgebnis()

    for roh in daten.get("aufgaben") or []:
        if not isinstance(roh, dict) or not roh.get("text"):
            ergebnis.uebersprungen += 1
            continue
        ergebnis.aufgaben.append(
            ErkannteAufgabe(text=str(roh["text"]).strip(), faellig_am=_datum(roh.get("faellig_am")))
        )

    for roh in daten.get("termine") or []:
        if not isinstance(roh, dict) or not roh.get("titel"):
            ergebnis.uebersprungen += 1
            continue
        beginn = _zeitpunkt(roh.get("beginn"), zeitzone)
        if beginn is None:
            ergebnis.uebersprungen += 1
            continue
        ende = _zeitpunkt(roh.get("ende"), zeitzone)
        if ende is not None and ende < beginn:
            # Unplausibel, lieber ohne Ende speichern als ein falsches Ende.
            ende = None
        ergebnis.termine.append(ErkannterTermin(titel=str(roh["titel"]).strip(), beginn=beginn, ende=ende))

    for roh in daten.get("notizen") or []:
        if isinstance(roh, str) and roh.strip():
            ergebnis.notizen.append(roh.strip())
        elif roh:
            ergebnis.uebersprungen += 1

    if ergebnis.uebersprungen:
        _log.info("Extraktion: %d Eintraege uebersprungen", ergebnis.uebersprungen)

    return ergebnis
