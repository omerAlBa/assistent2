#!/usr/bin/env bash
# Zertifikate fuer punkt erzeugen: eigene CA, Serverzertifikat, Klientenzertifikate.
#
# Uvicorn spricht TLS direkt und verlangt ein Klientenzertifikat, es gibt keinen Reverse
# Proxy. Wer kein gueltiges Zertifikat vorweist, wird von der TLS-Schicht abgewiesen und
# erreicht die Anwendung nicht.
#
# Aufruf auf punkt-core, als root:
#   BIND_ADRESSE=192.168.1.50 ./erzeuge-zertifikate.sh
#
# Ergebnis in /etc/punkt/tls. Die CA-Schluesseldatei bleibt dort und wird nie kopiert.
# Nichts davon gehoert ins Repo.

set -euo pipefail

ZIEL="${ZIEL:-/etc/punkt/tls}"
BIND_ADRESSE="${BIND_ADRESSE:-}"
GUELTIG_TAGE_CA="${GUELTIG_TAGE_CA:-3650}"
GUELTIG_TAGE="${GUELTIG_TAGE:-825}"
DIENSTNUTZER="${DIENSTNUTZER:-punkt}"

if [[ -z "${BIND_ADRESSE}" ]]; then
  echo "Fehler: BIND_ADRESSE ist nicht gesetzt. Das ist die Adresse der VM, unter der" >&2
  echo "die Oberflaeche erreichbar ist. Sie muss im Serverzertifikat stehen, sonst" >&2
  echo "schlaegt die Namenspruefung im Browser fehl." >&2
  exit 1
fi

if ! command -v openssl > /dev/null; then
  echo "Fehler: openssl fehlt." >&2
  exit 1
fi

install -d -m 0750 "${ZIEL}"
cd "${ZIEL}"

erzeuge_ca() {
  if [[ -f ca.pem ]]; then
    echo "CA vorhanden, wird nicht neu erzeugt."
    return
  fi
  echo "CA erzeugen"
  openssl req -x509 -newkey rsa:4096 -sha256 -days "${GUELTIG_TAGE_CA}" -nodes \
    -keyout ca-key.pem -out ca.pem \
    -subj "/CN=punkt-CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign"
}

# $1 Dateibasis, $2 CN, $3 Verwendung (server|client), $4 SAN-Zeile oder leer
erzeuge_zertifikat() {
  local basis="$1" cn="$2" verwendung="$3" san="$4"
  if [[ -f "${basis}.pem" ]]; then
    echo "${basis} vorhanden, wird nicht neu erzeugt."
    return
  fi
  echo "${basis} erzeugen"
  openssl req -newkey rsa:2048 -sha256 -nodes \
    -keyout "${basis}-key.pem" -out "${basis}.csr" \
    -subj "/CN=${cn}"

  {
    echo "basicConstraints=critical,CA:FALSE"
    echo "keyUsage=critical,digitalSignature,keyEncipherment"
    if [[ "${verwendung}" == "server" ]]; then
      echo "extendedKeyUsage=serverAuth"
    else
      echo "extendedKeyUsage=clientAuth"
    fi
    if [[ -n "${san}" ]]; then
      echo "subjectAltName=${san}"
    fi
  } > "${basis}.ext"

  openssl x509 -req -in "${basis}.csr" -CA ca.pem -CAkey ca-key.pem -CAcreateserial \
    -days "${GUELTIG_TAGE}" -sha256 -extfile "${basis}.ext" -out "${basis}.pem"

  rm -f "${basis}.csr" "${basis}.ext"
}

erzeuge_ca

# Serverzertifikat. localhost muss enthalten sein, der Healthcheck im Container ruft
# https://localhost:8443/healthz auf.
erzeuge_zertifikat server "punkt" server \
  "DNS:punkt,DNS:localhost,IP:${BIND_ADRESSE},IP:127.0.0.1"

# Klientenzertifikat fuer den Healthcheck des Containers
erzeuge_zertifikat gesundheit "punkt-healthcheck" client ""

# Klientenzertifikate fuer die Nutzung
erzeuge_zertifikat klient-rechner "punkt-rechner" client ""
erzeuge_zertifikat klient-telefon "punkt-telefon" client ""

# Fuer das Telefon wird eine PKCS12-Datei gebraucht, Einzeldateien lassen sich dort
# nicht importieren. Das Passwort wird abgefragt und nirgends gespeichert.
if [[ ! -f klient-telefon.p12 ]]; then
  echo "PKCS12 fuer das Telefon erzeugen. Das Passwort wird beim Import gebraucht."
  openssl pkcs12 -export \
    -inkey klient-telefon-key.pem -in klient-telefon.pem -certfile ca.pem \
    -name "punkt Telefon" \
    -keypbe aes-256-cbc -certpbe aes-256-cbc -macalg sha256 \
    -out klient-telefon.p12
  # Falls das Telefon den Import ablehnt, weil es die neuere Verschluesselung nicht
  # kennt: dieselbe Zeile noch einmal mit -legacy statt der drei Algorithmusangaben.
fi

chown -R "root:${DIENSTNUTZER}" "${ZIEL}"
chmod 0750 "${ZIEL}"
chmod 0640 "${ZIEL}"/*.pem
chmod 0600 "${ZIEL}"/ca-key.pem
[[ -f "${ZIEL}/klient-telefon.p12" ]] && chmod 0640 "${ZIEL}/klient-telefon.p12"

echo
echo "Fertig. Inhalt von ${ZIEL}:"
ls -l "${ZIEL}"
echo
echo "In /etc/punkt/punkt.env eintragen:"
echo "  PUNKT_TLS_ZERTIFIKAT=/tls/server.pem"
echo "  PUNKT_TLS_SCHLUESSEL=/tls/server-key.pem"
echo "  PUNKT_TLS_CA=/tls/ca.pem"
echo "Die Pfade sind die im Container, ${ZIEL} wird dort als /tls eingehaengt."
echo
echo "Die CA-Schluesseldatei ca-key.pem bleibt auf dieser VM. Sie wird nur zum"
echo "Ausstellen weiterer Klientenzertifikate gebraucht."
