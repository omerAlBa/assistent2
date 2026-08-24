#!/usr/bin/env bash
# Einmal-Installationsskript fuer punkt-core, siehe ADR-0014.
#
# Reines Bash-Skript. Kein Ansible, kein WireGuard, kein nftables. Es bereitet die VM
# vor (Grundsystem, Dienstnutzer, rootless Docker) und bringt den punkt-Stack aus.
# Netzisolierung (Egress-Firewall, VPN) ist damit keine Aufgabe dieses Skripts mehr,
# siehe HANDOFF.md Regel 2 und 3 (bleiben als offene Anforderung stehen) und ADR-0014.
# Wer das braucht, muss es ausserhalb dieses Skripts selbst aufbauen.
#
# Vorgehen:
#   1. Diese Repo-Kopie auf die VM hochladen, zum Beispiel:
#        rsync -a --exclude=.git --exclude=.claude ./ punkt-core:/opt/punkt/
#      Der Zielpfad ist beliebig, das Skript ermittelt seinen eigenen Ort selbst.
#   2. Auf der VM als root ausfuehren, mit der Adresse, unter der die Oberflaeche
#      erreichbar sein soll (LAN-Adresse der VM, oder eine eigene VPN-Adresse, falls
#      spaeter eine aufgebaut wird):
#        cd /opt/punkt && PUNKT_BIND_ADRESSE=192.168.1.50 ./deploy/setup.sh
#
# Idempotent: mehrfacher Aufruf ist sicher. Der erste Durchlauf bricht regelmaessig an
# der Pruefung von /etc/punkt/punkt.env oder der Radicale-Nutzerdatei ab, weil diese
# Werte nicht geraten werden, siehe HANDOFF.md Abschnitt 11. Das ist kein Fehler des
# Skripts, sondern der Hinweis, was von Hand zu erledigen ist, bevor es weitergeht.

set -euo pipefail

HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HIER}/.." && pwd)"

PUNKT_NUTZER="punkt"
PUNKT_GRUPPE="punkt"
PUNKT_HEIM="/home/punkt"
PUNKT_VERZEICHNIS="/opt/punkt"
PUNKT_KONFIG_VERZEICHNIS="/etc/punkt"
PUNKT_SUBUID_START=200000
PUNKT_SUBUID_ANZAHL=65536
PUNKT_SWAP_GROESSE_MB=2048
PUNKT_SWAPPINESS=10

PUNKT_BIND_ADRESSE="${PUNKT_BIND_ADRESSE:-}"

log() { printf '\n=== %s\n' "$1"; }
fehler() { printf 'FEHLER: %s\n' "$1" >&2; exit 1; }

[[ "${EUID}" -eq 0 ]] || fehler "Bitte als root ausfuehren."
[[ -f "${REPO}/HANDOFF.md" ]] || fehler "Skript liegt nicht in einer punkt-Repo-Kopie."
[[ -n "${PUNKT_BIND_ADRESSE}" ]] || fehler "PUNKT_BIND_ADRESSE ist nicht gesetzt. Das ist
die Adresse, unter der die Oberflaeche spaeter erreichbar sein soll (zum Beispiel die
LAN-Adresse der VM), sie steht im Serverzertifikat. Wird nicht geraten, siehe
HANDOFF.md Abschnitt 11. Aufruf zum Beispiel:
  PUNKT_BIND_ADRESSE=192.168.1.50 ${0} "

log "Grundsystem"
apt-get update
apt-get install --no-install-recommends -y \
  ca-certificates curl gnupg uidmap dbus-user-session slirp4netns fuse-overlayfs \
  python3-bcrypt locales git jq openssl rsync

if ! locale -a 2> /dev/null | grep -qi '^de_DE\.utf8$'; then
  sed -i 's/^# *\(de_DE\.UTF-8 UTF-8\)/\1/' /etc/locale.gen 2> /dev/null || true
  grep -qx 'de_DE.UTF-8 UTF-8' /etc/locale.gen 2> /dev/null || echo 'de_DE.UTF-8 UTF-8' >> /etc/locale.gen
  locale-gen
fi

if command -v timedatectl > /dev/null 2>&1; then
  timedatectl set-timezone Europe/Berlin
else
  ln -sf /usr/share/zoneinfo/Europe/Berlin /etc/localtime
  echo 'Europe/Berlin' > /etc/timezone
fi

if [[ ! -f /swapfile ]]; then
  fallocate -l "${PUNKT_SWAP_GROESSE_MB}M" /swapfile
  chmod 0600 /swapfile
  mkswap /swapfile
fi
chown root:root /swapfile
chmod 0600 /swapfile
grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
swapon --show=NAME --noheadings | grep -qx /swapfile || swapon /swapfile

cat > /etc/sysctl.d/99-punkt.conf <<EOF
vm.swappiness=${PUNKT_SWAPPINESS}
net.ipv6.conf.all.forwarding=0
EOF
sysctl --system > /dev/null

log "Dienstnutzer"
getent group "${PUNKT_GRUPPE}" > /dev/null || groupadd "${PUNKT_GRUPPE}"
id -u "${PUNKT_NUTZER}" > /dev/null 2>&1 || \
  useradd --gid "${PUNKT_GRUPPE}" --home-dir "${PUNKT_HEIM}" --shell /bin/bash \
    --create-home "${PUNKT_NUTZER}"

# Rootless Docker bildet Kennungen im Container auf einen Bereich ausserhalb ab. Ohne
# diese Eintraege startet der Daemon nicht.
grep -q "^${PUNKT_NUTZER}:" /etc/subuid || \
  echo "${PUNKT_NUTZER}:${PUNKT_SUBUID_START}:${PUNKT_SUBUID_ANZAHL}" >> /etc/subuid
grep -q "^${PUNKT_NUTZER}:" /etc/subgid || \
  echo "${PUNKT_NUTZER}:${PUNKT_SUBUID_START}:${PUNKT_SUBUID_ANZAHL}" >> /etc/subgid

# Ohne linger stirbt der Stack beim Abmelden und startet nach einem Reboot nicht, siehe
# HANDOFF.md 12.18.
loginctl enable-linger "${PUNKT_NUTZER}"

# Ohne delegierte cgroup-Steuerung kann rootless Docker keine Speichergrenzen setzen.
# Die mem_limit-Angaben in compose.yml waeren dann wirkungslos.
install -d -m 0755 /etc/systemd/system/user@.service.d
cat > /etc/systemd/system/user@.service.d/delegate.conf <<'EOF'
# Von deploy/setup.sh verwaltet. Ohne diese Delegation greifen die Speichergrenzen aus
# compose.yml nicht, siehe HANDOFF.md 3.1.
[Service]
Delegate=cpu cpuset io memory pids
EOF
systemctl daemon-reload

install -d -m 0750 -o root -g "${PUNKT_GRUPPE}" "${PUNKT_KONFIG_VERZEICHNIS}"

log "Rootless Docker"
# Der systemweite Daemon wird ausdruecklich abgeschaltet, siehe ADR-0001: es soll kein
# rootful Docker daneben laufen.
install -d -m 0755 /etc/apt/keyrings
if [[ ! -f /etc/apt/keyrings/docker.asc ]]; then
  curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
fi
chmod 0644 /etc/apt/keyrings/docker.asc

DOCKER_ARCH="$(dpkg --print-architecture)"
DOCKER_AUSGABE="$(. /etc/os-release && echo "${VERSION_CODENAME}")"
cat > /etc/apt/sources.list.d/docker.list <<EOF
deb [arch=${DOCKER_ARCH} signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian ${DOCKER_AUSGABE} stable
EOF

apt-get update
apt-get install --no-install-recommends -y \
  docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin \
  docker-ce-rootless-extras

systemctl disable --now docker.service docker.socket 2> /dev/null || true
systemctl mask docker.service docker.socket 2> /dev/null || true

DIENSTNUTZER_UID="$(id -u "${PUNKT_NUTZER}")"

if [[ ! -f "${PUNKT_HEIM}/.config/systemd/user/docker.service" ]]; then
  su - "${PUNKT_NUTZER}" -c \
    "XDG_RUNTIME_DIR=/run/user/${DIENSTNUTZER_UID} PATH=/usr/bin:/bin:/usr/sbin:/sbin /usr/bin/dockerd-rootless-setuptool.sh install --skip-iptables"
fi

# Rootless Docker spricht ueber den Socket im Nutzerlauf, nicht ueber /var/run.
MARKIERUNG="# von deploy/setup.sh verwaltet, punkt"
if ! grep -qF "${MARKIERUNG}" "${PUNKT_HEIM}/.bashrc" 2> /dev/null; then
  cat >> "${PUNKT_HEIM}/.bashrc" <<EOF
${MARKIERUNG}
export XDG_RUNTIME_DIR="/run/user/\$(id -u)"
export DOCKER_HOST="unix://\${XDG_RUNTIME_DIR}/docker.sock"
export PATH="/usr/bin:\$PATH"
EOF
  chown "${PUNKT_NUTZER}:${PUNKT_GRUPPE}" "${PUNKT_HEIM}/.bashrc"
fi

su - "${PUNKT_NUTZER}" -c "XDG_RUNTIME_DIR=/run/user/${DIENSTNUTZER_UID} systemctl --user daemon-reload"
su - "${PUNKT_NUTZER}" -c "XDG_RUNTIME_DIR=/run/user/${DIENSTNUTZER_UID} systemctl --user enable --now docker.service"

log "punkt ausbringen"
# Erzeugt keine Zugangsdaten und raet keine Werte: wo etwas fehlt, bricht das Skript mit
# einer Anweisung ab.
install -d -m 0750 -o "${PUNKT_NUTZER}" -g "${PUNKT_GRUPPE}" "${PUNKT_VERZEICHNIS}"

if [[ "${REPO}" != "${PUNKT_VERZEICHNIS}" ]]; then
  rsync -a --delete --exclude=.git --exclude=.claude --exclude=__pycache__ \
    --exclude='*.pyc' "${REPO}/" "${PUNKT_VERZEICHNIS}/"
fi
chown -R "${PUNKT_NUTZER}:${PUNKT_GRUPPE}" "${PUNKT_VERZEICHNIS}"

install -d -m 0750 -o "${PUNKT_NUTZER}" -g "${PUNKT_GRUPPE}" "${PUNKT_VERZEICHNIS}/modelle"

if [[ ! -f "${PUNKT_KONFIG_VERZEICHNIS}/tls/server.pem" ]]; then
  BIND_ADRESSE="${PUNKT_BIND_ADRESSE}" DIENSTNUTZER="${PUNKT_NUTZER}" \
    ZIEL="${PUNKT_KONFIG_VERZEICHNIS}/tls" \
    bash "${PUNKT_VERZEICHNIS}/deploy/tls/erzeuge-zertifikate.sh"
fi

if [[ ! -f "${PUNKT_KONFIG_VERZEICHNIS}/punkt.env" ]]; then
  install -m 0600 -o "${PUNKT_NUTZER}" -g "${PUNKT_GRUPPE}" \
    "${PUNKT_VERZEICHNIS}/deploy/env/punkt.env.beispiel" "${PUNKT_KONFIG_VERZEICHNIS}/punkt.env"
fi

if grep -Eq '^[A-Z_]+=$' "${PUNKT_KONFIG_VERZEICHNIS}/punkt.env"; then
  fehler "In ${PUNKT_KONFIG_VERZEICHNIS}/punkt.env stehen noch leere Werte. Die Datei
von Hand ausfuellen, Passwoerter lokal erzeugen, danach dieses Skript erneut aufrufen.
Es werden keine Platzhalter eingesetzt, siehe HANDOFF.md Abschnitt 11."
fi

[[ -f "${PUNKT_KONFIG_VERZEICHNIS}/radicale-nutzer" ]] || \
  fehler "${PUNKT_KONFIG_VERZEICHNIS}/radicale-nutzer fehlt. Anlegen nach der Anleitung
in deploy/radicale/README.md. Das Passwort wird lokal erzeugt, nicht von diesem Skript.
Danach dieses Skript erneut aufrufen."

install -d -m 0755 -o "${PUNKT_NUTZER}" -g "${PUNKT_GRUPPE}" \
  "${PUNKT_HEIM}/.config/systemd/user"
install -m 0644 -o "${PUNKT_NUTZER}" -g "${PUNKT_GRUPPE}" \
  "${PUNKT_VERZEICHNIS}/deploy/systemd/punkt-stack.service" \
  "${PUNKT_HEIM}/.config/systemd/user/punkt-stack.service"
su - "${PUNKT_NUTZER}" -c "XDG_RUNTIME_DIR=/run/user/${DIENSTNUTZER_UID} systemctl --user daemon-reload"

log "Modelle"
"${HIER}/lade-modelle.sh"

if compgen -G "${PUNKT_VERZEICHNIS}/modelle/*.gguf" > /dev/null; then
  su - "${PUNKT_NUTZER}" -c \
    "XDG_RUNTIME_DIR=/run/user/${DIENSTNUTZER_UID} systemctl --user enable --now punkt-stack.service"
else
  echo "Es liegt kein Modell in ${PUNKT_VERZEICHNIS}/modelle. Der Stack wird nicht"
  echo "gestartet. Modell im Wartungsfenster laden mit deploy/models/download.sh, Hash"
  echo "gegen deploy/models/HASHES pruefen, dann dieses Skript erneut aufrufen."
fi

log "Rauchtest als ${PUNKT_NUTZER}"
su - "${PUNKT_NUTZER}" -c "cd '${PUNKT_VERZEICHNIS}/deploy' && ./smoke.sh"

log "Fertig"
echo "Stand pruefen unter https://${PUNKT_BIND_ADRESSE}:8443/v1/system/status"
echo
echo "Hinweis: dieses Skript richtet keine Firewall und kein VPN ein, siehe ADR-0014."
echo "HANDOFF.md Regel 2 und 3 sowie Phase-1-DoD 3 und 4 bleiben deshalb offen, bis das"
echo "getrennt aufgebaut wird."
