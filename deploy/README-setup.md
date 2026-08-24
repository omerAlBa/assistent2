# Ein Skript, eine VM: deploy/setup.sh

Siehe ADR-0014. Loest `deploy/bootstrap.sh` und die Ansible-Rolle aus ADR-0013 ab: kein
Ansible, kein Kontrollrechner, kein WireGuard, kein nftables. `deploy/setup.sh` ist ein
reines Bash-Skript, das direkt auf `punkt-core` als root laeuft.

Netzisolierung (Egress-Firewall, VPN) ist damit keine Aufgabe dieses Repos mehr. Wer das
braucht, muss es getrennt aufbauen. HANDOFF.md Regel 2 und 3 sowie Phase-1-DoD Punkt 3
und 4 bleiben deshalb als offene Anforderung stehen, siehe `docs/netzwerk.md`.

## Voraussetzungen

1. Eine Adresse, unter der die Oberflaeche erreichbar sein soll, zum Beispiel die
   LAN-Adresse der VM. Sie steht im Serverzertifikat und muss beim Aufruf als
   `PUNKT_BIND_ADRESSE` gesetzt werden. Wird nicht geraten.
2. Optional `deploy/bootstrap.env` (Vorlage: `deploy/bootstrap.env.beispiel`) mit den
   Download-Adressen fuer Sprachmodell, Piper-Stimme und Whisper. Ohne diese Datei
   laedt das Skript keine Modelle und der Stack startet erst, sobald sie von Hand
   unter `/opt/punkt/modelle` (oder wo auch immer die Repo-Kopie liegt) abgelegt
   wurden.

## Ablauf

```
rsync -a --exclude=.git --exclude=.claude ./ punkt-core:/opt/punkt/
ssh punkt-core
cd /opt/punkt
PUNKT_BIND_ADRESSE=192.168.1.50 ./deploy/setup.sh
```

Der erste Durchlauf bricht regelmaessig an zwei Stellen ab, das ist beabsichtigt, siehe
HANDOFF.md Abschnitt 11 – keine erfundenen Zugangsdaten:

1. `/etc/punkt/punkt.env` wird aus der Vorlage angelegt und muss von Hand ausgefuellt
   werden (Datenbankpasswort, Radicale-Zugang, und so weiter).
2. `/etc/punkt/radicale-nutzer` muss nach `deploy/radicale/README.md` angelegt werden.

Nach beidem `PUNKT_BIND_ADRESSE=192.168.1.50 ./deploy/setup.sh` erneut aufrufen. Es ist
sicher, das Skript mehrfach laufen zu lassen.

## Nur Modelle nachladen

Wenn nur `deploy/bootstrap.env` geaendert wurde (etwa ein anderes Sprachmodell fuer den
Vergleich aus ADR-0003) und der Rest schon steht:

```
./deploy/lade-modelle.sh
systemctl --user restart punkt-stack.service   # als Dienstnutzer
```

## Was danach noch fehlt

- Egress-Firewall und WireGuard, siehe ADR-0014 und `docs/netzwerk.md` – offene
  Anforderung, nicht mehr Teil dieses Skripts
- Modellvergleich nach `tests/modellvergleich/README.md`, Entscheidung als ADR-0003
- Ende-zu-Ende-Test mit echtem Mikrofon und echtem Browser
- Der Whisper-Umwandlungspfad in `deploy/lade-modelle.sh` ist ungeprueft, siehe
  `deploy/models/whisper/README.md`
