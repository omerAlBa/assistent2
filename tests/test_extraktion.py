"""Extraktion aus der LLM-JSON-Ausgabe.

Ein einzelner fehlerhafter Eintrag darf die restliche Extraktion nicht verwerfen,
siehe app/extraktion/parser.py. Naive Zeitpunkte muessen mit der konfigurierten
Zeitzone versehen werden, siehe HANDOFF.md 12.6.
"""

from zoneinfo import ZoneInfo

import pytest

from app.extraktion.parser import ExtraktionsFehler, parse

BERLIN = ZoneInfo("Europe/Berlin")


def test_vollstaendiges_ergebnis_wird_geparst():
    rohtext = """
    {
      "aufgaben": [{"text": "Reifen wechseln", "faellig_am": "2026-08-28"}],
      "termine": [{"titel": "Zahnarzt", "beginn": "2026-08-26T14:30", "ende": "2026-08-26T15:15"}],
      "notizen": ["Rechnung liegt im Auto"]
    }
    """
    ergebnis = parse(rohtext, BERLIN)
    assert len(ergebnis.aufgaben) == 1
    assert ergebnis.aufgaben[0].text == "Reifen wechseln"
    assert len(ergebnis.termine) == 1
    assert ergebnis.termine[0].beginn.tzinfo is not None
    assert ergebnis.notizen == ["Rechnung liegt im Auto"]
    assert ergebnis.uebersprungen == 0


def test_naiver_zeitpunkt_bekommt_die_konfigurierte_zeitzone():
    rohtext = '{"termine": [{"titel": "Termin", "beginn": "2026-08-26T14:30"}]}'
    ergebnis = parse(rohtext, BERLIN)
    assert ergebnis.termine[0].beginn.tzinfo == BERLIN


def test_termin_ohne_beginn_wird_uebersprungen_nicht_die_ganze_extraktion():
    rohtext = """
    {
      "termine": [
        {"titel": "Kein Datum"},
        {"titel": "Gueltiger Termin", "beginn": "2026-08-26T09:00"}
      ]
    }
    """
    ergebnis = parse(rohtext, BERLIN)
    assert len(ergebnis.termine) == 1
    assert ergebnis.termine[0].titel == "Gueltiger Termin"
    assert ergebnis.uebersprungen == 1


def test_ende_vor_beginn_wird_verworfen_termin_bleibt():
    rohtext = (
        '{"termine": [{"titel": "Unplausibel", "beginn": "2026-08-26T14:00", '
        '"ende": "2026-08-26T10:00"}]}'
    )
    ergebnis = parse(rohtext, BERLIN)
    assert len(ergebnis.termine) == 1
    assert ergebnis.termine[0].ende is None


def test_aufgabe_ohne_text_wird_uebersprungen():
    rohtext = '{"aufgaben": [{"faellig_am": "2026-08-28"}, {"text": "Gueltig"}]}'
    ergebnis = parse(rohtext, BERLIN)
    assert len(ergebnis.aufgaben) == 1
    assert ergebnis.uebersprungen == 1


def test_notiz_die_kein_string_ist_wird_uebersprungen():
    rohtext = '{"notizen": ["gueltig", 42, null, ""]}'
    ergebnis = parse(rohtext, BERLIN)
    assert ergebnis.notizen == ["gueltig"]
    assert ergebnis.uebersprungen == 1


def test_leere_listen_sind_kein_fehler():
    ergebnis = parse('{"aufgaben": [], "termine": [], "notizen": []}', BERLIN)
    assert ergebnis.aufgaben == []
    assert ergebnis.termine == []
    assert ergebnis.notizen == []


def test_ungueltiges_json_wirft_extraktionsfehler():
    with pytest.raises(ExtraktionsFehler):
        parse("das ist kein JSON", BERLIN)


def test_json_liste_statt_objekt_wirft_extraktionsfehler():
    with pytest.raises(ExtraktionsFehler):
        parse("[1, 2, 3]", BERLIN)


def test_leerer_text_wirft_extraktionsfehler():
    with pytest.raises(ExtraktionsFehler):
        parse("   ", BERLIN)
