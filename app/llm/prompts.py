"""Prompts und Nachbearbeitung der Modellausgabe.

Deutsch, siehe Regel 6. Keine Emojis, siehe Regel 7; das steht auch im Systemprompt,
weil kleine Modelle sonst gern welche einstreuen.

``bereinige_modellausgabe`` ist Pflicht auf jedem Pfad, der Modelltext weitergibt.
Kleine Modelle liefern Denkbloecke und Steuerzeichen mit, siehe HANDOFF.md 12.5.
"""

import re

SYSTEM_EXTRAKTION = (
    "Du liest ein deutsches Diktat und gibst ausschliesslich JSON zurueck, ohne "
    "Vorwort, ohne Nachwort, ohne Codeblock-Markierung. "
    "Schema: {\"aufgaben\": [{\"text\": string, \"faellig_am\": string oder null}], "
    "\"termine\": [{\"titel\": string, \"beginn\": string, \"ende\": string oder null}], "
    "\"notizen\": [string]}. "
    "Datumsangaben im Format JJJJ-MM-TT, Zeitpunkte als JJJJ-MM-TTTHH:MM. "
    "Relative Angaben wie morgen oder naechsten Montag rechnest du anhand des "
    "angegebenen Bezugsdatums aus. "
    "Was nicht im Diktat steht, erfindest du nicht. Leere Listen sind erlaubt."
)

SYSTEM_ANTWORT = (
    "Du bist punkt, ein lokaler Assistent auf einem privaten Rechner. "
    "Antworte auf Deutsch, sachlich und knapp. "
    "Wenn du etwas nicht weisst, sage das statt zu raten. "
    "Verwende keine Emojis. "
    "Erfinde keine Termine, Aufgaben oder Namen."
)

# Denkbloecke verschiedener Modellfamilien. Auch der Fall eines nicht geschlossenen
# Blocks wird behandelt: dann ist alles bis zum Ende Denken und nicht Antwort.
_DENKBLOCK = re.compile(
    r"<(think|thinking|reasoning|scratchpad)>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_DENKBLOCK_OFFEN = re.compile(
    r"<(think|thinking|reasoning|scratchpad)>.*\Z",
    re.DOTALL | re.IGNORECASE,
)
_DENKBLOCK_REST = re.compile(
    r"</?(think|thinking|reasoning|scratchpad)>",
    re.IGNORECASE,
)
# Sondertoken der Chatvorlagen, etwa <|im_start|> oder <|eot_id|>
_SONDERTOKEN = re.compile(r"<\|[^|>]{0,64}\|>")
_STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LEERZEILEN = re.compile(r"\n{3,}")


def bereinige_modellausgabe(rohtext: str) -> str:
    """Denkbloecke, Sondertoken und Steuerzeichen entfernen.

    Gibt nur den fuer den Nutzer bestimmten Text zurueck. Ist nach der Bereinigung
    nichts mehr uebrig, wird eine leere Zeichenkette zurueckgegeben; der Aufrufer
    entscheidet, wie er damit umgeht.
    """
    text = _DENKBLOCK.sub("", rohtext)
    text = _DENKBLOCK_OFFEN.sub("", text)
    text = _DENKBLOCK_REST.sub("", text)
    text = _SONDERTOKEN.sub("", text)
    text = _STEUERZEICHEN.sub("", text)
    text = _LEERZEILEN.sub("\n\n", text)
    return text.strip()
