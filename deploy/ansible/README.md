# Ansible-Rolle punkt-core

Richtet die VM ein: Grundsystem, Dienstnutzer, rootless Docker, WireGuard, Firewall und
den Compose-Stack. Deckt die Phase-1-DoD-Punkte 1 bis 5 ab.

**Einfachster Weg fuer eine einzelne VM:** `deploy/bootstrap.sh` fuehrt diese Rolle
lokal auf `punkt-core` aus, ohne Kontrollrechner und ohne SSH-Einrichtung, und laedt
im Anschluss auch die Modelle. Siehe `deploy/README-bootstrap.md` beziehungsweise den
Abschnitt "Inbetriebnahme" im Haupt-README. Diese Datei hier beschreibt den Weg von
einem Kontrollrechner aus, etwa wenn spaeter mehr als eine VM verwaltet wird.

## Vor dem ersten Ausrollen

1. `inventory.beispiel.ini` nach `inventory.ini` kopieren und ausfuellen
2. `group_vars/punkt.yml` anlegen und die mit `AUSFUELLEN` markierten Netzwerte setzen,
   siehe `roles/punkt-core/defaults/main.yml` und `docs/netzwerk.md`
3. Konsolensitzung ueber Proxmox oeffnen. Die Rolle stellt die Firewall scharf; ohne
   offenen Rueckweg kann ein Tippfehler in `punkt_lan_netz` aussperren
4. Sammlungen installieren:
   `ansible-galaxy collection install ansible.posix community.general`

## Ausrollen

```
ansible-playbook playbook.yml
```

Die Rolle bricht bewusst ab, wenn etwas fehlt statt Werte zu erfinden:

- fehlende Netzangaben
- `/etc/punkt/punkt.env` noch mit leeren Werten
- `/etc/punkt/radicale-nutzer` nicht vorhanden

Das ist kein Fehler der Rolle, sondern die Aufforderung, diese Dinge von Hand zu
erledigen. Zugangsdaten werden nicht von Ansible erzeugt.

## Wartungsfenster

Egress ist gesperrt, siehe ADR-0004. Fuer Paket- und Modelldownloads:

```
ansible-playbook playbook.yml -e punkt_wartungsfenster=true
# Download durchfuehren, Hashes pruefen
ansible-playbook playbook.yml
```

Der zweite Aufruf baut die Ausnahme zurueck. Jeden Vorgang in `docs/netzwerk.md`
Abschnitt 6 eintragen.

## Reihenfolge des ersten Aufbaus

Die Rolle laesst sich nicht in einem Zug durchlaufen, weil dazwischen Dinge von Hand
erledigt werden muessen:

1. Erster Durchlauf. Bricht bei `punkt.env` ab. Grundsystem, Nutzer, Docker, WireGuard
   und Firewall stehen danach
2. `/etc/punkt/punkt.env` ausfuellen, Radicale-Nutzerdatei anlegen
3. Wartungsfenster oeffnen, Images bauen, Modell laden und pruefen
4. Zweiter Durchlauf ohne Wartungsfenster. Der Stack startet
5. `deploy/smoke.sh` als Dienstnutzer ausfuehren

## Was die Rolle nicht macht

- Kein Checkmk-Agent. Die Ueberwachung des Swap-Verbrauchs aus HANDOFF.md 3.1 wird
  ausserhalb dieses Repos eingerichtet
- Keine Backups. Offener Punkt in ADR-0002
- Kein Git-Auschecken. Die Quellen werden vom Steuerrechner kopiert, solange kein
  Git-Remote festgelegt ist
