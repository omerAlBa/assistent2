"""Klient zum llama.cpp-Server, ohne laufenden Server.

Geprueft wird das, was in der Praxis schiefgeht: Denkbloecke in der Antwort, fehlende
Verbrauchsangaben, Zeitgrenze, kaputtes JSON.
"""

import httpx
import pytest

from app.llm.client import LlamaFehler, LlamaKlient


def _klient(handler) -> LlamaKlient:
    klient = LlamaKlient(basis_url="http://llama:8080", modell="testmodell.gguf")
    klient._klient = httpx.AsyncClient(
        base_url="http://llama:8080",
        transport=httpx.MockTransport(handler),
    )
    return klient


def _antwort(inhalt: str, verbrauch: dict | None = None) -> dict:
    daten: dict = {
        "model": "testmodell.gguf",
        "choices": [{"message": {"role": "assistant", "content": inhalt}}],
    }
    if verbrauch is not None:
        daten["usage"] = verbrauch
    return daten


async def test_antwort_wird_bereinigt():
    def handler(anfrage: httpx.Request) -> httpx.Response:
        assert anfrage.url.path == "/v1/chat/completions"
        return httpx.Response(
            200,
            json=_antwort(
                "<think>kurz nachdenken</think>Montag um neun.",
                {"prompt_tokens": 10, "completion_tokens": 20},
            ),
        )

    klient = _klient(handler)
    antwort = await klient.frage("Wann?")
    await klient.schliessen()

    assert antwort.text == "Montag um neun."
    assert antwort.tokens_antwort == 20
    assert antwort.latenz_ms >= 0


async def test_fehlende_verbrauchsangabe_ergibt_keine_tokenrate():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_antwort("Antwort ohne usage."))

    klient = _klient(handler)
    antwort = await klient.frage("Wann?")
    await klient.schliessen()

    assert antwort.text == "Antwort ohne usage."
    assert antwort.tokens_pro_s is None


async def test_serverfehler_wird_zu_llamafehler():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="kaputt")

    klient = _klient(handler)
    with pytest.raises(LlamaFehler):
        await klient.frage("Wann?")
    await klient.schliessen()


async def test_zeitgrenze_wird_zu_llamafehler():
    def handler(anfrage: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("zu langsam", request=anfrage)

    klient = _klient(handler)
    with pytest.raises(LlamaFehler, match="Zeitgrenze"):
        await klient.frage("Wann?")
    await klient.schliessen()


async def test_unverwertbare_antwort_wird_zu_llamafehler():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"nichts": "brauchbares"})

    klient = _klient(handler)
    with pytest.raises(LlamaFehler, match="nicht verwertbar"):
        await klient.frage("Wann?")
    await klient.schliessen()


async def test_bereit_prueft_health():
    aufrufe: list[str] = []

    def handler(anfrage: httpx.Request) -> httpx.Response:
        aufrufe.append(anfrage.url.path)
        return httpx.Response(200, json={"status": "ok"})

    klient = _klient(handler)
    assert await klient.bereit() is True
    await klient.schliessen()
    assert aufrufe == ["/health"]
