"""POST /v1/frage und die Oberflaeche.

Die Tests sprechen kein Sprachmodell an. Der Klient wird ersetzt, damit Verhalten bei
Erfolg, bei Ausfall und bei ungueltiger Eingabe pruefbar ist, ohne 30 Sekunden zu warten.
"""

import pytest
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

from app.api import frage as frage_router
from app.api import oberflaeche
from app.llm.client import Antwort, LlamaFehler
from app.ui import STATISCH_PFAD


class KlientAttrappe:
    """Ersatz fuer LlamaKlient."""

    def __init__(self, antwort: Antwort | None = None, fehler: Exception | None = None) -> None:
        self._antwort = antwort
        self._fehler = fehler
        self.gefragt: list[str] = []

    async def frage(self, frage: str, **_: object) -> Antwort:
        self.gefragt.append(frage)
        if self._fehler is not None:
            raise self._fehler
        assert self._antwort is not None
        return self._antwort

    async def bereit(self) -> bool:
        return self._fehler is None


def _anwendung(testeinstellungen, klient) -> FastAPI:
    anwendung = FastAPI()
    anwendung.include_router(frage_router.router)
    anwendung.include_router(oberflaeche.router)
    anwendung.mount("/static", StaticFiles(directory=str(STATISCH_PFAD)), name="static")
    anwendung.state.einstellungen = testeinstellungen
    anwendung.state.llama = klient
    return anwendung


@pytest.fixture
def gute_antwort() -> Antwort:
    return Antwort(
        text="Der Termin ist am Montag um 09:00 Uhr.",
        latenz_ms=12000,
        modell="testmodell.gguf",
        tokens_prompt=42,
        tokens_antwort=120,
    )


def test_frage_liefert_antwort_und_latenz(testeinstellungen, gute_antwort):
    klient = KlientAttrappe(antwort=gute_antwort)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        antwort = kunde.post("/v1/frage", json={"frage": "Wann ist der Termin?"})

    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["antwort"] == gute_antwort.text
    assert daten["latenz_ms"] == 12000
    assert daten["tokens_pro_s"] == 10.0
    assert daten["modell"] == "testmodell.gguf"
    assert klient.gefragt == ["Wann ist der Termin?"]


def test_leere_frage_wird_abgelehnt(testeinstellungen, gute_antwort):
    klient = KlientAttrappe(antwort=gute_antwort)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        assert kunde.post("/v1/frage", json={"frage": "   "}).status_code == 422
        assert kunde.post("/v1/frage", json={"frage": ""}).status_code == 422
    assert klient.gefragt == []


def test_zu_lange_frage_wird_abgelehnt(testeinstellungen, gute_antwort):
    klient = KlientAttrappe(antwort=gute_antwort)
    zu_lang = "a" * (testeinstellungen.frage_max_zeichen + 1)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        antwort = kunde.post("/v1/frage", json={"frage": zu_lang})
    assert antwort.status_code == 413
    assert klient.gefragt == []


def test_ausfall_des_sprachmodells_ergibt_503(testeinstellungen):
    klient = KlientAttrappe(fehler=LlamaFehler("Zeitgrenze"))
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        antwort = kunde.post("/v1/frage", json={"frage": "Wie spaet ist es?"})
    assert antwort.status_code == 503
    assert "Sprachmodell" in antwort.json()["detail"]


def test_leere_modellantwort_ergibt_502(testeinstellungen):
    leer = Antwort(text="", latenz_ms=900, modell="testmodell.gguf")
    klient = KlientAttrappe(antwort=leer)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        antwort = kunde.post("/v1/frage", json={"frage": "Hallo?"})
    assert antwort.status_code == 502


def test_oberflaeche_zeigt_eingabefeld(testeinstellungen, gute_antwort):
    klient = KlientAttrappe(antwort=gute_antwort)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        seite = kunde.get("/")
    assert seite.status_code == 200
    assert 'name="frage"' in seite.text
    assert "testmodell.gguf" in seite.text


def test_oberflaeche_ohne_javascript_liefert_ganze_seite(testeinstellungen, gute_antwort):
    klient = KlientAttrappe(antwort=gute_antwort)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        seite = kunde.post("/frage", data={"frage": "Wann ist der Termin?"})
    assert seite.status_code == 200
    assert "<form" in seite.text
    assert gute_antwort.text in seite.text
    # Die Dauer wird sichtbar gemacht, nicht versteckt.
    assert "12.0 Sekunden" in seite.text


def test_oberflaeche_mit_htmx_liefert_nur_den_antwortteil(testeinstellungen, gute_antwort):
    klient = KlientAttrappe(antwort=gute_antwort)
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        teil = kunde.post(
            "/frage",
            data={"frage": "Wann ist der Termin?"},
            headers={"HX-Request": "true"},
        )
    assert teil.status_code == 200
    assert "<form" not in teil.text
    assert gute_antwort.text in teil.text


def test_oberflaeche_meldet_ausfall_verstaendlich(testeinstellungen):
    klient = KlientAttrappe(fehler=LlamaFehler("Zeitgrenze"))
    with TestClient(_anwendung(testeinstellungen, klient)) as kunde:
        seite = kunde.post("/frage", data={"frage": "Wann ist der Termin?"})
    assert seite.status_code == 200
    assert "antwortet nicht" in seite.text
