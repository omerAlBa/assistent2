# Modellvergleich

Grundlage fuer ADR-0003, Vorgehen nach HANDOFF.md 5.1 und 5.2. Phase-1-DoD Punkt 9.

## Was verglichen wird

Drei Kandidaten der interaktiven Stufe, 3B bis 4B, gleiche Quantisierung Q4, gleiche
Threadzahl:

- IBM Granite 4, kleine Variante, Apache 2.0
- Microsoft Phi-4-mini, MIT
- Qwen3-4B, Apache 2.0

## Testset

`faelle/` enthaelt eine Datei pro Fall:

```json
{
  "transkript": "Der Text des Diktats, so wie Whisper ihn liefern wuerde",
  "bezugsdatum": "2026-08-24",
  "erwartet": {
    "aufgaben": [{"text": "...", "faellig_am": "2026-08-25"}],
    "termine": [{"titel": "...", "beginn": "2026-08-26T14:30", "ende": null}],
    "notizen": ["..."]
  }
}
```

Verbindlich fuer ein brauchbares Ergebnis:

- 15 bis 20 Faelle, jeweils 20 bis 60 Sekunden Sprechdauer
- **echte eigene Diktate**, keine erfundenen. Erfundene Saetze sind zu glatt und messen
  das falsche. Der Fall `beispiel-01.json` zeigt nur das Format und wird vor der Messung
  entfernt oder durch einen echten Fall ersetzt
- nur eigene Stimme, keine fremden Sprecher, siehe Regel 8
- Erwartungswerte von Hand eintragen, nicht von einem Modell erzeugen lassen

Die Dateien enthalten Transkripte des Nutzers. Ob sie committet werden, entscheidet der
Nutzer; sie sind nicht ausgeschlossen, aber auch nicht erforderlich.

## Durchfuehrung

Waehrend des Vergleichs ist immer nur ein Modell geladen. Zwei gleichzeitig reissen das
RAM-Budget aus HANDOFF.md 3.1 und verfaelschen jede Zeitmessung.

Pro Kandidat:

```
# 1. Modell in /etc/punkt/punkt.env eintragen (LLAMA_MODELL) und Stack neu starten
systemctl --user restart punkt-stack.service

# 2. Testset in den Anwendungscontainer bringen
cd /opt/punkt/deploy
docker compose cp ../tests/modellvergleich app:/tmp/modellvergleich

# 3. Messen
docker compose exec -T app python /tmp/modellvergleich/vergleich.py \
    --faelle /tmp/modellvergleich/faelle \
    --modell qwen3-4b-q4 \
    --ausgabe /tmp/modellvergleich/ergebnis-qwen3-4b.json

# 4. Ergebnis heraus kopieren
docker compose cp app:/tmp/modellvergleich/ergebnis-qwen3-4b.json ../tests/modellvergleich/
```

Danach die Tabelle:

```
docker compose exec -T app python /tmp/modellvergleich/vergleich.py \
    --tabelle '/tmp/modellvergleich/ergebnis-*.json'
```

## Bewertung

Das Skript misst, es bewertet nicht. Gemessen werden Latenz, Tokenrate, Anteil gueltiger
JSON-Ausgaben und die Trefferzahl bei Aufgaben, Terminen und Datumsangaben.

Von Hand zu beurteilen:

- Sind die erkannten Aufgaben brauchbar formuliert oder nur abgeschrieben
- Werden relative Datumsangaben richtig aufgeloest
- Wird etwas erfunden, das nicht im Diktat stand
- Wie gut ist das Deutsch in freien Antworten

Zusaetzlich in die Abwaegung: Herkunft und Lieferkette. Die Gewichte laufen lokal, es
fliessen keine Daten ab; die Frage ist nicht Datenschutz.

Ergebnis als ADR-0003 in `docs/entscheidungen.md` festhalten, mit Zahlen, nicht nur mit
dem Namen des Gewinners.
