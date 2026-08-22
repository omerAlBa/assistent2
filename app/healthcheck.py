"""Healthcheck des Anwendungscontainers.

Der Dienst verlangt ein Klientenzertifikat, deshalb kann der Healthcheck nicht einfach
curl aufrufen. Er benutzt ein eigenes Zertifikat, das nur fuer diesen Zweck erzeugt wird,
siehe deploy/tls/erzeuge-zertifikate.sh.

Faellt bewusst flach aus: geprueft wird, ob der Prozess antwortet, nicht ob Datenbank
und Sprachmodell gesund sind. Ein tiefer Test bei jedem Intervall wuerde die knappe
Hardware belasten. Tiefer Zustand: GET /v1/system/status.
"""

import os
import ssl
import sys
import urllib.error
import urllib.request

ADRESSE = "https://localhost:8443/healthz"
ZEITGRENZE_S = 8


def main() -> int:
    ca = os.environ.get("PUNKT_TLS_CA", "/tls/ca.pem")
    zertifikat = os.environ.get("PUNKT_TLS_PRUEFZERT", "/tls/gesundheit.pem")
    schluessel = os.environ.get("PUNKT_TLS_PRUEFSCHLUESSEL", "/tls/gesundheit-key.pem")

    for pfad in (ca, zertifikat, schluessel):
        if not os.path.isfile(pfad):
            print(f"TLS-Datei fehlt: {pfad}", file=sys.stderr)
            return 1

    kontext = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=ca)
    kontext.load_cert_chain(certfile=zertifikat, keyfile=schluessel)

    try:
        with urllib.request.urlopen(ADRESSE, timeout=ZEITGRENZE_S, context=kontext) as antwort:
            return 0 if antwort.status == 200 else 1
    except (urllib.error.URLError, ssl.SSLError, OSError) as fehler:
        print(f"punkt nicht erreichbar: {fehler}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
