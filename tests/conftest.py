"""Gemeinsame Vorbereitung der Tests.

Die Einstellungen kommen aus der Umgebung und verlangen vorhandene TLS-Dateien. Fuer die
Tests werden leere Dateien angelegt; geprueft wird in app/config.py nur die Existenz,
gelesen werden sie erst beim Prozessstart.

Es werden bewusst erfundene Testwerte gesetzt, niemals echte Zugangsdaten. Die Tests
sprechen keine Datenbank und kein Sprachmodell an.
"""

import pytest

from app.config import Einstellungen, einstellungen


@pytest.fixture
def tls_dateien(tmp_path):
    pfade = {}
    for name in ("zertifikat.pem", "schluessel.pem", "ca.pem", "piper-stimme.onnx"):
        datei = tmp_path / name
        datei.write_text("")
        pfade[name] = datei
    return pfade


@pytest.fixture
def testeinstellungen(tls_dateien, monkeypatch) -> Einstellungen:
    werte = {
        "DATENBANK_URL": "postgresql+psycopg://test:test@postgres:5432/test",
        "LLAMA_URL": "http://llama:8080",
        "LLAMA_MODELL": "testmodell.gguf",
        "RADICALE_URL": "http://radicale:5232",
        "RADICALE_KALENDER": "testkalender",
        "RADICALE_NUTZER": "testnutzer",
        "RADICALE_PASSWORT": "testwert-kein-echtes-passwort",
        "STT_URL": "http://stt:8090",
        "PIPER_STIMME_PFAD": str(tls_dateien["piper-stimme.onnx"]),
        "PUNKT_TLS_ZERTIFIKAT": str(tls_dateien["zertifikat.pem"]),
        "PUNKT_TLS_SCHLUESSEL": str(tls_dateien["schluessel.pem"]),
        "PUNKT_TLS_CA": str(tls_dateien["ca.pem"]),
    }
    for schluessel, wert in werte.items():
        monkeypatch.setenv(schluessel, wert)
    einstellungen.cache_clear()
    yield Einstellungen()
    einstellungen.cache_clear()
