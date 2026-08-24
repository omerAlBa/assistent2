# Punkt – Handoff

Version 3.3, CPU-first, Erstaufbau. Stand 2026-08-24.

Diesen Text am Anfang einer neuen Claude-Code-Session einfuegen.

**Status: kleiner Erstaufbau, CPU-only, keine Anschaffung noetig.**
Ein Dienst im Homelab, Bedienung ueber den Browser. Nichts darueber hinaus.

Aenderungen v3.0 nach v3.1 stehen in Abschnitt 13, v3.1 nach v3.2 in Abschnitt 14,
v3.2 nach v3.3 in Abschnitt 15.
Phase 1 ist gebaut (Code steht, noch nicht auf der VM gelaufen). Phase 2 ist ebenfalls
gebaut, siehe Abschnitt 9.

---

## 0. Bekannte Umgebung

Bereits ermittelt, nicht erneut erfragen:

```
Proxmox-Host        eva, Debian
CPU                 AMD Ryzen 9 5950X, 16 Kerne / 32 Threads, AVX2, kein AVX-512
RAM Host            32 GB DDR4, aktuell 2667 MT/s, zwei Baenke frei
GPU                 keine nutzbare. GT 710 nur fuer Host-Konsole.
                    Keine iGPU. Kein CUDA, kein OpenVINO.
VM-Name             punkt-core
VM-RAM              8 GB  (Kali-01 laeuft weiter, wird nicht gestoppt)
VM-CPU              10 vCPU
VM-OS               Debian 13
Firewall            keine Appliance, keine Umsetzung mehr im Repo. Offene Anforderung,
                    siehe ADR-0014 und docs/netzwerk.md.
Tunnel              keine Umsetzung mehr im Repo. Offene Anforderung, siehe ADR-0014.
Container           rootless Docker plus Docker Compose. Entscheidung des Nutzers,
                    siehe ADR-0001.
CalDAV-Server       nicht vorhanden. Radicale wird als Container mitgebaut,
                    siehe ADR-0002.
Modellwahl          offen. Alle drei Kandidaten aus 5.1 werden verglichen,
                    Ergebnis als ADR-0003.
```

Noch offen, vor Implementierung klaeren:

```
Git-Remote          ______
Radicale-Zugang     Nutzername und Passwort werden bei der Einrichtung erzeugt.
                    Nicht ins Repo. Ablage siehe 11.
```

---

## 1. Projektziel dieses Aufbaus

Ein Dienst im Homelab, der aufgenommene Sprache transkribiert, daraus Aufgaben und Termine erkennt, Termine in den Kalender schreibt und auf Wunsch spricht. Bedienung ueber Browser, vom Rechner und vom Telefon.

Ausdruecklich **nicht** Teil dieses Aufbaus: Dauerlauschen im Hintergrund, Sprecherzuordnung, Emotionsanalyse, Lautstaerke-Coach, Wortfindung, Android-App.

---

## 2. Harte Regeln

1. **Kein Aufruf externer APIs zur Laufzeit.** Nur lokale Modelle.
2. **Keine Telemetrie.** Explizit deaktivieren, zusaetzlich per Firewall blocken. Die
   Firewall-Umsetzung ist seit ADR-0014 aus dem Repo entfernt, die Anforderung bleibt
   offen.
3. **Egress default deny** fuer die VM. Downloads nur in Wartungsfenstern. Ebenfalls
   ohne Umsetzung im Repo seit ADR-0014, offene Anforderung.
4. **Roh-Audio wird nicht persistiert.** Nach Transkription loeschen.
5. **Rootless Docker, Docker Compose.** Ein Compose-Stack, gestartet ueber eine
   systemd-User-Unit. Kein Podman, keine Quadlets, kein rootful Docker.
6. **Deutsch** in UI, Logs und Prompts.
7. **Keine Emojis** in Code, Kommentaren, Commits, UI oder Ausgaben.
8. **Nur eigene Stimme.** Keine Verarbeitung fremder Sprecher in diesem Aufbau. Paragraf 201 StGB.
9. Keine Secrets im Repo.
10. Ausgeschlossen: alle Meta-Modelle, alle Oracle-Produkte.

---

## 3. Hardware-Realitaet, bestimmt jede Entscheidung

Keine GPU. Inferenzgeschwindigkeit auf CPU ist durch Speicherbandbreite begrenzt, nicht durch Rechenleistung. Dual-Channel DDR4 bei 2667 MT/s ergibt grob 40 GB/s.

Erwartungswerte, als Bereich zu lesen:

| Aufgabe | Erwartung |
|---|---|
| Whisper large-v3-turbo int8 | ca. 2 bis 4-fache Echtzeit |
| Modell 3B bis 4B, Q4 | 15 bis 22 Token/s |
| Modell 8B, Q4 | 7 bis 10 Token/s |
| Modell 12B, Q4 | 4 bis 6 Token/s, nur asynchron |
| Modell 24B | nicht einsetzbar |
| Piper TTS | schneller als Echtzeit, unkritisch |

Daraus folgt die Grundregel des Designs:

**Ansagen sind sofort. Antworten dauern.**

Erinnerungen, Bestaetigungen und vorformulierte Saetze gehen direkt an Piper und sind ohne Verzoegerung hoerbar. Alles, was durch das Sprachmodell muss, dauert 10 bis 30 Sekunden. Die UI muss das sichtbar machen statt es zu verstecken.

Kostenlose Optimierung vorab pruefen: XMP/DOCP im BIOS. Falls die Riegel 3200 koennen, bringt das rund 20 Prozent mehr Token pro Sekunde.

### 3.1 RAM-Budget, 8 GB, verbindlich

Der Host ist voll belegt. Kali-01 laeuft dauerhaft weiter. `punkt-core` bekommt 8 GB und muss damit auskommen.

| Komponente | Budget |
|---|---|
| Modell 3B bis 4B, Q4, resident | 2,5 GB |
| Whisper large-v3-turbo int8 | 1,5 GB |
| PostgreSQL | 1,0 GB |
| FastAPI, APScheduler, Piper | 0,8 GB |
| Radicale | 0,2 GB |
| Rootless-Docker-Stack, RootlessKit, Netz-Treiber | 0,3 GB |
| Debian, Reserve | 1,2 GB |
| **Summe** | **7,5 GB** |

Gegenueber v3.0 sind 0,5 GB dazugekommen: Radicale und der Docker-Overhead. Der Puffer betraegt damit nur noch rund 0,5 GB. Wenn es klemmt, in dieser Reihenfolge nachgeben:

1. `shared_buffers` von 256 MB auf 192 MB
2. Whisper von large-v3-turbo auf medium int8, kostet Qualitaet
3. Radicale auf einen externen CalDAV-Server verlagern

Konsequenz bleibt: **nur eine Modellstufe.** Kein 8B parallel. Die Tageszusammenfassung nutzt entweder dasselbe kleine Modell oder laedt nachts ein groesseres, nachdem das kleine entladen wurde. Ladezeit von rund 30 Sekunden ist bei einem Nachtjob akzeptabel.

PostgreSQL entsprechend konfigurieren: `shared_buffers` auf 256 MB, `work_mem` klein halten. Defaults sind fuer diese VM zu grosszuegig.

Container-Speichergrenzen in Compose setzen (`mem_limit`), damit ein Ausreisser nicht die ganze VM ins Swappen zieht. Grenzen an der Tabelle oben ausrichten, mit etwas Luft.

Swap in der VM anlegen, aber nur als Notbremse. Wenn Swap regelmaessig benutzt wird, ist das Budget verletzt und die Latenz unbrauchbar. Ueber Checkmk ueberwachen.

---

## 4. Funktionsumfang Erstaufbau

1. Audio aufnehmen im Browser, Push-to-talk und laengere Sitzungsaufnahme
2. Transkription serverseitig
3. Aufgaben, Termine und Notizen aus dem Transkript extrahieren
4. Termine per CalDAV in den lokalen Radicale-Kalender schreiben
5. Sprachausgabe ueber Piper: Bestaetigungen, Tagesplan, Tageszusammenfassung
6. Ruhezeiten: keine Ansage ausserhalb definierter Zeitfenster
7. Web-UI als PWA, vom Telefon aus erreichbar (Fernzugriff-Absicherung noch offen,
   siehe ADR-0014)

Bewusste Grenze: Der Browser kann nur aufnehmen, solange die Seite im Vordergrund ist. Das ist akzeptiert und wird in der UI erklaert, nicht umgangen.

Zweite bewusste Grenze, siehe ADR-0011: Tagesplan und Tageszusammenfassung erreichen
nur einen Browser-Tab, der gerade offen ist (per Server-Sent-Events). War keiner offen,
liegt die Ansage bereit und wird beim naechsten Aufruf nachgeholt, kommt aber nicht von
selbst zu einem gesperrten Telefon. Kein Web-Push, weil das immer ueber die Push-Server
von Google, Mozilla oder Apple liefe, siehe Regel 1.

---

## 5. Technologie-Stack

| Zweck | Komponente | Lizenz |
|---|---|---|
| STT | faster-whisper large-v3-turbo, int8, CTranslate2, eigener Dienst | MIT |
| STT-Fallback | faster-whisper medium int8 | MIT |
| VAD | Silero VAD, in faster-whisper eingebaut | MIT |
| LLM-Server | llama.cpp Server, OpenAI-kompatible API | MIT |
| TTS | Piper, deutsche Stimme, laeuft im Anwendungsprozess | MIT |
| DB | PostgreSQL 17 plus pgvector | PostgreSQL License |
| CalDAV-Server | Radicale, lokal | GPL-3.0 |
| Backend | Python 3.12, FastAPI | MIT |
| Scheduler | APScheduler im Prozess, keine externe Queue | MIT |
| Web-UI | HTMX plus Jinja2, kein SPA, dazu eigenes JS fuer Aufnahme und SSE | BSD / Zero-Clause BSD |
| Kalender-Schreiben | icalendar zum Bauen des VEVENT, httpx-PUT nach Radicale | Apache 2.0 |
| Ansagen-Zustellung | Server-Sent-Events, kein externer Dienst, siehe ADR-0011 | – |
| Container | Docker rootless, Docker Compose | Apache 2.0 |
| TLS | Uvicorn direkt mit mTLS | BSD |

Kein Redis, kein arq, kein Reverse Proxy, keine separate CalDAV-Bibliothek, kein
Web-Push in diesem Aufbau. Bewusst weggelassen, siehe ADR-0011 fuer die
Push-Entscheidung.

### 5.1 Modellwahl – in Phase 1 entscheiden, nicht vorher

Zwei Stufen:

**Interaktiv, 3B bis 4B, dauerhaft geladen.** Fuer Extraktion, kurze Antworten, Formulierungen. Kandidaten:

| Modell | Lizenz | Herkunft |
|---|---|---|
| IBM Granite 4, kleine Variante | Apache 2.0 | USA |
| Microsoft Phi-4-mini | MIT | USA |
| Qwen3-4B | Apache 2.0 | Alibaba |

Qwen ist im Deutschen erfahrungsgemaess am staerksten. Die Gewichte laufen lokal, es fliessen keine Daten ab – die Frage ist Herkunft und Lieferkette, nicht Datenschutz.

**Entscheidung des Nutzers: alle drei vergleichen.** Dasselbe deutsche Testset, gleiche Quantisierung, gleiche Threadzahl. Ergebnis als ADR-0003 festhalten. Wichtig: beim Vergleich laeuft immer nur ein Modell, nie zwei gleichzeitig, siehe 3.1.

Mistral scheidet in dieser Groessenklasse aus, weil die kleinen Modelle unter der Mistral Research License stehen, nicht Apache 2.0. Lizenz vor jeder Verwendung pruefen.

**Asynchron, groesseres Modell.** Bei 8 GB VM-RAM **nicht** zusaetzlich resident. Entweder dieselbe kleine Stufe auch fuer die Tageszusammenfassung verwenden, oder nachts das kleine Modell entladen und ein 8B laden. Entscheidung erst in Phase 2, nachdem die Qualitaet der kleinen Stufe an echten Transkripten bewertet wurde.

### 5.2 Testset fuer den Modellvergleich

Damit der Vergleich in 5.1 nicht zum Bauchgefuehl wird, vorher festlegen und im Repo ablegen unter `tests/modellvergleich/`:

- 15 bis 20 echte deutsche Diktate, jeweils 20 bis 60 Sekunden, transkribiert
- pro Diktat die erwartete Extraktion als JSON: Aufgaben, Termine, Notizen
- Messwerte pro Modell: Token/s, Latenz bis erstes Token, Extraktionsgenauigkeit,
  Anzahl ungueltiger JSON-Ausgaben, RSS des Prozesses
- Bewertung von Hand, nicht durch ein Modell

---

## 6. Repo-Struktur

Das Repo-Wurzelverzeichnis ist `punkt` selbst, kein zusaetzlicher Unterordner.

```
README.md
HANDOFF.md
alembic.ini
pyproject.toml                    nur Werkzeugkonfiguration
requirements.txt                  Bereiche; requirements.lock entsteht im Wartungsfenster
requirements-dev.txt
docs/
  entscheidungen.md
  netzwerk.md
app/
  main.py                         Anwendungsaufbau
  start.py                        Prozessstart, mTLS, genau ein Worker
  healthcheck.py                  Healthcheck des Containers, spricht mTLS
  config.py
  protokollierung.py              Inhaltssperre fuer Regel 9
  db/models.py, db/sitzung.py, db/migrations/
  audio/verarbeitung.py           Temporaere Ablage, garantierte Loeschung, Regel 4
  stt/klient.py                   Klient zum STT-Dienst, siehe ADR-0006
  tts/piper.py                    Sprachausgabe, laeuft im Anwendungsprozess
  extraktion/parser.py            LLM-JSON in Aufgaben, Termine, Notizen
  llm/client.py, llm/prompts.py
  kalender/caldav.py              Erreichbarkeit und Schreiben, deterministische UID
  ansagen/verteiler.py            SSE-Verteiler, siehe ADR-0011
  scheduler/jobs.py               Einprozess-Sperre, Tagesplan, Tageszusammenfassung
  api/frage.py, api/system.py, api/oberflaeche.py, api/abhaengigkeiten.py,
  api/aufnahme.py, api/ansagen.py
  ui/templates/, ui/static/       recorder.js, manifest.json, service-worker.js
tests/
  test_config.py, test_prompts.py, test_protokollierung.py,
  test_llm_client.py, test_frage_api.py, test_audio_verarbeitung.py,
  test_extraktion.py, test_caldav.py, test_scheduler_texte.py
  modellvergleich/                Testset und Messskript fuer ADR-0003
deploy/
  compose.yml
  versionen.env                   zentrale Versionsfestlegung, siehe ADR-0008
  systemd/punkt-stack.service
  env/punkt.env.beispiel
  images/app|llama|radicale|stt/  eigene Images, stt siehe ADR-0006
  radicale/config
  tls/erzeuge-zertifikate.sh
  models/download.sh, models/HASHES, models/whisper/README.md, models/piper/README.md
  smoke.sh                        Rauchtest, DoD Punkt 12
  setup.sh                        Einmal-Installationsskript, siehe ADR-0014
```

Abweichungen gegenueber v3.0 und dem urspruenglichen Plan:

- `deploy/compose.yml` plus `deploy/systemd/` ersetzt `deploy/quadlets/`
- ein nftables-Regelsatz und eine WireGuard-Vorlage waren bis ADR-0014 als Ansible-Rolle
  geplant (`deploy/ansible/`); diese Rolle ist entfernt, die Anforderung Egress-Filterung
  und Fernzugriff bleibt offen, siehe ADR-0014 und `docs/netzwerk.md`
- `app/protokollierung.py`, `app/start.py` und `app/healthcheck.py` waren im Plan nicht
  vorgesehen. Begruendung jeweils im Modulkopf
- `app/ansagen/` war im urspruenglichen Plan nicht vorgesehen, siehe ADR-0011

---

## 7. Datenmodell

```
aufnahme      id, start, ende, dauer_s, status, geloescht_am
aeusserung    id, aufnahme_id, text, ts_start, ts_ende, konfidenz
aufgabe       id, text, faellig_am, status, prioritaet,
              quelle_aeusserung_id, erstellt_am
termin        id, titel, beginn, ende, caldav_uid, sync_status,
              quelle_aeusserung_id
notiz         id, text, embedding, aufgabe_id, aktualisiert_am
korrektur     id, typ, original, korrigiert, kontext_json, erstellt_am
einstellung   schluessel, wert
ansage        id, art, text, audio, erstellt_am, abgeholt_am
```

`korrektur` ist die spaetere Lerngrundlage. Nichts still verwerfen.

`ansage` kam mit Phase 2 dazu, siehe ADR-0011: Zeile pro Tagesplan- oder
Tageszusammenfassung-Ansage, `abgeholt_am` steuert das Nachholen bei fehlender
SSE-Verbindung. Bestaetigungen nach einem Diktat laufen nicht ueber diese Tabelle.

---

## 8. Phase 1 – Definition of Done

1. VM `punkt-core` aufgesetzt, `deploy/setup.sh` vorhanden und durchgelaufen
2. Rootless Docker eingerichtet: Subuid- und Subgid-Bereiche, `loginctl enable-linger`,
   `DOCKER_HOST` gesetzt, `docker info` laeuft ohne root
3. **Offen seit ADR-0014, keine Umsetzung mehr im Repo.** Egress-Deny aktiv, Test
   dokumentiert: Ausgangsversuch aus Container und aus VM wird geblockt und geloggt.
   Achtung bei einer erneuten Umsetzung: bei rootless Docker greifen
   `DOCKER-USER`-Regeln nicht, siehe ADR-0004 und `docs/netzwerk.md`
4. **Offen seit ADR-0014, keine Umsetzung mehr im Repo.** WireGuard laeuft, ein Peer
   verbindet erfolgreich
5. Compose-Stack startet ueber `punkt-stack.service` beim Booten, alle Dienste erreichen
   `healthy`
6. PostgreSQL mit pgvector, Schema per Alembic migriert
7. Radicale laeuft, ein Kalender angelegt, Zugang per htpasswd, nur im Compose-Netz
   erreichbar
8. llama.cpp-Server im Compose-Stack, Modell geladen, Hash gegen `deploy/models/HASHES`
   geprueft
9. Modellvergleich nach 5.1 und 5.2 durchgefuehrt, Entscheidung als ADR-0003 festgehalten
10. `POST /v1/frage`: Text rein, Antwort raus, mit gemessener Latenz im Log
11. Web-UI erreichbar, Eingabefeld und Antwort
12. Smoke-Test-Skript verifiziert 1 bis 11

---

## 9. Phase 2 – Definition of Done

Zwei Vorentscheidungen waren vor dem Bau noetig und sind getroffen: ADR-0006 (STT als
eigener Dienst, Piper im Anwendungsprozess) und ADR-0011 (Ansagen per SSE, siehe
Abschnitt 4). Der Code fuer alle neun Punkte steht; nicht auf der VM gelaufen und nicht
gegen einen echten Browser, ein echtes Mikrofon oder einen echten Radicale-Server
geprueft, siehe Abschnitt 9.1.

1. Audioaufnahme im Browser ueber MediaRecorder, Push-to-talk und Sitzungsmodus.
   `app/ui/static/recorder.js`, Grenze 25 MB pro Aufnahme
2. Upload an `POST /v1/aufnahme`, serverseitige Transkription ueber den STT-Dienst,
   Format-Normalisierung per ffmpeg im Anwendungscontainer, siehe `app/api/aufnahme.py`
3. Roh-Audio nach Transkription geloescht, Test dafuer vorhanden
   (`tests/test_audio_verarbeitung.py`), Loeschung gilt auch bei einer Ausnahme
4. Extraktion von Aufgaben, Terminen und Notizen aus dem Transkript,
   `app/extraktion/parser.py`, einzelne fehlerhafte Eintraege werden uebersprungen statt
   die ganze Extraktion zu verwerfen
5. Termine per CalDAV nach Radicale geschrieben, `caldav_uid` deterministisch aus
   Aeusserung, Titel und Beginn gehasht (ADR-0012), Konflikt- und Fehlerbehandlung ueber
   `sync_status`
6. Piper spricht: Bestaetigung nach Diktat (Teil der Antwort auf `POST /v1/aufnahme`),
   Tagesplan und Tageszusammenfassung ueber den Zeitplaner und die `ansage`-Tabelle
7. Ruhezeiten konfigurierbar, ausserhalb keine Ansage, `Einstellungen.sollte_sprechen`
   an einer Stelle gebuendelt und in Aufnahme- und Zeitplaner-Pfad gleich benutzt
8. UI zeigt Verarbeitungsdauer sichtbar an, sowohl serverseitig gemessen
   (`gesamtdauer_ms`) als auch clientseitig im Statustext
9. PWA-Manifest, Service Worker nur fuer Installierbarkeit ohne Zwischenspeicherung,
   vom Telefon aus nutzbar (Fernzugriff-Absicherung noch offen, siehe ADR-0014)

### 9.1 Was fuer die Phase-2-DoD noch fehlt

- Whisper-Modell muss im Wartungsfenster nach `deploy/models/whisper/README.md`
  umgewandelt werden, Ablauf ungeprueft ohne Netzzugang geschrieben
- Piper-Stimme muss geladen werden, `deploy/models/piper/README.md`, ebenfalls
  ungeprueft
- `piper-tts`-API in `app/tts/piper.py` ist gegen die Dokumentation geschrieben, nicht
  gegen eine installierte Version geprueft
- Kein Ende-zu-Ende-Test mit echtem Mikrofon, echtem Browser, echtem Radicale
- `requirements.lock` fehlt weiterhin, siehe Abschnitt 11

---

## 10. Ideensammlung, ausdruecklich nicht eingeplant

Steht im Konzeptdokument, ist aber weder terminiert noch beschlossen. Nicht vorziehen, nicht mitdenken, nicht vorbereiten:

```
Sprecherzuordnung und Stimmprofile
Proaktives Nachfragen mit lernenden Intervallen
Lautstaerke-Coach
Wortfindung
Prosodie-Signale
Dauerlauschen auf einem Mobilgeraet
```

Ob und in welcher Form davon etwas umgesetzt wird, entscheidet sich erst, wenn der Erstaufbau im Alltag benutzt wurde.

---

## 11. Arbeitsweise

- Kleine Schritte, ein Thema pro Commit
- Jede Abweichung als ADR in `docs/entscheidungen.md`
- Bei Unklarheit fragen statt annehmen, besonders bei Netzwerk, Secrets, Loeschlogik
- Tests fuer Loeschlogik und Egress-Verhalten sind Pflicht
- Keine Platzhalter-Credentials im Code
- Secrets liegen ausserhalb des Repos in `/etc/punkt/punkt.env`, Rechte 0600, Eigentuemer
  der Dienstnutzer. Im Repo liegt nur `deploy/env/punkt.env.beispiel` mit leeren Werten.

---

## 12. Fehlerquellen, vorab vermeiden

1. **RAM ist das harte Limit, nicht die CPU.** Budget aus 3.1 einhalten. Niemals zwei Modelle gleichzeitig laden. Nach jedem Nachtjob entladen.
2. **distil-whisper ist englischsprachig.** Fuer Deutsch nicht ohne Pruefung einsetzen. large-v3-turbo ist der sinnvolle Kompromiss.
3. **MediaRecorder liefert je nach Browser Opus in WebM oder Ogg.** Serverseitig normalisieren, nicht auf ein Format verlassen.
4. **Browser-Aufnahme endet beim Sperren des Bildschirms.** In der UI erklaeren.
5. **Deutsche Whisper-Ausgabe ohne Prompt** neigt zu falscher Interpunktion. Domain-Prompt setzen, aber Steuerzeichen und Modell-Denkbloecke vor Weitergabe strippen.
6. **CalDAV-Zeitzonen.** Immer mit expliziter TZID schreiben, niemals naive lokale Zeit. Europe/Berlin.
7. **CalDAV-Duplikate.** Bei erneuter Auswertung derselben Aufnahme wird sonst doppelt eingetragen. `caldav_uid` deterministisch aus Quell-Aeusserung ableiten.
8. **Alembic mit pgvector** braucht manuelle Typangabe in der Migration.
9. **Kein Klartext-Logging von Transkriptinhalten.**
10. **Silero-VAD-Schwellenwerte** pro Mikrofon kalibrieren. Defaults schneiden Satzanfaenge ab.
11. **llama.cpp-Threadzahl** nicht auf 32 setzen. Bei 10 vCPU sind 8 bis 10 Threads sinnvoll, mehr bringt nichts und stoert die uebrigen VMs auf dem Host, besonders Kali.
12. **APScheduler in einer Uvicorn-Instanz mit mehreren Workern** fuehrt zu mehrfach ausgeloesten Jobs. Ein Worker, oder Job-Locking ueber die Datenbank. In Compose also kein `--workers`, und keinen Prozessmanager davor.

Neu in v3.1, alle durch den Wechsel auf Docker verursacht:

13. **Rootless Docker filtert nicht ueber `DOCKER-USER`.** Diese Kette gilt nur fuer den rootful Daemon. Bei rootless laeuft der Container-Ausgang als Traffic des Dienstnutzers durch RootlessKit. Egress-Deny muss in der `output`-Kette der VM greifen, sinnvoll ueber `meta skuid`. Wer die Regel falsch platziert, hat ein offenes Egress und merkt es nicht. Siehe `docs/netzwerk.md`.
14. **Rootless Docker kann keine Ports unter 1024 veroeffentlichen.** Ohne zusaetzliche Capability. Die App laeuft daher auf 8443 und nicht auf 443. Kein Reverse Proxy vorhanden, also wird die Portnummer in der PWA-URL sichtbar. Akzeptiert.
15. **Compose-Ports an eine Adresse binden, nicht an 0.0.0.0.** Sonst haengt die UI am LAN-Interface der VM. Nur `PUNKT_BIND_ADRESSE` binden. Radicale und PostgreSQL veroeffentlichen ueberhaupt keinen Port, sie sind nur im Compose-Netz erreichbar.
16. **`depends_on` allein wartet nicht auf Betriebsbereitschaft.** Healthchecks definieren und `condition: service_healthy` verwenden, sonst startet die App vor PostgreSQL und vor llama.cpp.
17. **Docker-Logs wachsen unbegrenzt.** Log-Treiber `local` mit Groessen- und Rotationsgrenze setzen, sonst laeuft die kleine VM-Platte voll. Zusammen mit Regel 9 pruefen, dass keine Transkriptinhalte in den Logs landen.
18. **Rootless Docker braucht `loginctl enable-linger`.** Sonst stirbt der Stack beim Abmelden und startet nach einem Reboot nicht.
19. **Modell-Volumes read-only einbinden.** Zusaetzlich `cap_drop: ALL`, `no-new-privileges`, und wo moeglich `read_only: true` mit `tmpfs` fuer Schreibpfade.

Neu in v3.2, durch Phase 2 verursacht:

20. **Browser blockieren Audio-Autoplay ohne vorausgehende Nutzerinteraktion.** Weder Bestaetigung noch Tagesplan noch Tageszusammenfassung duerfen sich auf automatisches Abspielen verlassen. Die UI zeigt einen Abspiel-Knopf statt `autoplay` zu setzen.
21. **SSE-Verbindungen brauchen einen Herzschlag.** Ohne periodische Kommentarzeile trennen Proxys und manche Browser eine lange offene Verbindung, in der lange nichts passiert (Tagesplan und Tageszusammenfassung sind seltene Ereignisse).
22. **`DOCKER-USER` betrifft auch hier nichts, aber der interne Netzverkehr zwischen App und STT-Dienst darf nicht mit dem Egress verwechselt werden.** Der Stack-interne Weg app→stt bleibt im internen Compose-Netz und ist von der Egress-Sperre in `docs/netzwerk.md` nicht betroffen; er soll es auch nicht sein.
23. **Eine indexbasierte CalDAV-UID ist nicht deterministisch genug.** Ein Sprachmodell liefert Termine nicht zwingend in derselben Reihenfolge. UID aus Titel und Beginn hashen, nicht aus der Position in der Liste, siehe ADR-0012.
24. **`ffmpeg` gehoert in den Anwendungscontainer, nicht in den STT-Dienst.** Die Normalisierung ist bewusst an einer Stelle, damit der Transkriptionsdienst nicht von Browser-Codec-Eigenheiten abhaengt.

---

## 13. Aenderungen v3.0 nach v3.1

| Was | v3.0 | v3.1 | Grund |
|---|---|---|---|
| Container-Laufzeit | rootless Podman, Quadlets, kein docker-compose | rootless Docker, Docker Compose | Entscheidung des Nutzers, ADR-0001 |
| Regel 5 | Podman-Formulierung | Docker-Formulierung | dito |
| CalDAV | offen | Radicale als lokaler Container | Entscheidung des Nutzers, ADR-0002 |
| Modellwahl | offen | alle drei Kandidaten vergleichen | Entscheidung des Nutzers, ADR-0003 |
| RAM-Budget | 7,0 GB | 7,5 GB | Radicale plus Docker-Overhead |
| Repo-Struktur | `deploy/quadlets/` | `deploy/compose.yml`, `deploy/systemd/` | Folge von ADR-0001 |
| Phase-1-DoD | 9 Punkte | 12 Punkte | rootless Docker, Compose-Stack, Radicale |
| Fehlerquellen | 12 | 19 | sieben Docker-spezifische Fallstricke |
| Testset | nicht beschrieben | Abschnitt 5.2 | Modellvergleich braucht feste Kriterien |

---

## 14. Aenderungen v3.1 nach v3.2

Phase 2 gebaut. Zwei Vorentscheidungen waren dafuer noetig, siehe Abschnitt 9:

| Was | v3.1 | v3.2 | Grund |
|---|---|---|---|
| ADR-0006, Ort von Whisper | offen | eigener Dienst `stt`, Piper im Anwendungsprozess | Konsistenz mit llama/radicale, RAM-Budget hatte die Trennung schon vorweggenommen |
| Zustellung unaufgeforderter Ansagen | nicht festgelegt | SSE mit Nachhol-Mechanismus, ADR-0011 | Handoff liess offen, wie eine proaktive Ansage einen Nutzer ohne offene Seite erreicht |
| CalDAV-UID-Ableitung | "aus der Quell-Aeusserung", Verfahren offen | Hash aus Aeusserung, Titel, Beginn, nicht aus Listenposition, ADR-0012 | Reihenfolge der vom Modell gelieferten Termine ist nicht garantiert stabil |
| Datenmodell | 7 Tabellen | 8 Tabellen, `ansage` dazu | Folge von ADR-0011 |
| Kalender-Client | offene Bibliothekswahl | icalendar plus httpx, kein CalDAV-Paket | leichter, ein PUT genuegt fuer den Anwendungsfall |
| Fehlerquellen | 19 | 24 | fuenf phase-2-spezifische Fallstricke |

---

## 15. Aenderungen v3.2 nach v3.3

Auf ausdruecklichen Nutzerwunsch: kein Ansible mehr, siehe ADR-0014.

| Was | v3.2 | v3.3 | Grund |
|---|---|---|---|
| Installation | `deploy/bootstrap.sh`, fuehrt Ansible-Rolle lokal aus | `deploy/setup.sh`, reines Bash, kein Ansible | Nutzerwunsch, ADR-0014 |
| Egress-Filterung | nftables-Regelsatz als Ansible-Vorlage, ADR-0004 | keine Umsetzung im Repo, Anforderung bleibt offen | Folge von ADR-0014 |
| Fernzugriff | WireGuard-Vorlage als Ansible-Rolle | keine Umsetzung im Repo, Anforderung bleibt offen | Folge von ADR-0014 |
| Phase-1-DoD | 12 Punkte, alle umsetzbar | 12 Punkte, Punkt 3 und 4 offen markiert | Folge von ADR-0014 |
| Regel 2 und 3 | mit Firewall-Umsetzung | ohne Umsetzung im Repo, Anforderung bleibt bestehen | Folge von ADR-0014 |

---

*Handoff v3.3 – CPU-first, Erstaufbau, rootless Docker, Phase 1 und 2 gebaut, kein Ansible mehr*
