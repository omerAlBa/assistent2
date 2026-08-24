#!/usr/bin/env bash
# Laedt die konfigurierten Modelle und prueft die Pruefsummen ueber
# deploy/models/download.sh, siehe ADR-0003.
#
# Bis ADR-0014 wurde dafuer ein Wartungsfenster in der nftables-Firewall geoeffnet und
# ueber Ansible wieder geschlossen. Diese Firewall existiert nicht mehr im Repo (die
# Anforderung "Egress default deny" bleibt offen, siehe HANDOFF.md Regel 3 und
# docs/netzwerk.md), deshalb entfaellt der Ansible-Aufruf ersatzlos. Die
# Pruefsummenkontrolle in deploy/models/download.sh bleibt die massgebliche Kontrolle.
#
# Wird von deploy/setup.sh aufgerufen, laesst sich aber auch einzeln erneut ausfuehren,
# etwa nach einem fehlgeschlagenen oder nachtraeglichen Download.
#
# Konfiguration ueber deploy/bootstrap.env, siehe deploy/bootstrap.env.beispiel. Jede
# URL ist optional; fehlt eine, wird das jeweilige Modell uebersprungen, es wird
# nichts geraten oder ersatzweise heruntergeladen.

set -euo pipefail

HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HIER}/.." && pwd)"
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
