#!/usr/bin/env bash
# Rauchtest, Phase-1-DoD Punkt 12. Prueft die Punkte 1 bis 11.
#
# Aufruf auf punkt-core als Dienstnutzer:
#   cd /opt/punkt/deploy && ./smoke.sh
#
# Einige Pruefungen brauchen root (Journal, WireGuard-Handschlag). Ohne sudo werden sie
# als UEBERSPRUNGEN gemeldet und nicht als bestanden. Ein uebersprungener Test ist kein
# bestandener Test.
#
# Rueckgabewert: 0 wenn alles bestanden, sonst Anzahl der Fehler.

set -uo pipefail

VERZEICHNIS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_VERSIONEN="${VERZEICHNIS}/versionen.env"
ENV_PUNKT="${ENV_PUNKT:-/etc/punkt/punkt.env}"
TLS="${TLS:-/etc/punkt/tls}"
COMPOSE=(docker compose --env-file "${ENV_VERSIONEN}" --env-file "${ENV_PUNKT}" -f "${VERZEICHNIS}/compose.yml")

FEHLER=0
UEBERSPRUNGEN=0

ok()      { printf 'OK            %s\n' "$1"; }
fehler()  { printf 'FEHLER        %s\n' "$1"; FEHLER=$((FEHLER + 1)); }
uebersprungen() { printf 'UEBERSPRUNGEN %s (%s)\n' "$1" "$2"; UEBERSPRUNGEN=$((UEBERSPRUNGEN + 1)); }
abschnitt() { printf '\n--- %s\n' "$1"; }

if [[ ! -r "${ENV_PUNKT}" ]]; then
  echo "Fehler: ${ENV_PUNKT} nicht lesbar. Der Rauchtest laeuft als Dienstnutzer." >&2
  exit 1
fi

# shellcheck disable=SC1090
set -a; . "${ENV_PUNKT}"; . "${ENV_VERSIONEN}"; set +a

# --- 1 und 2: rootless Docker ------------------------------------------------
abschnitt "Rootless Docker"

if docker info --format '{{ join .SecurityOptions "," }}' 2> /dev/null | grep -q rootless; then
  ok "Docker laeuft rootless"
else
  fehler "Docker laeuft nicht rootless. ADR-0001 verlangt rootless."
fi

if [[ "${DOCKER_HOST:-}" == unix://* ]]; then
  ok "DOCKER_HOST zeigt auf den Nutzer-Socket"
else
  fehler "DOCKER_HOST ist nicht gesetzt. Siehe .bashrc des Dienstnutzers."
fi

if [[ "$(loginctl show-user "$(id -un)" -p Linger --value 2> /dev/null)" == "yes" ]]; then
  ok "Linger aktiv, der Stack ueberlebt Abmelden und Reboot"
else
  fehler "Linger nicht aktiv. loginctl enable-linger, siehe HANDOFF.md 12.18."
fi

# --- 3: Egress ---------------------------------------------------------------
abschnitt "Egress default deny"

# Nichtvorhandene, aber routbare Adresse. Kein DNS, damit ein kaputter Resolver den
# Test nicht faelschlich bestehen laesst.
ZIEL_AUSSEN="1.1.1.1"

if timeout 8 bash -c "cat < /dev/null > /dev/tcp/${ZIEL_AUSSEN}/443" 2> /dev/null; then
  fehler "Ausgang von der VM nach ${ZIEL_AUSSEN}:443 war moeglich. Regel 3 verletzt."
else
  ok "Ausgang von der VM ist gesperrt"
fi

if "${COMPOSE[@]}" exec -T app python -c "
import socket, sys
s = socket.socket()
s.settimeout(8)
try:
    s.connect(('${ZIEL_AUSSEN}', 443))
except OSError:
    sys.exit(1)
sys.exit(0)
" 2> /dev/null; then
  fehler "Ausgang aus dem Container war moeglich. Siehe ADR-0004."
else
  ok "Ausgang aus dem Container ist gesperrt"
fi

if sudo -n true 2> /dev/null; then
  if sudo -n journalctl -k --since "-2min" 2> /dev/null | grep -q "punkt-output-drop"; then
    ok "Sperrung wurde protokolliert"
  else
    fehler "Kein Log-Eintrag punkt-output-drop. Ohne Log ist der Nachweis nicht gefuehrt."
  fi
else
  uebersprungen "Log-Nachweis der Sperrung" "kein sudo ohne Passwort"
fi

# --- 4: WireGuard ------------------------------------------------------------
abschnitt "WireGuard"

if sudo -n true 2> /dev/null; then
  if sudo -n wg show 2> /dev/null | grep -q "latest handshake"; then
    ok "Mindestens ein Peer hat einen Handschlag"
  else
    fehler "Kein Handschlag. Peer verbinden und erneut pruefen."
  fi
else
  uebersprungen "WireGuard-Handschlag" "kein sudo ohne Passwort"
fi

# --- 5: Compose-Stack --------------------------------------------------------
abschnitt "Compose-Stack"

ZUSTAENDE="$("${COMPOSE[@]}" ps --format '{{.Service}} {{.State}} {{.Health}}' 2> /dev/null)"
if [[ -z "${ZUSTAENDE}" ]]; then
  fehler "Der Stack laeuft nicht."
else
  echo "${ZUSTAENDE}" | sed 's/^/              /'
  for dienst in postgres llama radicale app; do
    zeile="$(echo "${ZUSTAENDE}" | awk -v d="${dienst}" '$1 == d')"
    if [[ -z "${zeile}" ]]; then
      fehler "Dienst ${dienst} fehlt"
    elif echo "${zeile}" | grep -q "healthy"; then
      ok "Dienst ${dienst} ist healthy"
    else
      fehler "Dienst ${dienst} ist nicht healthy"
    fi
  done
fi

# --- 6: Datenbank und Migration ---------------------------------------------
abschnitt "Datenbank"

if "${COMPOSE[@]}" exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
  -tAc "select extname from pg_extension where extname = 'vector'" 2> /dev/null | grep -q vector; then
  ok "Erweiterung pgvector vorhanden"
else
  fehler "pgvector fehlt"
fi

AKTUELL="$("${COMPOSE[@]}" exec -T app alembic current 2> /dev/null | tr -d '\r')"
if echo "${AKTUELL}" | grep -q "(head)"; then
  ok "Schema auf dem neuesten Stand: ${AKTUELL}"
else
  fehler "Schema nicht auf head. alembic upgrade head ausfuehren. Stand: ${AKTUELL:-unbekannt}"
fi

TABELLEN="$("${COMPOSE[@]}" exec -T postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
  -tAc "select count(*) from information_schema.tables where table_schema = 'public'" 2> /dev/null | tr -d '\r ')"
if [[ "${TABELLEN:-0}" -ge 7 ]]; then
  ok "Alle sieben Tabellen vorhanden (${TABELLEN} gezaehlt)"
else
  fehler "Es fehlen Tabellen, gezaehlt: ${TABELLEN:-0}"
fi

# --- 7: Radicale -------------------------------------------------------------
abschnitt "Kalender"

if "${COMPOSE[@]}" exec -T app python -c "
import asyncio, os
from app.kalender import caldav
erreichbar = asyncio.run(caldav.erreichbar(
    os.environ['RADICALE_URL'],
    os.environ['RADICALE_NUTZER'],
    os.environ['RADICALE_PASSWORT'],
    os.environ['RADICALE_KALENDER'],
))
raise SystemExit(0 if erreichbar else 1)
" 2> /dev/null; then
  ok "Kalender erreichbar und Anmeldung angenommen"
else
  fehler "Kalender nicht erreichbar. Siehe deploy/radicale/README.md."
fi

# --- 8: Sprachmodell ---------------------------------------------------------
abschnitt "Sprachmodell"

if "${COMPOSE[@]}" exec -T llama curl -fsS -o /dev/null http://localhost:8080/health 2> /dev/null; then
  ok "llama-server antwortet"
else
  fehler "llama-server antwortet nicht"
fi

MODELLDATEI="${PUNKT_MODELLE}/${LLAMA_MODELL}"
if [[ -f "${MODELLDATEI}" ]]; then
  ERWARTET="$(awk -v name="${LLAMA_MODELL}" '$1 !~ /^#/ && $2 == name { print $1; exit }' "${VERZEICHNIS}/models/HASHES")"
  if [[ -z "${ERWARTET}" ]]; then
    fehler "Kein Hash-Eintrag fuer ${LLAMA_MODELL} in models/HASHES"
  elif [[ "$(sha256sum "${MODELLDATEI}" | awk '{print $1}')" == "${ERWARTET}" ]]; then
    ok "Modell-Hash stimmt"
  else
    fehler "Modell-Hash stimmt nicht. Datei nicht verwenden."
  fi
else
  fehler "Modelldatei ${MODELLDATEI} fehlt"
fi

# --- 9: Modellvergleich ------------------------------------------------------
abschnitt "Modellwahl"

ADR="${VERZEICHNIS}/../docs/entscheidungen.md"
if awk '/^## ADR-0003/,/^## ADR-0004/' "${ADR}" | grep -q "Status: angenommen"; then
  ok "ADR-0003 ist entschieden"
else
  fehler "ADR-0003 ist noch offen. Modellvergleich nach HANDOFF.md 5.1 und 5.2 durchfuehren."
fi

# --- 10 und 11: Schnittstelle und Oberflaeche --------------------------------
abschnitt "Schnittstelle und Oberflaeche"

BASIS="https://${PUNKT_BIND_ADRESSE}:${PUNKT_PORT}"
CURL=(curl --silent --show-error --cacert "${TLS}/ca.pem"
  --cert "${TLS}/klient-rechner.pem" --key "${TLS}/klient-rechner-key.pem")

if [[ ! -r "${TLS}/klient-rechner-key.pem" ]]; then
  uebersprungen "Aufrufe ueber mTLS" "Klientenschluessel nicht lesbar"
else
  if "${CURL[@]}" --fail --output /dev/null "${BASIS}/healthz"; then
    ok "healthz antwortet ueber mTLS"
  else
    fehler "healthz nicht erreichbar"
  fi

  if "${CURL[@]}" --output /dev/null --fail "${BASIS}/" ; then
    ok "Oberflaeche erreichbar"
  else
    fehler "Oberflaeche nicht erreichbar"
  fi

  echo "              Frage an das Sprachmodell, das dauert 10 bis 30 Sekunden"
  ANTWORT="$("${CURL[@]}" --max-time 240 --header 'Content-Type: application/json' \
    --data '{"frage": "Antworte mit genau einem Wort: Test"}' "${BASIS}/v1/frage")"
  if echo "${ANTWORT}" | grep -q '"antwort"'; then
    LATENZ="$(echo "${ANTWORT}" | sed -n 's/.*"latenz_ms":\([0-9]*\).*/\1/p')"
    ok "POST /v1/frage liefert eine Antwort, Latenz ${LATENZ:-unbekannt} ms"
  else
    fehler "POST /v1/frage hat nicht geantwortet"
  fi
fi

# --- Ergebnis ----------------------------------------------------------------
printf '\n=== Ergebnis: %d Fehler, %d uebersprungen\n' "${FEHLER}" "${UEBERSPRUNGEN}"
if [[ "${UEBERSPRUNGEN}" -gt 0 ]]; then
  echo "Uebersprungene Pruefungen gelten nicht als bestanden. Mit sudo wiederholen."
fi
exit "${FEHLER}"
