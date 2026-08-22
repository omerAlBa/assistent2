"""Healthcheck fuer den Radicale-Container.

Radicale antwortet auf eine Anfrage ohne Zugangsdaten mit 401. Das ist der Nachweis,
dass der Dienst laeuft, und darf nicht als Fehler gewertet werden. Gewertet wird nur:
kommt eine HTTP-Antwort zurueck.
"""

import sys
import urllib.error
import urllib.request

ADRESSE = "http://localhost:5232/"
ZEITGRENZE_S = 5


def main() -> int:
    try:
        with urllib.request.urlopen(ADRESSE, timeout=ZEITGRENZE_S) as antwort:
            return 0 if antwort.status < 500 else 1
    except urllib.error.HTTPError as fehler:
        # 401 und 404 bedeuten: der Dienst laeuft und antwortet.
        return 0 if fehler.code < 500 else 1
    except OSError as fehler:
        print(f"radicale nicht erreichbar: {fehler}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
