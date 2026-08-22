"""Modellvergleich fuer die interaktive Stufe, HANDOFF.md 5.1 und 5.2, ADR-0003.

Das Skript misst. Es bewertet nicht. Die Bewertung erfolgt von Hand, ausdruecklich nicht
durch ein Modell.

Gemessen wird pro Fall: Latenz, Tokenrate, gueltiges JSON, Anzahl erkannter Aufgaben und
Termine gegen die Erwartung, Treffer bei Datumsangaben.

Aufruf. Nur Standardbibliothek, damit es im Anwendungscontainer ohne Zusatzpakete laeuft:

    docker compose cp ../tests/modellvergleich app:/tmp/modellvergleich
    docker compose exec -T app python /tmp/modellvergleich/vergleich.py \\
        --faelle /tmp/modellvergleich/faelle \\
        --ausgabe /tmp/modellvergleich/ergebnis-qwen3-4b.json

Wichtig: waehrend des Vergleichs laeuft immer nur ein Modell. Zwei gleichzeitig
geladene Modelle reissen das RAM-Budget aus HANDOFF.md 3.1 und verfaelschen alle
Zeitmessungen.

Nach allen Durchlaeufen:

    python /tmp/modellvergleich/vergleich.py --tabelle ergebnis-*.json
"""

import argparse
import glob
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from app.llm.prompts import SYSTEM_EXTRAKTION, bereinige_modellausgabe
except ImportError:  # pragma: no cover
    print(
        "Fehler: app.llm.prompts ist nicht importierbar. Das Skript laeuft im "
        "Anwendungscontainer, siehe Modulbeschreibung.",
        file=sys.stderr,
    )
    raise SystemExit(1) from None


def frage_modell(llama_url: str, modell: str, transkript: str, bezugsdatum: str, zeitgrenze: float) -> dict:
    """Eine Anfrage stellen und Rohergebnis samt Messwerten zurueckgeben."""
    nutzlast = {
        "model": modell,
        "messages": [
            {"role": "system", "content": SYSTEM_EXTRAKTION},
            {"role": "user", "content": f"Bezugsdatum: {bezugsdatum}\nDiktat: {transkript}"},
        ],
        # Niedrig, damit die Ausgabe reproduzierbar bleibt. Der Vergleich soll das
        # Modell messen, nicht den Zufall.
        "temperature": 0.1,
        "max_tokens": 700,
        "stream": False,
    }
    anfrage = urllib.request.Request(
        f"{llama_url.rstrip('/')}/v1/chat/completions",
        data=json.dumps(nutzlast).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    beginn = time.monotonic()
    try:
        with urllib.request.urlopen(anfrage, timeout=zeitgrenze) as antwort:
            daten = json.loads(antwort.read())
    except (urllib.error.URLError, TimeoutError, ValueError) as fehler:
        return {"fehler": f"{type(fehler).__name__}: {fehler}", "latenz_ms": None}
    latenz_ms = int((time.monotonic() - beginn) * 1000)

    rohtext = daten.get("choices", [{}])[0].get("message", {}).get("content") or ""
    verbrauch = daten.get("usage") or {}
    return {
        "text": bereinige_modellausgabe(rohtext),
        "latenz_ms": latenz_ms,
        "tokens_antwort": verbrauch.get("completion_tokens"),
        "tokens_prompt": verbrauch.get("prompt_tokens"),
        "modell": daten.get("model", modell),
    }


def bewerte(ergebnis: dict, erwartet: dict) -> dict:
    """Messwerte bilden. Keine Qualitaetsnote, das macht der Mensch."""
    messung = {
        "latenz_ms": ergebnis.get("latenz_ms"),
        "tokens_antwort": ergebnis.get("tokens_antwort"),
        "json_gueltig": False,
        "aufgaben_erwartet": len(erwartet.get("aufgaben", [])),
        "aufgaben_erhalten": None,
        "termine_erwartet": len(erwartet.get("termine", [])),
        "termine_erhalten": None,
        "notizen_erwartet": len(erwartet.get("notizen", [])),
        "notizen_erhalten": None,
        "termindatum_treffer": 0,
        "fehler": ergebnis.get("fehler"),
    }
    if messung["latenz_ms"] and messung["tokens_antwort"]:
        messung["tokens_pro_s"] = round(messung["tokens_antwort"] / (messung["latenz_ms"] / 1000), 2)
    else:
        messung["tokens_pro_s"] = None

    text = ergebnis.get("text")
    if not text:
        return messung

    try:
        geliefert = json.loads(text)
    except ValueError:
        # Ungueltiges JSON ist der haeufigste Ausfall kleiner Modelle und wird genau
        # deshalb gezaehlt.
        return messung

    if not isinstance(geliefert, dict):
        return messung

    messung["json_gueltig"] = True
    messung["aufgaben_erhalten"] = len(geliefert.get("aufgaben") or [])
    messung["termine_erhalten"] = len(geliefert.get("termine") or [])
    messung["notizen_erhalten"] = len(geliefert.get("notizen") or [])

    erwartete_beginne = {
        str(termin.get("beginn")) for termin in erwartet.get("termine", []) if termin.get("beginn")
    }
    gelieferte_beginne = {
        str(termin.get("beginn"))
        for termin in (geliefert.get("termine") or [])
        if isinstance(termin, dict) and termin.get("beginn")
    }
    messung["termindatum_treffer"] = len(erwartete_beginne & gelieferte_beginne)
    return messung


def lade_faelle(verzeichnis: Path) -> list[dict]:
    faelle = []
    for datei in sorted(verzeichnis.glob("*.json")):
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
        inhalt["datei"] = datei.name
        faelle.append(inhalt)
    if not faelle:
        raise SystemExit(f"Keine Faelle in {verzeichnis} gefunden.")
    return faelle


def durchlauf(args: argparse.Namespace) -> int:
    faelle = lade_faelle(Path(args.faelle))
    print(f"{len(faelle)} Faelle, Modell {args.modell}")
    print("Hinweis: es darf nur ein Modell geladen sein, siehe HANDOFF.md 3.1.\n")

    messungen = []
    for nummer, fall in enumerate(faelle, start=1):
        ergebnis = frage_modell(
            args.llama_url,
            args.modell,
            fall["transkript"],
            fall.get("bezugsdatum", ""),
            args.zeitgrenze,
        )
        messung = bewerte(ergebnis, fall.get("erwartet", {}))
        messung["datei"] = fall["datei"]
        messungen.append(messung)

        print(
            f"{nummer:3d}/{len(faelle)}  {fall['datei']:<28} "
            f"json {'ja ' if messung['json_gueltig'] else 'nein'}  "
            f"latenz {str(messung['latenz_ms']):>6} ms  "
            f"tokens/s {str(messung['tokens_pro_s']):>6}  "
            f"aufgaben {messung['aufgaben_erhalten']}/{messung['aufgaben_erwartet']}  "
            f"termine {messung['termine_erhalten']}/{messung['termine_erwartet']}  "
            f"datum {messung['termindatum_treffer']}/{messung['termine_erwartet']}"
        )
        if messung["fehler"]:
            print(f"        Fehler: {messung['fehler']}")

    zusammenfassung = fasse_zusammen(args.modell, messungen)
    print("\nZusammenfassung")
    for schluessel, wert in zusammenfassung.items():
        if schluessel != "messungen":
            print(f"  {schluessel}: {wert}")

    if args.ausgabe:
        Path(args.ausgabe).write_text(
            json.dumps(zusammenfassung, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nErgebnis geschrieben: {args.ausgabe}")
        print("Bewertung von Hand vornehmen und als ADR-0003 festhalten.")
    return 0


def fasse_zusammen(modell: str, messungen: list[dict]) -> dict:
    latenzen = [m["latenz_ms"] for m in messungen if m["latenz_ms"]]
    raten = [m["tokens_pro_s"] for m in messungen if m["tokens_pro_s"]]
    return {
        "modell": modell,
        "faelle": len(messungen),
        "json_gueltig": sum(1 for m in messungen if m["json_gueltig"]),
        "json_ungueltig": sum(1 for m in messungen if not m["json_gueltig"]),
        "latenz_median_ms": int(statistics.median(latenzen)) if latenzen else None,
        "latenz_max_ms": max(latenzen) if latenzen else None,
        "tokens_pro_s_median": round(statistics.median(raten), 2) if raten else None,
        "aufgaben_erwartet": sum(m["aufgaben_erwartet"] for m in messungen),
        "aufgaben_erhalten": sum(m["aufgaben_erhalten"] or 0 for m in messungen),
        "termine_erwartet": sum(m["termine_erwartet"] for m in messungen),
        "termine_erhalten": sum(m["termine_erhalten"] or 0 for m in messungen),
        "termindatum_treffer": sum(m["termindatum_treffer"] for m in messungen),
        "messungen": messungen,
    }


def tabelle(dateien: list[str]) -> int:
    pfade: list[str] = []
    for muster in dateien:
        pfade.extend(sorted(glob.glob(muster)))
    if not pfade:
        raise SystemExit("Keine Ergebnisdateien gefunden.")

    kopf = (
        f"{'Modell':<28} {'JSON ok':>8} {'Latenz med':>11} {'Tok/s med':>10} "
        f"{'Aufg':>9} {'Term':>9} {'Datum':>7}"
    )
    print(kopf)
    print("-" * len(kopf))
    for pfad in pfade:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
        print(
            f"{d['modell'][:28]:<28} "
            f"{d['json_gueltig']}/{d['faelle']:<6} "
            f"{str(d['latenz_median_ms']):>11} "
            f"{str(d['tokens_pro_s_median']):>10} "
            f"{d['aufgaben_erhalten']}/{d['aufgaben_erwartet']:<7} "
            f"{d['termine_erhalten']}/{d['termine_erwartet']:<7} "
            f"{d['termindatum_treffer']}/{d['termine_erwartet']}"
        )
    print("\nDie Tabelle ist Messung, keine Entscheidung. Herkunft und Lieferkette")
    print("gehoeren in die Abwaegung, siehe ADR-0003.")
    return 0


def main() -> int:
    zerleger = argparse.ArgumentParser(description="Modellvergleich fuer punkt")
    zerleger.add_argument("--llama-url", default="http://llama:8080")
    zerleger.add_argument("--modell", default="geladenes-modell")
    zerleger.add_argument("--faelle", default="faelle")
    zerleger.add_argument("--ausgabe", default=None)
    zerleger.add_argument("--zeitgrenze", type=float, default=300.0)
    zerleger.add_argument("--tabelle", nargs="+", default=None, help="Ergebnisdateien vergleichen")
    args = zerleger.parse_args()

    if args.tabelle:
        return tabelle(args.tabelle)
    return durchlauf(args)


if __name__ == "__main__":
    sys.exit(main())
