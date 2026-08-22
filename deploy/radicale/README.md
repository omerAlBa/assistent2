# Radicale, Einrichtung auf punkt-core

Siehe ADR-0002. Radicale laeuft nur im internen Compose-Netz, veroeffentlicht keinen
Port und ist vom Telefon aus nicht direkt erreichbar.

## Nutzerdatei

Die Nutzerdatei gehoert nicht ins Repo. Sie wird auf der VM erzeugt:

```
sudo install -d -m 0750 -o root -g punkt /etc/punkt
python3 -c 'import bcrypt,getpass,sys; \
  n=input("Nutzername: "); \
  p=getpass.getpass("Passwort: "); \
  print(n+":"+bcrypt.hashpw(p.encode(),bcrypt.gensalt()).decode())' \
  | sudo tee /etc/punkt/radicale-nutzer > /dev/null
sudo chown root:punkt /etc/punkt/radicale-nutzer
sudo chmod 0640 /etc/punkt/radicale-nutzer
```

Das Passwort wird lokal erzeugt und danach in `/etc/punkt/punkt.env` unter
`RADICALE_PASSWORT` eingetragen, damit punkt sich anmelden kann. Beide Dateien niemals
committen.

`apt-get install python3-bcrypt` auf der VM, oder den Befehl im Radicale-Container
ausfuehren, dort ist bcrypt vorhanden.

## Kalender anlegen

Radicale legt Sammlungen bei Bedarf an, aber Phase-1-DoD Punkt 7 verlangt einen
angelegten Kalender. Nach dem ersten Start aus dem app-Container:

```
docker compose exec app python - <<'PY'
import os, httpx
basis = os.environ["RADICALE_URL"].rstrip("/")
nutzer = os.environ["RADICALE_NUTZER"]
kalender = os.environ["RADICALE_KALENDER"]
ziel = f"{basis}/{nutzer}/{kalender}/"
antwort = httpx.request(
    "MKCALENDAR",
    ziel,
    auth=(nutzer, os.environ["RADICALE_PASSWORT"]),
    timeout=10.0,
)
print(antwort.status_code, ziel)
PY
```

Ein 201 bedeutet angelegt. Ein 405 oder 409 bedeutet, der Kalender existiert schon; das
ist ebenfalls in Ordnung.

## Ablage und Backup

Die Sammlungen liegen im Volume `punkt-radicale`. Ein Backup ist noch nicht geregelt.
Offener Punkt in ADR-0002, gehoert nicht in Phase 1, muss aber vor produktiver Nutzung
entschieden werden.
