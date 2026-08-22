"""Deterministische UID-Ableitung, siehe HANDOFF.md 12.7.

Die UID haengt bewusst nicht an einer Listenposition, siehe app/kalender/caldav.py:
liefert das Sprachmodell bei einer erneuten Auswertung dieselben Termine in anderer
Reihenfolge, muss die UID trotzdem gleich bleiben.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.kalender.caldav import leite_uid_ab

BERLIN = ZoneInfo("Europe/Berlin")


def test_gleiche_eingabe_ergibt_gleiche_uid():
    beginn = datetime(2026, 8, 26, 14, 30, tzinfo=BERLIN)
    erste = leite_uid_ab(42, "Zahnarzt", beginn)
    zweite = leite_uid_ab(42, "Zahnarzt", beginn)
    assert erste == zweite


def test_andere_aeusserung_ergibt_andere_uid():
    beginn = datetime(2026, 8, 26, 14, 30, tzinfo=BERLIN)
    assert leite_uid_ab(42, "Zahnarzt", beginn) != leite_uid_ab(43, "Zahnarzt", beginn)


def test_anderer_titel_ergibt_andere_uid():
    beginn = datetime(2026, 8, 26, 14, 30, tzinfo=BERLIN)
    assert leite_uid_ab(42, "Zahnarzt", beginn) != leite_uid_ab(42, "Friseur", beginn)


def test_anderer_beginn_ergibt_andere_uid():
    assert leite_uid_ab(42, "Zahnarzt", datetime(2026, 8, 26, 14, 30, tzinfo=BERLIN)) != leite_uid_ab(
        42, "Zahnarzt", datetime(2026, 8, 26, 15, 0, tzinfo=BERLIN)
    )


def test_gross_kleinschreibung_und_leerraum_im_titel_aendern_die_uid_nicht():
    beginn = datetime(2026, 8, 26, 14, 30, tzinfo=BERLIN)
    assert leite_uid_ab(42, "Zahnarzt", beginn) == leite_uid_ab(42, "  ZAHNARZT  ", beginn)


def test_uid_ist_eine_gueltige_ics_kennung():
    uid = leite_uid_ab(42, "Zahnarzt", datetime(2026, 8, 26, 14, 30, tzinfo=BERLIN))
    assert uid.startswith("punkt-")
    assert uid.endswith("@punkt.local")
    assert " " not in uid
