"""Bereinigung der Modellausgabe, siehe HANDOFF.md 12.5.

Kleine Modelle liefern Denkbloecke und Sondertoken mit. Was hier durchrutscht, landet in
der UI und spaeter in der Sprachausgabe.
"""

from app.llm.prompts import bereinige_modellausgabe


def test_denkblock_wird_entfernt():
    roh = "<think>Ich ueberlege kurz.</think>Der Termin ist am Montag."
    assert bereinige_modellausgabe(roh) == "Der Termin ist am Montag."


def test_denkblock_ueber_mehrere_zeilen():
    roh = "<thinking>\nZeile eins\nZeile zwei\n</thinking>\n\nAntwort."
    assert bereinige_modellausgabe(roh) == "Antwort."


def test_nicht_geschlossener_denkblock_verschluckt_den_rest():
    # Ohne schliessendes Tag ist der Rest Denken und keine Antwort. Lieber leer als
    # Gedankengang an den Nutzer ausliefern.
    roh = "Kurze Antwort.\n<think>Und jetzt denke ich weiter und weiter"
    assert bereinige_modellausgabe(roh) == "Kurze Antwort."


def test_sondertoken_werden_entfernt():
    roh = "<|im_start|>assistant<|im_end|>Alles erledigt."
    assert bereinige_modellausgabe(roh) == "assistantAlles erledigt."


def test_steuerzeichen_werden_entfernt():
    roh = "Antwort\x00mit\x07Steuerzeichen"
    assert bereinige_modellausgabe(roh) == "AntwortmitSteuerzeichen"


def test_mehrfache_leerzeilen_werden_zusammengefasst():
    roh = "Erster Absatz.\n\n\n\nZweiter Absatz."
    assert bereinige_modellausgabe(roh) == "Erster Absatz.\n\nZweiter Absatz."


def test_reiner_denkblock_ergibt_leere_ausgabe():
    assert bereinige_modellausgabe("<think>nur denken</think>") == ""


def test_gewoehnlicher_text_bleibt_unveraendert():
    roh = "Am 3. Maerz um 14:30 Uhr Zahnarzt, Dauer 45 Minuten."
    assert bereinige_modellausgabe(roh) == roh
