#!/usr/bin/env bash
# Einmal-Installationsskript fuer punkt-core, siehe ADR-0013.
#
# Vorgehen:
#   1. Diese Repo-Kopie auf die VM hochladen, zum Beispiel:
#        rsync -a --exclude=.git --exclude=.claude ./ punkt-core:/opt/punkt/
#      oder als Archiv per scp und dort entpacken. Der Zielpfad ist beliebig, das
#      Skript ermittelt seinen eigenen Ort selbst.
#   2. Auf der VM als root ausfuehren:
#        cd /opt/punkt && ./deploy/bootstrap.sh
#
# Das Skript fuehrt die vorhandene Ansible-Rolle LOKAL aus, ohne Kontrollrechner und
# ohne SSH (ansible_connection=local). Es gibt bewusst keine zweite, in Bash
# nachgebaute Fassung von nftables- oder WireGuard-Konfiguration: die Jinja-Vorlagen
# der Rolle bleiben die einzige Quelle dafuer, siehe ADR-0013 und docs/netzwerk.md.
#
# Idempotent: mehrfacher Aufruf ist sicher. Der erste Durchlauf bricht regelmaessig an
# der Pruefung von /etc/punkt/punkt.env oder der Radicale-Nutzerdatei ab, weil diese
# Werte nicht geraten werden, siehe HANDOFF.md Abschnitt 11. Das ist kein Fehler des
# Skripts, sondern der Hinweis, was von Hand zu erledigen ist, bevor es weitergeht.
#
# Netzangaben (LAN, DNS, WireGuard, SSH-Politik) muessen vor dem ersten Aufruf in
# deploy/ansible/group_vars/punkt.yml stehen, siehe deploy/ansible/README.md.

set -euo pipefail

HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HIER}/.." && pwd)"
ANSIBLE_VERZEICHNIS="${REPO}/deploy/ansible"
INVENTAR="${ANSIBLE_VERZEICHNIS}/inventory.lokal.ini"

log() { printf '\n=== %s\n' "$1"; }
fehler() { printf 'FEHLER: %s\n' "$1" >&2; exit 1; }

[[ "${EUID}" -eq 0 ]] || fehler "Bitte als root ausfuehren."
[[ -f "${REPO}/HANDOFF.md" ]] || fehler "Skript liegt nicht in einer punkt-Repo-Kopie."

if [[ ! -f "${ANSIBLE_VERZEICHNIS}/group_vars/punkt.yml" ]]; then
  fehler "Es fehlt ${ANSIBLE_VERZEICHNIS}/group_vars/punkt.yml mit den Netzangaben aus
docs/netzwerk.md (LAN-Netz, DNS-Resolver, WireGuard-Port und -Adresse, mindestens ein
Peer, SSH-Politik). Diese Werte werden nicht geraten, siehe HANDOFF.md Abschnitt 11
und deploy/ansible/README.md. Datei anlegen und dieses Skript erneut aufrufen."
fi

log "Ansible-Voraussetzungen"
if ! command -v ansible-playbook > /dev/null 2>&1; then
  apt-get update
  apt-get install --no-install-recommends -y ansible-core || \
    apt-get install --no-install-recommends -y ansible
fi
ansible-galaxy collection install --force ansible.posix community.general

# Kein Kontrollrechner, kein SSH: die Rolle laeuft direkt auf dieser VM. Wird bei
# jedem Aufruf neu geschrieben, nicht von Hand pflegen.
cat > "${INVENTAR}" <<'INV'
# Von deploy/bootstrap.sh erzeugt. Nicht von Hand aendern.
[punkt]
localhost ansible_connection=local

[punkt:vars]
ansible_become=false
INV

ansible_lauf() {
  ( cd "${ANSIBLE_VERZEICHNIS}" && \
    ansible-playbook -i inventory.lokal.ini playbook.yml \
      -e "punkt_lokal_quelle=true" \
      -e "punkt_verzeichnis=${REPO}" \
      "$@" )
}

log "Grundsystem, Docker, WireGuard, Firewall (Ansible-Rolle, lokal)"
ansible_lauf

log "Modelle"
"${HIER}/lade-modelle.sh"

log "Rolle erneut, damit der Stack startet"
ansible_lauf

DIENSTNUTZER="$(sed -n 's/^punkt_nutzer:[[:space:]]*//p' "${ANSIBLE_VERZEICHNIS}/roles/punkt-core/defaults/main.yml" | head -1)"
DIENSTNUTZER="${DIENSTNUTZER:-punkt}"

log "Rauchtest als ${DIENSTNUTZER}"
if id "${DIENSTNUTZER}" > /dev/null 2>&1; then
  su - "${DIENSTNUTZER}" -c "cd '${REPO}/deploy' && ./smoke.sh"
else
  fehler "Dienstnutzer ${DIENSTNUTZER} existiert nicht. Vorheriger Schritt fehlgeschlagen?"
fi

log "Fertig"
echo "Stand pruefen unter https://<WireGuard-Adresse>:8443/v1/system/status"
