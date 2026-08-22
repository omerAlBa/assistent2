#!/usr/bin/env bash
# Modellgewichte laden und gegen deploy/models/HASHES pruefen.
#
# Aufruf im Wartungsfenster, siehe docs/netzwerk.md Abschnitt 4:
#   ./download.sh <URL> <Dateiname>
#
# Das Skript oeffnet die Firewall nicht selbst. Das geschieht bewusst von Hand ueber
# Ansible, damit ein offenes Egress immer eine bewusste Handlung ist.
#
# Verhalten bei fehlendem Hash-Eintrag: Abbruch mit Ausgabe der berechneten Summe. Der
# Eintrag wird von Hand in HASHES aufgenommen, nicht automatisch. Ein Skript, das seine
# eigene Pruefsumme schreibt, prueft nichts.

set -euo pipefail

SKRIPTVERZEICHNIS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HASHDATEI="${SKRIPTVERZEICHNIS}/HASHES"
ZIELVERZEICHNIS="${ZIELVERZEICHNIS:-/opt/punkt/modelle}"

if [[ $# -ne 2 ]]; then
  echo "Aufruf: $0 <URL> <Dateiname>" >&2
  exit 1
fi

URL="$1"
NAME="$2"
ZIEL="${ZIELVERZEICHNIS}/${NAME}"

if [[ "${NAME}" != "$(basename "${NAME}")" ]]; then
  echo "Fehler: Dateiname darf keinen Pfad enthalten." >&2
  exit 1
fi

install -d -m 0750 "${ZIELVERZEICHNIS}"

erwarteter_hash() {
  # Format: <sha256>  <dateiname>  [# Kommentar]
  awk -v name="${NAME}" '$1 !~ /^#/ && $2 == name { print $1; exit }' "${HASHDATEI}"
}

ERWARTET="$(erwarteter_hash || true)"

if [[ -f "${ZIEL}" ]]; then
  echo "Datei ist schon vorhanden: ${ZIEL}"
else
  echo "Lade ${NAME}"
  # --fail: HTTP-Fehler nicht als Datei speichern. --location: Weiterleitungen folgen.
  curl --fail --location --proto '=https' --tlsv1.2 \
    --output "${ZIEL}.teil" "${URL}"
  mv "${ZIEL}.teil" "${ZIEL}"
fi

echo "Berechne Pruefsumme"
BERECHNET="$(sha256sum "${ZIEL}" | awk '{print $1}')"

if [[ -z "${ERWARTET}" ]]; then
  echo >&2
  echo "Kein Eintrag fuer ${NAME} in ${HASHDATEI}." >&2
  echo "Berechnete Summe:" >&2
  echo "  ${BERECHNET}  ${NAME}  # Quelle: ${URL}, geladen am $(date -I)" >&2
  echo >&2
  echo "Diese Zeile nach Pruefung der Quelle von Hand in HASHES eintragen und das" >&2
  echo "Skript erneut aufrufen. Bis dahin gilt die Datei als nicht geprueft." >&2
  exit 2
fi

if [[ "${BERECHNET}" != "${ERWARTET}" ]]; then
  echo >&2
  echo "PRUEFSUMME FALSCH." >&2
  echo "  erwartet:  ${ERWARTET}" >&2
  echo "  berechnet: ${BERECHNET}" >&2
  echo "Die Datei wird geloescht und nicht verwendet." >&2
  rm -f "${ZIEL}"
  echo "Vorfall in docs/netzwerk.md Abschnitt 6 eintragen." >&2
  exit 3
fi

chmod 0640 "${ZIEL}"
echo "Pruefsumme stimmt: ${NAME}"
echo "Nicht vergessen: Wartungsfenster schliessen und den Rueckbau pruefen."
