"""CalDAV, Phase 1.

In Phase 1 wird nur geprueft, ob der Kalender erreichbar ist und die Anmeldung
funktioniert; das ist Teil der Definition of Done, Punkt 7. Termine werden erst in
Phase 2 geschrieben.

Fuer Phase 2 gilt bereits jetzt festgelegt:

- Immer mit ausdruecklicher TZID schreiben, niemals naive lokale Zeit, siehe
  HANDOFF.md 12.6.
- ``caldav_uid`` deterministisch aus der Quell-Aeusserung ableiten, damit eine erneute
  Auswertung derselben Aufnahme keinen zweiten Eintrag erzeugt, siehe HANDOFF.md 12.7.
"""

import logging

import httpx

_log = logging.getLogger(__name__)


def kalender_adresse(basis_url: str, nutzer: str, kalender: str) -> str:
    return f"{basis_url.rstrip('/')}/{nutzer}/{kalender}/"


async def erreichbar(basis_url: str, nutzer: str, passwort: str, kalender: str) -> bool:
    """Wahr, wenn der Kalender existiert und die Anmeldung angenommen wird."""
    adresse = kalender_adresse(basis_url, nutzer, kalender)
    try:
        async with httpx.AsyncClient(timeout=10.0) as klient:
            antwort = await klient.request(
                "PROPFIND",
                adresse,
                auth=(nutzer, passwort),
                headers={"Depth": "0"},
            )
    except httpx.HTTPError as fehler:
        _log.warning("Kalender nicht erreichbar: %s", type(fehler).__name__)
        return False

    if antwort.status_code == 401:
        _log.warning("Kalender lehnt die Anmeldung ab, RADICALE_NUTZER oder RADICALE_PASSWORT pruefen")
        return False
    if antwort.status_code == 404:
        _log.warning("Kalender %s existiert nicht, siehe deploy/radicale/README.md", kalender)
        return False
    # 207 Multi-Status ist die erwartete Antwort auf PROPFIND.
    return antwort.status_code in (200, 207)
