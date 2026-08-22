# punkt

Lokaler Sprachassistent im Homelab. Nimmt Sprache im Browser auf, transkribiert
serverseitig, erkennt daraus Aufgaben und Termine, schreibt Termine per CalDAV in den
Kalender und spricht auf Wunsch. Bedienung ueber den Browser, vom Rechner und vom
Telefon.

Laeuft vollstaendig auf CPU, ohne GPU, ohne externe API. Ein Nutzer, ein Dienst.

Stand: Erstaufbau, Phase 1 begonnen. Verbindliche Beschreibung von Umfang, Regeln und
Zielzustand steht in [HANDOFF.md](HANDOFF.md).

## Grundsaetze

- Keine externen API-Aufrufe zur Laufzeit, nur lokale Modelle
- Keine Telemetrie, Egress der VM standardmaessig gesperrt
- Roh-Audio wird nach der Transkription geloescht, nicht archiviert
- Nur die eigene Stimme, keine Verarbeitung fremder Sprecher
- Deutsch in UI, Logs und Prompts
- Keine Emojis in Code, Kommentaren, Commits, UI oder Ausgaben
- Keine Secrets im Repo

Die vollstaendige Liste steht in HANDOFF.md, Abschnitt 2. Sie ist verbindlich, nicht
Empfehlung.

## Wichtigste Eigenschaft des Systems

Ansagen sind sofort, Antworten dauern. Bestaetigungen und vorformulierte Saetze gehen
direkt an Piper und sind ohne Verzoegerung hoerbar. Alles, was durch das Sprachmodell
muss, dauert auf dieser Hardware 10 bis 30 Sekunden. Die UI macht das sichtbar, statt es
zu verstecken.

## Aufbau

| Zweck | Komponente |
|---|---|
| Transkription | faster-whisper large-v3-turbo, int8 |
| Sprachmodell | llama.cpp Server, ein Modell von 3B bis 4B, Q4 |
| Sprachausgabe | Piper, deutsche Stimme |
| Datenbank | PostgreSQL 17 mit pgvector |
| Kalender | Radicale lokal, Zugriff per CalDAV |
| Backend | Python 3.12, FastAPI, APScheduler |
| Web-UI | HTMX und Jinja2, kein SPA |
| Betrieb | rootless Docker, ein Compose-Stack |

Kein Redis, keine externe Queue, kein Reverse Proxy. Bewusst weggelassen.

## Verzeichnisse

```
app/       Anwendung: API, UI, STT, LLM, TTS, Kalender, Extraktion, Scheduler
db/        Datenmodell und Alembic-Migrationen, unter app/
deploy/    Compose-Stack, systemd-Unit, nftables, Ansible, Modell-Download
docs/      Entscheidungen und Netzplan
tests/     Tests, dazu das Testset fuer den Modellvergleich
```

## Dokumente

- [HANDOFF.md](HANDOFF.md) – Umfang, Regeln, Hardware-Budget, Definition of Done
- [docs/entscheidungen.md](docs/entscheidungen.md) – Architekturentscheidungen als ADR
- [docs/netzwerk.md](docs/netzwerk.md) – Netzplan, Firewall, Nachweise

## Entwicklung

Die Tests laufen ohne Datenbank, ohne Sprachmodell und ohne Container:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

## Inbetriebnahme

Reihenfolge und Einzelheiten in [deploy/ansible/README.md](deploy/ansible/README.md).
Grob:

1. `ansible-playbook playbook.yml`, bricht bei noch leerer `punkt.env` ab
2. `/etc/punkt/punkt.env` ausfuellen, Radicale-Nutzerdatei anlegen
3. Wartungsfenster oeffnen, Images bauen, Modell mit `deploy/models/download.sh` laden
4. Erneut ausrollen, der Stack startet
5. `deploy/smoke.sh` prueft die Phase-1-Punkte 1 bis 11

## Stand

Phase 1 ist gebaut, aber nicht in Betrieb genommen: der Code steht, auf der VM gelaufen
ist davon noch nichts. Bevor die Definition of Done aus HANDOFF.md Abschnitt 8 abgehakt
werden kann, fehlt:

- die mit `AUSFUELLEN` markierten Netzangaben in `docs/netzwerk.md` und in der
  Ansible-Rolle
- die Entscheidung zu SSH aus `docs/netzwerk.md` 2.1
- das Git-Remote
- Pruefung der Versionen in `deploy/versionen.env`, sie wurden ohne Netzzugang eingetragen
- `requirements.lock` im Wartungsfenster erzeugen
- `htmx.min.js` laden, siehe `app/ui/static/HERKUNFT.md`
- Modellvergleich nach `tests/modellvergleich/README.md`, danach ADR-0003 entscheiden

Offene Entscheidungen: ADR-0003 Modellwahl, ADR-0006 Ort der Transkription.
