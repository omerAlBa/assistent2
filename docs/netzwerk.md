# Netzwerk

Netzplan, Firewall und Nachweise fuer `punkt-core`. Stand 2026-08-22, Status seit
2026-08-24 siehe unten.

**Status seit ADR-0014:** Die Ansible-Rolle, die nftables-Vorlage und die
WireGuard-Vorlage, auf die dieses Dokument sich bezieht, sind aus dem Repo entfernt.
`deploy/setup.sh` deckt sie nicht ab. Dieses Dokument beschreibt deshalb ab jetzt eine
**offene Anforderung** (HANDOFF.md Regel 2 und 3, Phase-1-DoD Punkt 3 und 4), keine
vorhandene Umsetzung. Alle Verweise auf konkrete Dateien unter `deploy/ansible/` sind
historisch und existieren nicht mehr.

Alles mit `AUSFUELLEN` markierte ist noch nicht festgelegt und muss vor der
Implementierung geklaert werden. Nichts davon raten.

---

## 1. Bekannte Rahmenbedingungen

```
Host                eva, Proxmox, Debian
VM                  punkt-core, Debian 13, 10 vCPU, 8 GB RAM
Firewall            nftables in der VM, zusaetzlich Proxmox-VM-Firewall
Tunnel              wg-quick in der VM, eine UDP-Portfreigabe am Router
Container           rootless Docker, ein Compose-Stack
```

Offen:

```
LAN-Adresse VM              AUSFUELLEN
LAN-Netz und Gateway        AUSFUELLEN
WireGuard-Netz              AUSFUELLEN, Vorschlag 10.10.0.0/24
WireGuard-Adresse der VM    AUSFUELLEN, Vorschlag 10.10.0.1
WireGuard-Port              AUSFUELLEN, hoher UDP-Port, nicht 51820
Peer Telefon                AUSFUELLEN
Peer Rechner                AUSFUELLEN
DNS-Resolver der VM         AUSFUELLEN
Dienstnutzer und UID        AUSFUELLEN, Vorschlag punkt
```

---

## 2. Erreichbarkeit, Soll-Zustand

| Dienst | Port | Gebunden an | Von wo erreichbar |
|---|---|---|---|
| punkt Web-UI und API | 8443/tcp | WireGuard-Adresse der VM | nur ueber den Tunnel |
| WireGuard | AUSFUELLEN/udp | LAN-Adresse der VM | Router-Freigabe |
| SSH | 22/tcp | AUSFUELLEN | Entscheidung noch offen, siehe 2.1 |
| llama.cpp | 8080/tcp | nur Compose-Netz | kein Port veroeffentlicht |
| PostgreSQL | 5432/tcp | nur Compose-Netz | kein Port veroeffentlicht |
| Radicale | 5232/tcp | nur Compose-Netz | kein Port veroeffentlicht |

Port 8443 statt 443, weil rootless Docker ohne zusaetzliche Capability keine Ports unter
1024 veroeffentlichen kann. Es gibt keinen Reverse Proxy, der die Portnummer verbirgt;
sie steht in der URL der PWA. Bewusst akzeptiert, siehe Handoff 12.14.

In Compose immer mit Adresse binden, nie nur mit Portnummer. Also
`"10.10.0.1:8443:8443"` und nicht `"8443:8443"`, sonst haengt die UI am
LAN-Interface. Fuer Radicale, PostgreSQL und llama.cpp gar kein `ports`-Eintrag,
nur `expose` beziehungsweise Erreichbarkeit ueber den Servicenamen im Compose-Netz.

### 2.1 Offene Entscheidung SSH

Ob SSH nur ueber den Tunnel oder auch aus dem LAN erreichbar bleibt, ist nicht
entschieden. Nur ueber den Tunnel ist sauberer, sperrt aber bei kaputtem WireGuard aus;
der Weg zurueck ist dann die Proxmox-Konsole. Entscheidung vor dem Scharfstellen der
Firewall treffen und hier eintragen.

---

## 3. Egress default deny, der zentrale Punkt

Siehe ADR-0004. Kurzform des Fallstricks: Bei **rootful** Docker filtert man
Container-Ausgang ueber die Kette `DOCKER-USER`. Bei **rootless** Docker existiert
dieser Weg nicht. Der Container-Verkehr verlaesst den Netz-Namespace ueber RootlessKit
und erscheint auf dem VM-Interface als Verkehr des Dienstnutzers. Eine Regel in
`DOCKER-USER` waere hier wirkungslos, ohne dass irgendetwas eine Fehlermeldung
ausgibt. Genau deshalb ist der Nachweis in Abschnitt 5 Pflicht und nicht optional.

Gefiltert wird ausschliesslich in der `output`-Kette der VM, Policy `drop`, Ausnahmen
gebunden an die UID des Dienstnutzers per `meta skuid`. In Docker selbst wird nichts
konfiguriert, was Filterung vortaeuschen koennte.

### 3.1 Regelsatz, Entwurf

Bis ADR-0014 war der verbindliche Regelsatz die Jinja-Vorlage
`deploy/ansible/roles/punkt-core/templates/punkt.nft.j2`; diese Datei existiert nicht
mehr. Der folgende Abdruck ist der damalige Entwurf, dient nur noch dem Verstaendnis der
Anforderung und nicht dem Ausrollen. Vor einer erneuten Umsetzung eine Konsolensitzung
ueber Proxmox offen halten, sonst sperrt man sich aus.

```
table inet punkt {
    chain input {
        type filter hook input priority filter; policy drop;

        iif lo accept
        ct state established,related accept

        # WireGuard von aussen
        udp dport AUSFUELLEN accept

        # UI und API nur aus dem Tunnel
        iifname "wg0" tcp dport 8443 accept

        # SSH, Entscheidung nach 2.1 eintragen
        # iifname "wg0" tcp dport 22 accept

        icmp type echo-request limit rate 5/second accept
        icmpv6 type { echo-request, nd-neighbor-solicit, nd-neighbor-advert } accept

        log prefix "punkt-input-drop " level info
    }

    chain output {
        type filter hook output priority filter; policy drop;

        oif lo accept
        ct state established,related accept

        # DNS nur zum bekannten Resolver
        ip daddr AUSFUELLEN udp dport 53 accept
        ip daddr AUSFUELLEN tcp dport 53 accept

        # WireGuard-Handshake nach aussen
        udp sport AUSFUELLEN accept

        # LAN, nur was gebraucht wird. Nichts pauschal freigeben.
        # ip daddr AUSFUELLEN/24 accept

        # Wartungsfenster, siehe 4. Standardmaessig auskommentiert.
        # meta skuid AUSFUELLEN tcp dport { 80, 443 } accept

        log prefix "punkt-output-drop " level info
    }

    chain forward {
        type filter hook forward priority filter; policy drop;

        # Rueckweg fuer den Container-Netzstack, nur bestehende Verbindungen
        ct state established,related accept

        log prefix "punkt-forward-drop " level info
    }
}
```

Hinweise zum Entwurf:

- Der Compose-Stack braucht **keinen** Egress im Normalbetrieb. Alle Modelle liegen
  lokal, es gibt keine externe API. Wenn ein Dienst nach draussen will, ist das ein
  Befund und kein Konfigurationsfehler.
- Interner Verkehr zwischen den Containern laeuft im Netz-Namespace von RootlessKit und
  beruehrt diese Ketten nicht. Das ist gewollt: die Dienste muessen sich untereinander
  erreichen, ohne dass eine Lockerung nach aussen noetig wird.
- `log` vor dem impliziten Drop, nicht danach. Ohne Log ist der Nachweis in Abschnitt 5
  nicht fuehrbar.
- Rate-Limit fuer die Log-Regeln pruefen, sobald bekannt ist, wie geschwaetzig das
  Netz ist. Ein volles Journal auf einer kleinen Platte ist ein eigenes Problem, siehe
  Handoff 12.17.

---

## 4. Wartungsfenster fuer Downloads

Regel 3 erlaubt Downloads nur in einem bewussten Fenster. Ablauf:

1. Vorhaben notieren: was wird geladen, von wo, welcher Hash wird erwartet
2. Ausnahmeregel in der `output`-Kette setzen, so eng wie moeglich
3. Download durchfuehren
4. Hash gegen `deploy/models/HASHES` pruefen. Bei Abweichung Datei loeschen, nicht
   verwenden, Vorfall hier notieren
5. Ausnahmeregel entfernen und mit einem Ausgangsversuch pruefen, dass sie weg ist
6. Eintrag in Abschnitt 6 dieser Datei

Weil der Download im offenen Fenster stattfindet, ist die Hash-Datei
sicherheitsrelevant und nicht Buchhaltung.

---

## 5. Nachweise, Phase-1-DoD Punkt 3

Der Test gilt nur als bestanden, wenn ein Log-Eintrag vorliegt. Ein Timeout allein ist
kein Nachweis, er kann auch von einem kaputten Resolver kommen.

### 5.1 Ausgangsversuch von der VM

```
Datum
Befehl
Ergebnis
Log-Zeile
Bewertung
```

### 5.2 Ausgangsversuch aus einem Container des Stacks

```
Datum
Container
Befehl
Ergebnis
Log-Zeile
Bewertung
```

### 5.3 Gegenprobe, erlaubter Verkehr funktioniert

Ohne Gegenprobe ist nicht unterscheidbar, ob die Regel greift oder das Netz kaputt ist.

```
Datum
Was geprueft   DNS zum Resolver, WireGuard-Handshake, UI aus dem Tunnel
Ergebnis
```

### 5.4 WireGuard-Peer, Phase-1-DoD Punkt 4

```
Datum
Peer
Handshake
UI erreichbar unter
```

---

## 6. Aenderungsprotokoll

Jede Aenderung am Regelsatz und jedes Wartungsfenster hier eintragen, aeltester Eintrag
oben.

```
Datum        Aenderung        Grund        Rueckbau geprueft
```
