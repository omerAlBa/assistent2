"""Einstellungen und Ruhezeiten."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.config import Einstellungen


def test_falscher_treiber_wird_abgelehnt(testeinstellungen, monkeypatch):
    monkeypatch.setenv("DATENBANK_URL", "postgresql://test:test@postgres:5432/test")
    with pytest.raises(ValidationError):
        Einstellungen()


def test_fehlende_tls_datei_wird_abgelehnt(testeinstellungen, monkeypatch, tmp_path):
    monkeypatch.setenv("PUNKT_TLS_CA", str(tmp_path / "gibt-es-nicht.pem"))
    with pytest.raises(ValidationError):
        Einstellungen()


def test_fehlende_pflichtangabe_bricht_ab(testeinstellungen, monkeypatch):
    # Kein Vorgabewert fuer Zugangsdaten, siehe HANDOFF.md Abschnitt 11.
    monkeypatch.delenv("RADICALE_PASSWORT")
    with pytest.raises(ValidationError):
        Einstellungen()


@pytest.mark.parametrize(
    ("jetzt", "erwartet"),
    [
        (time(23, 0), True),
        (time(2, 30), True),
        (time(6, 59), True),
        (time(7, 0), False),
        (time(12, 0), False),
        (time(21, 59), False),
        (time(22, 0), True),
    ],
)
def test_ruhezeit_ueber_mitternacht(testeinstellungen, jetzt, erwartet):
    # Vorgabe ist 22:00 bis 07:00, das Fenster geht ueber Mitternacht.
    assert testeinstellungen.ist_ruhezeit(jetzt) is erwartet


def test_ruhezeit_innerhalb_eines_tages(testeinstellungen, monkeypatch):
    monkeypatch.setenv("RUHEZEIT_VON", "13:00")
    monkeypatch.setenv("RUHEZEIT_BIS", "14:00")
    einstellungen = Einstellungen()
    assert einstellungen.ist_ruhezeit(time(13, 30)) is True
    assert einstellungen.ist_ruhezeit(time(12, 59)) is False
    assert einstellungen.ist_ruhezeit(time(14, 0)) is False


def test_gleiche_grenzen_bedeuten_keine_ruhezeit(testeinstellungen, monkeypatch):
    monkeypatch.setenv("RUHEZEIT_VON", "08:00")
    monkeypatch.setenv("RUHEZEIT_BIS", "08:00")
    einstellungen = Einstellungen()
    assert einstellungen.ist_ruhezeit(time(8, 0)) is False


def test_sollte_sprechen_buendelt_ruhezeit_und_zeitzone(testeinstellungen):
    # Vorgabe ist 22:00 bis 07:00. Wird von app/api/aufnahme.py und
    # app/scheduler/jobs.py gleich benutzt, um Doppelimplementierung der
    # Zeitzonen-Behandlung zu vermeiden.
    zeitzone = ZoneInfo(testeinstellungen.zeitzone)
    mitten_in_der_ruhezeit = datetime(2026, 8, 22, 23, 30, tzinfo=zeitzone)
    ausserhalb = datetime(2026, 8, 22, 12, 0, tzinfo=zeitzone)
    assert testeinstellungen.sollte_sprechen(mitten_in_der_ruhezeit) is False
    assert testeinstellungen.sollte_sprechen(ausserhalb) is True
