"""Regel 9: keine Transkript- und Frageinhalte im Klartext im Protokoll."""

import logging

from app.protokollierung import InhaltsSperre, zusammenfassung


def test_zusammenfassung_enthaelt_keinen_inhalt():
    text = "Zahnarzttermin am Dienstag um vierzehn Uhr dreissig"
    ergebnis = zusammenfassung(text)
    assert "51 zeichen" in ergebnis
    assert "7 woerter" in ergebnis
    for wort in text.split():
        assert wort not in ergebnis


def _protokolliere(nachricht: str, *args: object) -> str:
    eintrag = logging.LogRecord(
        name="test", level=logging.INFO, pathname=__file__, lineno=1,
        msg=nachricht, args=args, exc_info=None,
    )
    InhaltsSperre(max_zeichen=50).filter(eintrag)
    return eintrag.getMessage()


def test_sperre_kuerzt_lange_meldungen():
    ergebnis = _protokolliere("A" * 500)
    assert ergebnis.endswith("[gekuerzt]")
    assert len(ergebnis) <= 50 + len(" [gekuerzt]")


def test_sperre_entfernt_zeilenumbrueche():
    ergebnis = _protokolliere("Zeile eins\nZeile zwei\r\nZeile drei")
    assert "\n" not in ergebnis
    assert "\r" not in ergebnis


def test_sperre_entfernt_steuerzeichen():
    ergebnis = _protokolliere("vorher\x1b[31mnachher")
    assert "\x1b" not in ergebnis


def test_sperre_loest_platzhalter_vorher_auf():
    # Nach dem Filter duerfen keine unaufgeloesten Platzhalter uebrig bleiben, sonst
    # scheitert die Formatierung im Handler.
    ergebnis = _protokolliere("wert %s und %d", "abc", 7)
    assert ergebnis == "wert abc und 7"
