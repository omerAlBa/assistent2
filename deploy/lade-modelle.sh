#!/usr/bin/env bash
# Oeffnet ein Wartungsfenster, laedt die konfigurierten Modelle, prueft die
# Pruefsummen ueber deploy/models/download.sh und schliesst das Fenster danach
# wieder, siehe ADR-0004 und docs/netzwerk.md Abschnitt 4.
#
# Wird von deploy/bootstrap.sh aufgerufen, laesst sich aber auch einzeln erneut
# ausfuehren, etwa nach einem fehlgeschlagenen oder nachtraeglichen Download.
#
# Konfiguration ueber deploy/bootstrap.env, siehe deploy/bootstrap.env.beispiel. Jede
# URL ist optional; fehlt eine, wird das jeweilige Modell uebersprungen, es wird
# nichts geraten oder ersatzweise heruntergeladen.

set -euo pipefail

HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HIER}/.." && pwd)"
ANSIBLE_VERZEICHNIS="${REPO}/deploy/ansible"
DOWNLOAD="${REPO}/deploy/models/download.sh"

[[ -f "${HIER}/bootstrap.env" ]] && source "${HIER}/bootstrap.env"
[[ -f "${REPO}/deploy/versionen.env" ]] && source "${REPO}/deploy/versionen.env"
[[ -f /etc/punkt/punkt.env ]] && source /etc/punkt/punkt.env

PUNKT_MODELLE="${PUNKT_MODELLE:-/opt/punkt/modelle}"
PUNKT_MODELLE_WHISPER="${PUNKT_MODELLE_WHISPER:-/opt/punkt/modelle-whisper}"
PUNKT_MODELLE_PIPER="${PUNKT_MODELLE_PIPER:-/opt/punkt/modelle-piper}"

if [[ -z "${LLAMA_MODELL_URL:-}${PIPER_ONNX_URL:-}${WHISPER_ARCHIV_URL:-}" ]] \
  && [[ "${WHISPER_KONVERTIEREN:-false}" != "true" ]]; then
  echo "Keine Modell-URLs in deploy/bootstrap.env eingetragen, nichts zu laden."
  exit 0
fi

WARTUNGSFENSTER_OFFEN=false
schliesse_bei_ausgang() {
  if [[ "${WARTUNGSFENSTER_OFFEN}" == "true" ]]; then
    echo "Schliesse Wartungsfenster..."
    ( cd "${ANSIBLE_VERZEICHNIS}" && \
      ansible-playbook -i inventory.lokal.ini playbook.yml \
        -e "punkt_lokal_quelle=true" -e "punkt_verzeichnis=${REPO}" > /dev/null )
  fi
}
trap schliesse_bei_ausgang EXIT

echo "Oeffne Wartungsfenster..."
( cd "${ANSIBLE_VERZEICHNIS}" && \
  ansible-playbook -i inventory.lokal.ini playbook.yml \
    -e "punkt_lokal_quelle=true" -e "punkt_verzeichnis=${REPO}" \
    -e "punkt_wartungsfenster=true" )
WARTUNGSFENSTER_OFFEN=true

if [[ -n "${LLAMA_MODELL_URL:-}" ]]; then
  echo "-- Sprachmodell --"
  ZIELVERZEICHNIS="${PUNKT_MODELLE}" "${DOWNLOAD}" \
    "${LLAMA_MODELL_URL}" "$(basename "${LLAMA_MODELL_URL}")"
fi

if [[ -n "${PIPER_ONNX_URL:-}" ]]; then
  echo "-- Piper-Stimme --"
  ZIELVERZEICHNIS="${PUNKT_MODELLE_PIPER}" "${DOWNLOAD}" \
    "${PIPER_ONNX_URL}" "$(basename "${PIPER_ONNX_URL}")"
  if [[ -n "${PIPER_ONNX_JSON_URL:-}" ]]; then
    ZIELVERZEICHNIS="${PUNKT_MODELLE_PIPER}" "${DOWNLOAD}" \
      "${PIPER_ONNX_JSON_URL}" "$(basename "${PIPER_ONNX_JSON_URL}")"
  else
    echo "WARNUNG: PIPER_ONNX_JSON_URL fehlt. PiperVoice.load braucht die .onnx.json" >&2
    echo "Konfigurationsdatei neben der .onnx-Datei, siehe deploy/models/piper/README.md." >&2
  fi
fi

if [[ -n "${WHISPER_ARCHIV_URL:-}" ]]; then
  echo "-- Whisper-Modell, fertiges Archiv --"
  ARCHIV_NAME="$(basename "${WHISPER_ARCHIV_URL}")"
  ZIELVERZEICHNIS="/tmp" "${DOWNLOAD}" "${WHISPER_ARCHIV_URL}" "${ARCHIV_NAME}"
  mkdir -p "${PUNKT_MODELLE_WHISPER}"
  tar -xf "/tmp/${ARCHIV_NAME}" -C "${PUNKT_MODELLE_WHISPER}"
  rm -f "/tmp/${ARCHIV_NAME}"
elif [[ "${WHISPER_KONVERTIEREN:-false}" == "true" ]]; then
  echo "-- Whisper-Modell, Umwandlung auf dieser VM --"
  echo "Ungeprueft, siehe deploy/models/whisper/README.md. Braucht deutlich mehr Zeit,"
  echo "Speicher und Downloadvolumen als die anderen Schritte."
  ZIEL_UNTERVERZEICHNIS="${WHISPER_MODELL:-large-v3-turbo-ct2}"
  python3 -m venv /tmp/ct2-venv
  /tmp/ct2-venv/bin/pip install --quiet --upgrade pip
  /tmp/ct2-venv/bin/pip install --quiet ctranslate2 "transformers[torch]"
  /tmp/ct2-venv/bin/ct2-transformers-converter \
    --model "${WHISPER_HF_MODELL:-openai/whisper-large-v3-turbo}" \
    --output_dir "${PUNKT_MODELLE_WHISPER}/${ZIEL_UNTERVERZEICHNIS}" \
    --quantization "${WHISPER_COMPUTE_TYPE:-int8}" \
    --copy_files tokenizer.json preprocessor_config.json
  rm -rf /tmp/ct2-venv
fi

echo
echo "Modelle geladen. Vorgang in docs/netzwerk.md Abschnitt 6 eintragen."
