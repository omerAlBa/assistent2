# Ein Skript, eine VM: deploy/bootstrap.sh

Siehe ADR-0013. Fuer den Fall, dass `punkt-core` die einzige zu verwaltende VM ist und
kein separater Ansible-Kontrollrechner mit SSH-Zugriff eingerichtet werden soll.

Das Skript baut nichts neu nach: es fuehrt dieselbe Ansible-Rolle aus, die auch von
einem Kontrollrechner aus laeuft (`deploy/ansible/README.md`), nur lokal auf der VM
selbst. Der nftables- und WireGuard-Regelsatz existiert dadurch weiterhin an genau
einer Stelle.

## Voraussetzungen

Vor dem ersten Aufruf muss stehen, was auch die Ansible-Rolle direkt braucht:

1. `deploy/ansible/group_vars/punkt.yml` mit den Netzangaben aus `docs/netzwerk.md`
   (LAN-Netz, DNS-Resolver, WireGuard-Port und -Adresse, mindestens ein Peer,
   SSH-Politik). Siehe `deploy/ansible/roles/punkt-core/defaults/main.yml` fuer die
   vollstaendige Liste der `AUSFUELLEN`-Werte.
2. Eine Konsolensitzung ueber Proxmox offen halten. Die Rolle stellt die Firewall
   scharf; ohne offenen Rueckweg kann ein Tippfehler in den Netzangaben aussperren.
3. Optional `deploy/bootstrap.env` (Vorlage: `deploy/bootstrap.env.beispiel`) mit den
   Download-Adressen fuer Sprachmodell, Piper-Stimme und Whisper. Ohne diese Datei
   laedt das Skript keine Modelle und der Stack startet erst, sobald sie von Hand
   unter `/opt/punkt/modelle` (oder wo auch immer die Repo-Kopie liegt) abgelegt
   wurden.

## Ablauf

```
rsync -a --exclude=.git --exclude=.claude ./ punkt-core:/opt/punkt/
ssh punkt-core
cd /opt/punkt
./deploy/bootstrap.sh
```

Der erste Durchlauf bricht regelmaessig an zwei Stellen ab, das ist beabsichtigt,
siehe HANDOFF.md Abschnitt 11 – keine erfundenen Zugangsdaten:

1. `/etc/punkt/punkt.env` wird aus der Vorlage angelegt und muss von Hand ausgefuellt
   werden (Datenbankpasswort, Radicale-Zugang, und so weiter).
2. `/etc/punkt/radicale-nutzer` muss nach `deploy/radicale/README.md` angelegt werden.

Nach beidem `./deploy/bootstrap.sh` erneut aufrufen. Es ist sicher, das Skript mehrfach
laufen zu lassen.

## Nur Modelle nachladen

Wenn nur `deploy/bootstrap.env` geaendert wurde (etwa ein anderes Sprachmodell fuer den
Vergleich aus ADR-0003) und der Rest schon steht:

```
./deploy/lade-modelle.sh
systemctl --user restart punkt-stack.service   # als Dienstnutzer
```

## Was danach noch fehlt

- Modellvergleich nach `tests/modellvergleich/README.md`, Entscheidung als ADR-0003
- Ende-zu-Ende-Test mit echtem Mikrofon und echtem Browser
- Der Whisper-Umwandlungspfad in `deploy/lade-modelle.sh` ist ungeprueft, siehe
  `deploy/models/whisper/README.md` und ADR-0013
