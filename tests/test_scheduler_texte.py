"""Formulierung von Tagesplan und Tageszusammenfassung.

Beide Funktionen sind bewusst deterministisch und ohne Sprachmodell, siehe
app/scheduler/jobs.py: ADR-0003 ist noch offen, die Qualitaet der kleinen Modellstufe
bei freier Formulierung ist noch nicht bewertet.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.db.models import Aufgabe, Termin
from app.scheduler.jobs import _tagesplan_text, _tageszusammenfassung_text

BERLIN = ZoneInfo("Europe/Berlin")


def _aufgabe(text: str) -> Aufgabe:
    return Aufgabe(text=text, faellig_am=date(2026, 8, 26))


def _termin(titel: str, stunde: int, minute: int) -> Termin:
    return Termin(
        titel=titel,
        beginn=datetime(2026, 8, 26, stunde, minute, tzinfo=BERLIN),
        caldav_uid=f"test-{titel}",
    )


def test_tagesplan_ohne_eintraege():
    text = _tagesplan_text([], [])
    assert "keine Termine" in text
    assert "keine" in text and "Aufgaben" in text


def test_tagesplan_mit_termin_und_aufgabe():
    text = _tagesplan_text([_aufgabe("Reifen wechseln")], [_termin("Zahnarzt", 14, 30)])
    assert "Zahnarzt um 14:30 Uhr" in text
    assert "Reifen wechseln" in text


def test_tagesplan_nur_termine():
    text = _tagesplan_text([], [_termin("Zahnarzt", 9, 0)])
    assert "Zahnarzt" in text
    assert "Faellige Aufgaben" not in text


def test_tageszusammenfassung_ohne_aktivitaet():
    text = _tageszusammenfassung_text([], [])
    assert "keine Aufgaben erledigt" in text


def test_tageszusammenfassung_zaehlt_korrekt():
    text = _tageszusammenfassung_text(
        [_aufgabe("Eins"), _aufgabe("Zwei")], [_termin("Drei", 10, 0)]
    )
    assert "2 Aufgaben erledigt" in text
    assert "1 neuer Termin" in text


def test_tageszusammenfassung_einzahl():
    text = _tageszusammenfassung_text([_aufgabe("Eins")], [])
    assert "1 Aufgabe erledigt" in text
    assert "Aufgaben erledigt" not in text
