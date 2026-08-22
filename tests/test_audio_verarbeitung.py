"""Regel 4: Roh-Audio wird nicht persistiert.

Dieser Test ist laut HANDOFF.md Abschnitt 9 Punkt 3 Pflicht. Er prueft die Loeschung
unabhaengig von echten Audioinhalten oder einem laufenden Transkriptionsdienst: die
Garantie gilt fuer beliebige Bytes und muss auch bei einer Ausnahme im ``with``-Block
halten.
"""

import pytest

from app.audio.verarbeitung import temporaere_datei


async def test_datei_wird_nach_erfolgreicher_verarbeitung_geloescht(tmp_path):
    async with temporaere_datei(b"beliebige bytes", tmp_path, endung=".roh") as pfad:
        assert pfad.exists()
        assert pfad.read_bytes() == b"beliebige bytes"
    assert not pfad.exists()


async def test_datei_wird_auch_bei_ausnahme_im_block_geloescht(tmp_path):
    erzeugter_pfad = None
    with pytest.raises(RuntimeError, match="absichtlicher testfehler"):
        async with temporaere_datei(b"audio", tmp_path, endung=".roh") as pfad:
            erzeugter_pfad = pfad
            assert pfad.exists()
            raise RuntimeError("absichtlicher testfehler")
    assert erzeugter_pfad is not None
    assert not erzeugter_pfad.exists()


async def test_verzeichnis_wird_bei_bedarf_angelegt(tmp_path):
    ziel = tmp_path / "noch" / "nicht" / "vorhanden"
    assert not ziel.exists()
    async with temporaere_datei(b"x", ziel) as pfad:
        assert ziel.exists()
        assert pfad.parent == ziel
    assert not pfad.exists()
    # Das Verzeichnis selbst darf bestehen bleiben, nur die Datei muss weg sein.
    assert ziel.exists()


async def test_zwei_gleichzeitige_aufnahmen_teilen_sich_keine_datei(tmp_path):
    async with temporaere_datei(b"erste aufnahme", tmp_path, endung=".roh") as erster_pfad:
        async with temporaere_datei(b"zweite aufnahme", tmp_path, endung=".roh") as zweiter_pfad:
            assert erster_pfad != zweiter_pfad
            assert erster_pfad.exists()
            assert zweiter_pfad.exists()
        assert erster_pfad.exists()
        assert not zweiter_pfad.exists()
    assert not erster_pfad.exists()
