# Entscheidungen

Architekturentscheidungen zu punkt. Ein Abschnitt pro Entscheidung, aufsteigend
numeriert, nichts nachtraeglich umschreiben. Wird eine Entscheidung revidiert, bekommt
sie den Status "ersetzt durch ADR-xxxx" und die neue Entscheidung einen eigenen
Abschnitt.

Status-Werte: `angenommen`, `offen`, `abgelehnt`, `ersetzt`.

---

## ADR-0001 – Rootless Docker mit Compose statt rootless Podman mit Quadlets

Datum 2026-08-22. Status: angenommen.

### Kontext

Handoff v3.0 schrieb in Regel 5 rootless Podman mit Quadlets fest und schloss
`docker-compose` ausdruecklich aus. Der Nutzer hat entschieden, stattdessen Docker zu
verwenden, und aus drei vorgelegten Varianten Docker Compose im rootless Modus gewaehlt.

### Entscheidung

Ein einzelner Compose-Stack in `deploy/compose.yml`, ausgefuehrt von einem rootless
Docker-Daemon im User-Slice des Dienstnutzers. Autostart ueber genau eine
systemd-User-Unit `punkt-stack.service`, die `docker compose up -d --wait` aufruft.
Podman und Quadlets entfallen vollstaendig. Rootful Docker ist ausgeschlossen.

Regel 5 des Handoffs lautet damit: "Rootless Docker, Docker Compose."

### Begruendung

Ein Compose-File beschreibt fuenf Dienste samt Netz, Volumes, Healthchecks und
Speichergrenzen kompakter und pruefbarer als fuenf einzelne Units. Die Regel
"kein docker-compose" aus v3.0 war an Podman gebunden und ist mit dem Wechsel
gegenstandslos. Rootless bleibt verbindlich, weil damit ein Ausbruch aus einem
Container nicht direkt root auf `punkt-core` bedeutet.

### Folgen

- `deploy/quadlets/` entfaellt, `deploy/compose.yml` und `deploy/systemd/` kommen dazu.
- Rootless Docker braucht Subuid- und Subgid-Bereiche fuer den Dienstnutzer,
  `loginctl enable-linger`, und `DOCKER_HOST` auf den User-Socket.
- Ports unter 1024 sind ohne zusaetzliche Capability nicht veroeffentlichbar. Die App
  laeuft auf 8443. Die Portnummer steht damit in der PWA-URL, es gibt keinen Reverse
  Proxy, der sie versteckt.
- Die Egress-Filterung aendert sich grundlegend, siehe ADR-0004.
- RootlessKit und der Netz-Treiber kosten Arbeitsspeicher. RAM-Budget in 3.1 angepasst.
- Ein zweiter Effekt von rootless: Der Container-Netzstack ist langsamer als bei
  rootful. Fuer diesen Aufbau irrelevant, es gibt keinen Durchsatzbedarf.

### Verworfene Alternativen

- **Rootless Docker plus systemd-Units pro Dienst.** Naeher an den Quadlets aus v3.0
  und feingranularer in Abhaengigkeiten und Neustartverhalten, aber deutlich mehr
  Schreibarbeit und fuenf Stellen, an denen dieselbe Netz- und Volume-Definition
  auseinanderlaufen kann.
- **Rootful Docker.** Einfacher einzurichten, aber schwaechere Isolation. In einer VM,
  die vom Telefon aus erreichbar sein soll, nicht angemessen.

---

## ADR-0002 – Radicale als lokaler CalDAV-Server

Datum 2026-08-22. Status: angenommen.

### Kontext

Handoff v3.0 liess offen, ob ein CalDAV-Server vorhanden ist. Es ist keiner vorhanden.

### Entscheidung

Radicale laeuft als eigener Container im Compose-Stack. Speicherung in einem benannten
Volume. Authentifizierung per htpasswd mit bcrypt. Radicale veroeffentlicht keinen Port
nach aussen und ist nur ueber das interne Compose-Netz erreichbar; punkt spricht es
ueber den Servicenamen an.

### Begruendung

Vollstaendig lokal, damit vereinbar mit Regel 1 und Regel 3. Keine Abhaengigkeit von
Fremdinfrastruktur, kein zusaetzlicher Egress-Bedarf. Radicale ist klein genug fuer das
knappe RAM-Budget.

### Folgen

- RAM-Budget in 3.1 um 0,2 GB erhoeht.
- Phase-1-DoD bekommt einen eigenen Punkt fuer Radicale.
- Der Zugang zum Kalender vom Telefon aus ist in diesem Aufbau **nicht** vorgesehen,
  weil Radicale keinen Port veroeffentlicht. Wenn das spaeter gewuenscht ist, braucht es
  eine eigene Entscheidung ueber Portfreigabe an das dann verwendete Interface und ueber
  TLS fuer Radicale.
- Radicale-Zugangsdaten liegen in `/etc/punkt/punkt.env`, nicht im Repo.
- Backup des Radicale-Volumes ist noch nicht geregelt. Offener Punkt, gehoert nicht in
  Phase 1, muss aber vor produktiver Nutzung entschieden werden.

### Verworfene Alternativen

- **Vorhandener externer CalDAV-Server.** Existiert nicht.
- **Entscheidung auf Phase 2 verschieben.** Haette das Datenmodell und die
  Fehlerbehandlung fuer `caldav_uid` ohne pruefbare Gegenstelle gelassen.

---

## ADR-0003 – Modellwahl interaktive Stufe

Datum 2026-08-22. Status: offen.

### Kontext

Handoff 5.1 nennt drei Kandidaten fuer die interaktive Stufe von 3B bis 4B: IBM
Granite 4 in der kleinen Variante, Microsoft Phi-4-mini und Qwen3-4B. Alle drei sind
lizenzseitig unproblematisch, Apache 2.0 beziehungsweise MIT. Mistral scheidet in dieser
Groessenklasse wegen der Mistral Research License aus.

### Entscheidung

Noch nicht getroffen. Der Nutzer hat entschieden, alle drei zu vergleichen, statt vorab
zu waehlen. Diese Entscheidung wird nach dem Vergleich hier eingetragen und ersetzt
diesen Status.

### Vorgehen

Testset und Messwerte nach Handoff 5.2, abgelegt unter `tests/modellvergleich/`. Gleiche
Quantisierung, gleiche Threadzahl, gleiche Prompts. Waehrend des Vergleichs laeuft immer
nur ein Modell, nie zwei gleichzeitig, weil das RAM-Budget aus 3.1 sonst verletzt wird.

Bewertet werden: Token pro Sekunde, Latenz bis zum ersten Token, Extraktionsgenauigkeit
gegen die erwarteten JSON-Ergebnisse, Anzahl ungueltiger JSON-Ausgaben, RSS des
Prozesses. Bewertung von Hand, nicht durch ein Modell.

### Offene Frage zur Herkunft

Qwen ist im Deutschen erfahrungsgemaess am staerksten und kommt von Alibaba. Da die
Gewichte lokal laufen und Egress geblockt ist, fliessen keine Daten ab. Die Frage ist
Lieferkette und Herkunft, nicht Datenschutz. Falls der Vergleich Qwen als bestes Modell
ausweist, ist das eine bewusste Abwaegung, die hier zu dokumentieren ist.

---

## ADR-0004 – Egress-Filterung bei rootless Docker

Datum 2026-08-22. Status: Umsetzung entfernt, Anforderung bleibt offen, siehe ADR-0014
(2026-08-24). Der Rest dieses Eintrags beschreibt den seinerzeit entworfenen, inzwischen
entfernten Regelsatz und bleibt als Referenz stehen, falls Egress-Filterung spaeter
erneut aufgebaut wird.

### Kontext

Regel 3 verlangt Egress default deny fuer die VM, und die Phase-1-DoD verlangt einen
dokumentierten Test, dass ein Ausgangsversuch aus dem Container und aus der VM geblockt
und geloggt wird.

Bei rootful Docker manipuliert der Daemon die Firewall selbst und der uebliche Weg
fuehrt ueber die Kette `DOCKER-USER`. Bei rootless Docker gilt das nicht. Der
Container-Verkehr verlaesst den Netz-Namespace ueber RootlessKit und erscheint auf dem
VM-Interface als Verkehr des Dienstnutzers. Eine Regel in `DOCKER-USER` waere hier
wirkungslos, und zwar unauffaellig wirkungslos: Sie wuerde existieren, nichts filtern,
und niemand haette einen Fehler gesehen.

### Entscheidung

Die Filterung findet ausschliesslich in nftables in der VM statt, in der `output`-Kette,
mit `policy drop` und Ausnahmen, die an die UID des Dienstnutzers gebunden sind
(`meta skuid`). Ergaenzend bleibt die Proxmox-VM-Firewall aktiv. In `docker` wird nichts
konfiguriert, was Filterung vortaeuschen koennte.

Der Nachweis erfolgt zweistufig und wird in `docs/netzwerk.md` protokolliert:

1. Ausgangsversuch von der VM selbst
2. Ausgangsversuch aus einem Container im Stack

Beide muessen scheitern und einen Log-Eintrag erzeugen. Der Test gilt nur als
bestanden, wenn der Log-Eintrag vorliegt; ein blosser Timeout ist kein Nachweis.

### Folgen

- Downloads von Modellen und Paketen brauchen ein bewusstes Wartungsfenster, in dem die
  Ausnahme zeitlich begrenzt gesetzt und danach entfernt wird.
- Der Regelsatz liegt in `deploy/nftables/punkt.nft` und ist Teil der Ansible-Rolle.
- Modell-Hashes in `deploy/models/HASHES` sind damit sicherheitsrelevant, weil der
  Download im offenen Fenster stattfindet.

---

## ADR-0005 – Ein Uvicorn-Worker, kein Prozessmanager

Datum 2026-08-22. Status: angenommen.

### Kontext

APScheduler laeuft laut Handoff 5 im Prozess, ohne externe Queue. Mit mehreren
Uvicorn-Workern wuerde jeder Worker seinen eigenen Scheduler starten und Jobs mehrfach
ausloesen. Der Wechsel auf Compose macht diese Falle leichter zu stellen, weil ein
`command` mit `--workers` schnell hingeschrieben ist.

### Entscheidung

Der App-Container startet genau einen Uvicorn-Prozess ohne `--workers` und ohne
Prozessmanager davor. Skalierung des App-Dienstes in Compose ist ausgeschlossen; der
Dienst darf nicht mit `--scale` betrieben werden.

### Begruendung

Ein einzelner Nutzer, keine Parallellast, und Inferenz ist ohnehin durch
Speicherbandbreite begrenzt. Mehrere Worker wuerden nichts beschleunigen und drei
Probleme schaffen: doppelte Jobs, doppelt geladene Modelle, und ein gerissenes
RAM-Budget.

### Folgen

- Lang laufende Arbeit darf den Event-Loop nicht blockieren. Transkription und Inferenz
  laufen im Thread-Pool oder gegen den llama.cpp-Server, nicht synchron im Handler.
- Wenn spaeter doch mehrere Worker noetig werden, braucht es vorher Job-Locking in der
  Datenbank und eine neue Entscheidung.

---

## ADR-0006 – Wo faster-whisper laeuft

Datum 2026-08-22, entschieden 2026-08-22 zu Beginn von Phase 2. Status: angenommen.

### Kontext

Der Stack in Handoff 5 nennt faster-whisper als Bibliothek, das RAM-Budget in 3.1 fuehrt
es als eigene Zeile. Damit war nicht festgelegt, ob das Modell im App-Container geladen
wird oder in einem eigenen Dienst laeuft. Musste vor Phase-2-DoD-Punkt 2 entschieden
werden, weil Audio-Pfade und Loeschlogik davon abhaengen.

### Optionen

- **Im App-Container.** Ein Prozess weniger, kein interner HTTP-Sprung, Modell einmal
  im Speicher. Nachteil: Jeder Neustart der App laedt Whisper neu, und ein Fehler in der
  Transkription reisst den ganzen Dienst mit.
- **Eigener Dienst.** Getrennt neustartbar, klare Speichergrenze pro Container.
  Nachteil: ein weiterer Container, Audio muss ueber das interne Netz.

### Entscheidung

Eigener Dienst `stt`, dieselbe Bauweise wie `llama` und `radicale`: eigenes Image aus
`deploy/images/stt`, eigener Healthcheck, eigene Speichergrenze im Compose-Stack.

Piper laeuft dagegen **im** Anwendungscontainer, nicht als eigener Dienst: das
RAM-Budget in HANDOFF.md 3.1 fuehrt Piper zusammen mit FastAPI und APScheduler in einer
Zeile, waehrend Whisper eine eigene Zeile bekommt. Das Budget selbst hat die Trennung
schon vorweggenommen, ADR-0006 macht sie nur ausdruecklich.

### Begruendung

Whisper ist mit rund 1,5 GB die zweitgroesste Speicherzeile nach dem Sprachmodell. Ein
Fehler in der Transkription (etwa ein kaputtes Audioformat, das trotz Normalisierung
durchrutscht) darf nicht die Anwendung mitreissen, die auch Fragen beantwortet, den
Zeitplaner und die SSE-Verbindungen der Ansagen haelt. Die zusaetzliche Klarheit einer
festen Speichergrenze fuer genau diesen Dienst wiegt den HTTP-Sprung uebers interne
Netz auf, der bei rootless Docker ohnehin lokal und schnell ist.

### Folgen

- `app/stt/klient.py` spricht den Dienst per HTTP an, analog zu `app/llm/client.py`.
- Der Dienst nimmt nur bereits normalisiertes 16-kHz-Mono-WAV entgegen. Die
  Format-Normalisierung (HANDOFF.md 12.3) bleibt im Anwendungscontainer, damit der
  STT-Dienst nicht von Browser-Eigenheiten abhaengt und ffmpeg nur an einer Stelle
  gebraucht wird.
- RAM-Budget in HANDOFF.md 3.1 unveraendert: Whisper und Piper standen dort schon als
  getrennte Zeilen, siehe HANDOFF.md 7,5-GB-Tabelle.

---

## ADR-0007 – Dimension der Notiz-Einbettung

Datum 2026-08-22. Status: angenommen, mit offenem Teil.

### Kontext

`notiz.embedding` ist eine pgvector-Spalte. pgvector verlangt fuer einen Index eine feste
Dimension, und die Dimension haengt am Einbettungsmodell. Das Einbettungsmodell ist noch
nicht gewaehlt; es wird erst in Phase 2 gebraucht, wenn Notizen durchsucht werden.

### Entscheidung

Die erste Migration legt die Spalte mit Dimension 768 an. 768 ist die uebliche Dimension
kleiner mehrsprachiger Einbettungsmodelle und damit die wahrscheinlichste Wahl. Die
Auswahl des Modells selbst bleibt offen.

Kein Index auf der Spalte in der ersten Migration: ein ivfflat-Index braucht Daten zum
Anlernen und ist bei wenigen Notizen langsamer als ein vollstaendiger Durchlauf.

### Folgen

- Faellt die Wahl auf ein Modell mit anderer Dimension, braucht es eine neue Migration.
  Solange keine Notizen mit Einbettung existieren, ist das ein Einzeiler
- Die Dimension steht an zwei Stellen: `EINBETTUNG_DIMENSION` in `app/db/models.py` und
  in der Migration 0001. Migrationen duerfen keine wandernde Konstante importieren,
  sonst aendert sich rueckwirkend, was eine alte Migration tut

---

## ADR-0008 – Eigene Images aus den Quellen, zentrale Versionsfestlegung

Datum 2026-08-22. Status: angenommen.

### Kontext

Der Stack braucht llama.cpp, Radicale, PostgreSQL mit pgvector und die Anwendung selbst.
Regel 3 sperrt den Egress, Regel 10 schliesst bestimmte Herkuenfte aus, und Modelle
werden gegen Hashes geprueft. Fertige Fremd-Images stehen dazu im Widerspruch: sie sind
eine Lieferkette, die niemand geprueft hat.

### Entscheidung

- llama.cpp und Radicale werden als eigene Images gebaut. llama.cpp aus einem festen
  Git-Tag mit Uebersetzungsoptionen fuer Zen 3, also AVX2 und FMA, ohne AVX-512.
  Radicale aus einer festgelegten PyPI-Version
- PostgreSQL kommt als `pgvector/pgvector:pg17`. Ein eigener Bau von PostgreSQL samt
  Erweiterung waere Aufwand ohne Gewinn
- Alle Versionen stehen an einer Stelle: `deploy/versionen.env`. Kein `latest`, kein
  `master`
- Die Python-Abhaengigkeiten der Anwendung werden aus `requirements.lock` mit
  `--require-hashes` installiert. Die Lock-Datei entsteht im Wartungsfenster auf der VM
  und wird committet. Der STT-Dienst (ADR-0006) bekam in Phase 2 dieselbe Behandlung
  mit einer eigenen `deploy/images/stt/requirements.lock`, unabhaengig von der des
  Anwendungscontainers

### Folgen

- Der erste Bau braucht ein Wartungsfenster und dauert, llama.cpp wird uebersetzt
- Die Versionen in `deploy/versionen.env` wurden ohne Netzzugang eingetragen und sind
  Vorgaben, keine geprueften Tatsachen. Vor dem ersten Bau ist jede Zeile zu pruefen.
  Das steht auch als Warnung in der Datei
- Solange eine `requirements.lock` fehlt, baut das jeweilige Image ungebunden und
  schreibt eine Warnung. Das ist ein Uebergangszustand, kein Dauerzustand, gilt fuer
  den Anwendungscontainer und den STT-Dienst gleichermassen

---

## ADR-0009 – Oberflaeche ohne CDN und ohne JavaScript-Pflicht

Datum 2026-08-22. Status: angenommen.

### Kontext

Der Stack setzt auf HTMX. Der uebliche Weg ist ein Verweis auf ein CDN. Das ist hier
ausgeschlossen: Regel 1 und Regel 3 gelten auch fuer den Browser, und eine Seite, die
beim Laden nach draussen greift, waere ein Bruch dieser Regeln mit Ansage.

### Entscheidung

`htmx.min.js` wird lokal ausgeliefert und im Wartungsfenster geladen, mit Pruefsumme in
`app/ui/static/HERKUNFT.md`. Zusaetzlich funktioniert die Oberflaeche ohne HTMX: das
Formular ist ein gewoehnliches POST-Formular. Der Server erkennt am Kopf `HX-Request`,
ob er die ganze Seite oder nur den Antwortteil liefert.

### Begruendung

Die Bedienbarkeit soll nicht daran haengen, dass eine JavaScript-Datei vorhanden und
fehlerfrei geladen ist. Der Aufwand dafuer ist eine Bedingung in einer Funktion.

### Folgen

- Ohne die Datei laedt die Seite eine fehlende Ressource und arbeitet trotzdem. Das ist
  gewollt und in HERKUNFT.md beschrieben
- Der Wartehinweis mit der erwarteten Dauer wird von HTMX gesteuert. Ohne HTMX sieht der
  Nutzer stattdessen einen normalen Seitenaufbau, der eben 10 bis 30 Sekunden dauert

---

## ADR-0010 – Zugang ueber Klientenzertifikate, nicht ueber ein Passwort

Datum 2026-08-22. Status: angenommen.

### Kontext

Der Stack hat keinen Reverse Proxy, Uvicorn spricht TLS direkt. Es braucht eine
Zugangskontrolle, auch wenn der Dienst nur ueber einen Tunnel erreichbar sein sollte:
ein Tunnel schuetzt den Transportweg, nicht vor einem fremden Geraet mit gueltigem
Tunnelzugang. Seit ADR-0014 gibt es ohnehin keinen Tunnel mehr im Repo, die
Client-Zertifikatspflicht bleibt deshalb die einzige Zugangskontrolle.

### Entscheidung

Gegenseitige Authentisierung mit einer eigenen kleinen CA. Der Server verlangt ein
Klientenzertifikat, ausgestellt fuer Rechner und Telefon. Kein Passwort, keine
Sitzungsverwaltung, keine Anmeldemaske. Erzeugt wird alles mit
`deploy/tls/erzeuge-zertifikate.sh`, die CA-Schluesseldatei bleibt auf der VM.

### Begruendung

Ohne Anmeldemaske gibt es keine Sitzungen, keine Passwort-Speicherung und keine
Anmeldefehlerbehandlung. Wer kein Zertifikat hat, wird von der TLS-Schicht abgewiesen und
erreicht den Anwendungscode nicht. Fuer einen Nutzer mit zwei Geraeten ist das der
kleinere Aufbau.

### Folgen

- Der Container-Healthcheck braucht ein eigenes Klientenzertifikat, sonst kann er den
  eigenen Dienst nicht abfragen. Deshalb `gesundheit.pem`
- Das Telefon braucht eine PKCS12-Datei; Einzeldateien lassen sich dort nicht importieren
- Zertifikate laufen ab, voreingestellt nach 825 Tagen. Ein Kalendereintrag dafuer ist
  sinnvoll, sobald der Kalender laeuft
- Ein verlorenes Geraet bedeutet: neue CA oder eine Sperrliste. Fuer zwei Geraete ist
  neu ausstellen der einfachere Weg

---

## ADR-0011 – Zustellung unaufgeforderter Ansagen per SSE mit Nachhol-Mechanismus

Datum 2026-08-22. Status: angenommen.

### Kontext

Funktion 5 verlangt, dass Piper unaufgefordert spricht: Tagesplan morgens,
Tageszusammenfassung abends, ausgeloest vom Zeitplaner, nicht von einer Nutzeraktion.
Bedienung laeuft aber ueber den Browser, und HANDOFF.md legt nirgends fest, wie eine
Ansage einen Nutzer erreicht, der gerade keine Seite offen hat. Diese Luecke war vor
dem Bau von Phase 2 zu schliessen, weil sie bestimmt, welche Infrastruktur entsteht.

### Entscheidung

Der Nutzer hat entschieden: Ansagen werden nur zugestellt, solange ein Browser-Tab
offen ist, per Server-Sent-Events auf `GET /v1/ansagen/strom`. Ist keine Verbindung
offen, wenn der Zeitplaner eine Ansage erzeugt, liegt sie in der neuen Tabelle
`ansage` bereit und wird beim naechsten Aufruf von `GET /v1/ansagen/unabgeholt`
nachgeholt.

Uebertragen wird ueber SSE nur die Kennung der Ansage, nicht Text und Audio direkt: der
Browser holt beides per REST nach. Kein Autoplay der Audiodatei, Browser blockieren Ton
ohne vorausgehende Nutzerinteraktion ohnehin; die UI zeigt einen Abspiel-Knopf.

### Begruendung

Die beiden Alternativen scheiden aus:

- **Web-Push ueber die PWA** erreicht auch ein gesperrtes Telefon, laeuft aber
  technisch immer ueber die Push-Server von Google, Mozilla oder Apple. Es gibt keinen
  rein lokalen Weg dafuer, das stuende im Widerspruch zu Regel 1.
- **Server hat Lautsprecher** wurde bei der Entscheidung verworfen; es ist keine
  Audioausgabe an `punkt-core` bekannt. Sollte sich das aendern, ist das eine neue
  Entscheidung, kein Widerruf dieser hier.

SSE ohne zusaetzliche Infrastruktur (kein Redis, keine Nachrichtenwarteschlange, siehe
HANDOFF.md Abschnitt 5) passt zum Rest des Aufbaus und haelt die Zusage aus Regel 1 und
Regel 3 ein.

### Folgen

- Eine Ansage, die entsteht, waehrend kein Tab offen ist, wird nicht "nachgesprochen",
  sobald die Seite wieder geoeffnet wird, sondern nur als Text- und Audiokarte
  nachgereicht. Das ist eine bewusste Einschraenkung, keine Einschraenkung des
  DoD-Punkts: es wird ueberhaupt gesprochen, sobald jemand die Seite oeffnet.
- `app/ansagen/verteiler.py` haelt Abonnenten nur im Prozessspeicher, siehe ADR-0005:
  es gibt ohnehin nur einen Anwendungsprozess.
- Ein Herzschlag-Kommentar alle 20 Sekunden haelt die SSE-Verbindung durch Proxys und
  Browser-Zeitgrenzen hindurch offen.
- Kein Nachweis, dass eine Ansage tatsaechlich gehoert wurde, nur dass sie zugestellt
  oder abgeholt wurde. Fuer diesen Aufbau ausreichend.

---

## ADR-0012 – Deterministische CalDAV-UID aus Titel und Beginn, nicht aus Listenposition

Datum 2026-08-22. Status: angenommen.

### Kontext

HANDOFF.md 12.7 verlangt eine deterministische `caldav_uid`, damit eine erneute
Auswertung derselben Aufnahme keinen zweiten Kalendereintrag erzeugt. Die naheliegende
Ableitung waere `quelle_aeusserung_id` plus Position in der Terminliste der
Modellantwort.

### Entscheidung

Die UID wird stattdessen aus `quelle_aeusserung_id`, dem normalisierten Titel und dem
Beginn gehasht (SHA-256, gekuerzt), siehe `app.kalender.caldav.leite_uid_ab`.

### Begruendung

Ein Sprachmodell liefert bei zwei Anfragen mit demselben Diktat nicht notwendig
dieselbe Reihenfolge der erkannten Termine. Eine indexbasierte UID waere in diesem Fall
bei der zweiten Auswertung falsch einem anderen Termin zugeordnet und haette entweder
einen Duplikat-Termin oder einen ueberschriebenen falschen Termin zur Folge, je nachdem
wie Radicale reagiert. Titel und Beginn sind stabiler: solange das Modell denselben
Termin inhaltlich gleich erkennt, bleibt die UID gleich, unabhaengig von der
Position in der Liste.

### Folgen

- Erkennt das Modell bei einer erneuten Auswertung denselben Termin mit leicht
  anderem Titel (etwa andere Gross-/Kleinschreibung ausserhalb der Normalisierung im
  Hash), entsteht trotzdem ein zweiter Eintrag. Das ist eine bekannte Grenze, keine
  Fehlfunktion: vollstaendige Textaehnlichkeit zu pruefen waere deutlich aufwendiger
  und ist fuer den Erstaufbau nicht vorgesehen.
- Zwei tatsaechlich verschiedene Termine mit identischem Titel und identischem Beginn
  aus derselben Aeusserung wuerden dieselbe UID erhalten und einander ueberschreiben.
  In der Praxis unwahrscheinlich (ein Diktat nennt denselben Termin nicht zweimal
  identisch), aber nicht ausgeschlossen.

---

## ADR-0013 – Ein Installationsskript, das die Ansible-Rolle lokal ausfuehrt

Datum 2026-08-22. Status: durch ADR-0014 aufgehoben (2026-08-24). `deploy/bootstrap.sh`
und die Ansible-Rolle sind aus dem Repo entfernt, siehe ADR-0014. Der Rest dieses
Eintrags bleibt als Begruendung fuer die damalige Entscheidung stehen.

### Kontext

Der Nutzer wollte ein einzelnes Skript, das er auf `punkt-core` hochlaedt und laufen
laesst, und das "alles installiert, Docker-Systeme erstellt, ready to go". Die
bestehende Ansible-Rolle aus Phase 1 erledigt bereits alles Notwendige, ist aber fuer
den Betrieb von einem Kontrollrechner aus mit Inventar und SSH-Zugriff ausgelegt.

### Entscheidung

`deploy/bootstrap.sh` fuehrt dieselbe Ansible-Rolle **lokal** aus
(`ansible_connection=local`, kein SSH, kein Kontrollrechner), statt die Logik in Bash
nachzubauen. Ein neuer Rollen-Schalter `punkt_lokal_quelle` ueberspringt den
rsync-Schritt, weil Quelle und Ziel bei einem lokalen Lauf dieselbe hochgeladene Kopie
sind. `deploy/lade-modelle.sh` ergaenzt das Wartungsfenster fuer Modell-Downloads
(gesteuert ueber `deploy/bootstrap.env`, Vorlage `deploy/bootstrap.env.beispiel`), und
`deploy/bootstrap.sh` ruft am Ende `deploy/smoke.sh` auf.

### Begruendung

Eine zweite, in Bash nachgebaute Fassung der nftables- und WireGuard-Konfiguration
haette exakt das Problem geschaffen, das `docs/netzwerk.md` schon in Phase 1 als Grund
nennt, warum der nftables-Regelsatz nur als eine Jinja-Vorlage existiert: "Zwei Ablagen
fuer denselben Regelsatz wuerden auseinanderlaufen." Ein Wrapper, der dieselbe Rolle
lokal aufruft statt sie zu duplizieren, gibt dem Nutzer die gewuenschte Bedienung
("ein Skript hochladen und laufen lassen") ohne dieses Risiko.

### Folgen

- Die Rolle bleibt die einzige Quelle fuer Firewall und WireGuard, egal ob sie von
  einem Kontrollrechner oder lokal aufgerufen wird.
- Der erste Aufruf bricht regelmaessig ab, an `/etc/punkt/punkt.env` oder der
  Radicale-Nutzerdatei: gewollt, siehe HANDOFF.md Abschnitt 11, keine erfundenen
  Zugangsdaten.
- `deploy/ansible/inventory.lokal.ini` wird bei jedem Lauf neu geschrieben und gehoert
  nicht von Hand gepflegt, siehe `.gitignore`.
- Die Ansible-Rolle vom Kontrollrechner aus (README in `deploy/ansible/README.md`)
  bleibt unveraendert nutzbar; `deploy/bootstrap.sh` ist eine zusaetzliche, keine
  ersetzende Bedienung.
- Der Whisper-Umwandlungspfad in `deploy/lade-modelle.sh` ist eine direkte Umsetzung
  der ohnehin schon als ungeprueft gekennzeichneten Schritte aus
  `deploy/models/whisper/README.md`, nicht zusaetzlich verifiziert.

---

## ADR-0014 – Kein Ansible mehr, kein WireGuard, kein nftables

Datum 2026-08-24. Status: angenommen.

### Kontext

Der Nutzer wollte ausdruecklich ein reines Shell-Skript ohne Ansible ("kein Ansible,
nichts") und ohne WireGuard fuer die Installation von `punkt-core`. Das widerspricht der
Begruendung aus ADR-0013, die eine zweite, in Bash nachgebaute Fassung der
nftables- und WireGuard-Konfiguration bewusst vermeiden wollte, um ein Auseinanderlaufen
zweier Ablagen fuer denselben Regelsatz zu verhindern.

Nach Ruecksprache: die Rolle soll nicht in Bash nachgebaut werden, sondern ersatzlos
entfallen. Der Nutzer hat bestaetigt, dass die Ansible-Rolle inklusive der WireGuard- und
nftables-Vorlagen komplett aus dem Repo entfernt wird, nicht nur ungenutzt liegen bleibt.

### Entscheidung

- `deploy/ansible/` ist geloescht, ebenso `deploy/bootstrap.sh` und
  `deploy/README-bootstrap.md`.
- `deploy/setup.sh` ersetzt beide: ein einzelnes, idempotentes Bash-Skript, das als root
  direkt auf der VM laeuft. Es deckt Grundsystem, Dienstnutzer, rootless Docker
  (ADR-0001) und das Ausbringen des punkt-Stacks ab – dieselben Schritte, die zuvor die
  Ansible-Rolle in `10-grundsystem.yml`, `20-nutzer.yml`, `30-docker-rootless.yml` und
  `60-punkt.yml` erledigt hat, jetzt direkt in Bash.
- Netzisolierung (Egress-Firewall, WireGuard) ist **keine** Aufgabe von `deploy/setup.sh`
  und wird nicht in Bash nachgebaut. Die vormaligen Aufgaben `40-wireguard.yml` und
  `50-nftables.yml` sowie die Jinja-Vorlagen `wg0.conf.j2` und `punkt.nft.j2` haben
  keinen Ersatz.
- `deploy/tls/erzeuge-zertifikate.sh` braucht weiterhin eine Adresse fuer das
  Serverzertifikat; die Variable heisst jetzt `BIND_ADRESSE` statt `WG_ADRESSE`, ohne
  WireGuard-Bezug. `deploy/lade-modelle.sh` ruft keinen Ansible-Lauf mehr auf, um ein
  Wartungsfenster zu oeffnen und zu schliessen, weil es keine Firewall mehr gibt, die
  das braeuchte.
- Die Anforderungen selbst – Regel 2 und 3 aus `HANDOFF.md` Abschnitt 2, Phase-1-DoD
  Punkt 3 und 4 – bleiben stehen und sind ab jetzt als **offen** markiert, nicht
  entfernt. `docs/netzwerk.md` beschreibt weiterhin die Anforderung, nicht mehr eine
  vorhandene Umsetzung. `deploy/smoke.sh` meldet diese beiden Punkte ab jetzt immer als
  UEBERSPRUNGEN, nicht als bestanden.

### Begruendung

Der Nutzerwunsch war eindeutig und wiegt schwerer als das in ADR-0013 vermiedene
Duplikationsrisiko: eine Bash-Fassung von nftables oder WireGuard wuerde genau dieses
Risiko wieder einfuehren, ohne dass ADR-0013 dagegen noch spricht, wenn die
Ansible-Fassung gar nicht mehr existiert. Ersatzlose Entfernung statt Nachbau vermeidet
diese zweite Ablage vollstaendig.

### Folgen

- Nach `deploy/setup.sh` ist `punkt-core` ohne Firewall und ohne VPN erreichbar, in
  welchem Netz auch immer die VM haengt. Wer das absichern will, muss es getrennt von
  diesem Repo aufbauen (eigene Firewall, ein eigenes VPN, oder Netzsegmentierung auf
  Hypervisor-Ebene).
- Phase-1-DoD ist damit auf 10 von 12 Punkten reduziert, bis eine neue Loesung fuer
  Egress-Filterung und Fernzugriff entschieden ist. Kein neuer ADR dafuer vorhanden,
  bewusst offen gelassen.
- Ein Kontrollrechner-Betrieb mit Ansible (`deploy/ansible/README.md`) ist nicht mehr
  moeglich, weil die Rolle geloescht ist. Wer das spaeter wieder braucht, muss sie neu
  schreiben.
