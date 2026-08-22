"""Prozessstart.

Bewusst kein Aufruf ueber die uvicorn-Kommandozeile: hier kann ``--workers`` nicht
versehentlich gesetzt werden. Mehrere Worker wuerden den Zeitplaner mehrfach starten
und das RAM-Budget reissen, siehe ADR-0005 und HANDOFF.md 12.12.

TLS mit gegenseitiger Authentisierung, ohne Reverse Proxy. Ein Aufruf ohne gueltiges
Klientenzertifikat wird von der TLS-Schicht abgewiesen und erreicht die Anwendung nicht.
"""

import ssl

import uvicorn

from app.config import CONTAINER_PORT, einstellungen
from app.main import anwendung


def main() -> None:
    konfiguration = einstellungen()
    uvicorn.run(
        anwendung,
        host="0.0.0.0",  # noqa: S104 - im Container, veroeffentlicht wird nur die WireGuard-Adresse
        port=CONTAINER_PORT,
        ssl_certfile=str(konfiguration.punkt_tls_zertifikat),
        ssl_keyfile=str(konfiguration.punkt_tls_schluessel),
        ssl_ca_certs=str(konfiguration.punkt_tls_ca),
        ssl_cert_reqs=ssl.CERT_REQUIRED,
        # Protokollierung richtet die Anwendung selbst ein, mit Inhaltssperre.
        log_config=None,
        access_log=True,
        server_header=False,
        date_header=True,
        timeout_keep_alive=30,
    )


if __name__ == "__main__":
    main()
