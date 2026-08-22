"""CalDAV.

Phase 1 prueft nur Erreichbarkeit, siehe ``erreichbar``. Phase 2 schreibt Termine
wirklich, siehe ``schreibe_termin``.

Zwei Regeln aus HANDOFF.md gelten hier zwingend:

- 12.6: Immer mit ausdruecklicher TZID schreiben, niemals naive lokale Zeit.
- 12.7: ``caldav_uid`` deterministisch ableiten, damit eine erneute Auswertung
  derselben Aufnahme keinen zweiten Eintrag erzeugt. Die Ableitung haengt bewusst
  nicht an der Position in einer Liste (siehe ``leite_uid_ab``): liefert das
  Sprachmodell beim naechsten Lauf dieselben Termine in anderer Reihenfolge, muss die
  UID trotzdem gleich bleiben.

Es wird kein CalDAV-Klientenpaket verwendet. Ein PUT mit selbst gebautem iCalendar
genuegt fuer die eine Operation, die gebraucht wird, und bleibt durchschaubar.
"""

import hashlib
import logging
from datetime import datetime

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


def leite_uid_ab(quelle_aeusserung_id: int, titel: str, beginn: datetime) -> str:
    """Deterministische UID aus Quelle, Titel und Beginn, siehe HANDOFF.md 12.7.

    Bewusst nicht aus einer Listenposition abgeleitet: erkennt das Sprachmodell bei
    einer erneuten Auswertung derselben Aeusserung dieselben Termine in anderer
    Reihenfolge, bleibt die UID trotzdem stabil.
    """
    schluessel = f"{quelle_aeusserung_id}|{titel.strip().lower()}|{beginn.isoformat()}"
    kurz = hashlib.sha256(schluessel.encode()).hexdigest()[:24]
    return f"punkt-{kurz}@punkt.local"


def _ics_ereignis(uid: str, titel: str, beginn: datetime, ende: datetime | None) -> bytes:
    from icalendar import Calendar, Event

    if beginn.tzinfo is None:
        raise ValueError("beginn muss zeitzonenbehaftet sein, siehe HANDOFF.md 12.6")

    kalender = Calendar()
    kalender.add("prodid", "-//punkt//de")
    kalender.add("version", "2.0")

    ereignis = Event()
    ereignis.add("uid", uid)
    ereignis.add("summary", titel)
    ereignis.add("dtstart", beginn)
    if ende is not None:
        ereignis.add("dtend", ende)
    ereignis.add("dtstamp", datetime.now(beginn.tzinfo))
    kalender.add_component(ereignis)
    return kalender.to_ical()


async def schreibe_termin(
    basis_url: str,
    nutzer: str,
    passwort: str,
    kalender: str,
    uid: str,
    titel: str,
    beginn: datetime,
    ende: datetime | None,
) -> bool:
    """Termin per PUT anlegen. Gibt True zurueck, wenn der Termin danach im Kalender
    steht, auch wenn er schon vorher dort stand.

    ``If-None-Match: *`` verhindert, dass ein zweiter Aufruf mit derselben UID einen
    bestehenden Eintrag stillschweigend ueberschreibt. Radicale antwortet in diesem
    Fall mit 412; das ist hier kein Fehler, sondern der Normalfall bei einer erneuten
    Auswertung derselben Aufnahme.
    """
    try:
        ics = _ics_ereignis(uid, titel, beginn, ende)
    except ValueError as fehler:
        _log.warning("Termin nicht schreibbar: %s", fehler)
        return False

    ziel = f"{kalender_adresse(basis_url, nutzer, kalender)}{uid}.ics"
    try:
        async with httpx.AsyncClient(timeout=10.0) as klient:
            antwort = await klient.put(
                ziel,
                content=ics,
                auth=(nutzer, passwort),
                headers={
                    "Content-Type": "text/calendar; charset=utf-8",
                    "If-None-Match": "*",
                },
            )
    except httpx.HTTPError as fehler:
        _log.warning("Kalenderschreiben fehlgeschlagen: %s", type(fehler).__name__)
        return False

    if antwort.status_code in (201, 204):
        return True
    if antwort.status_code == 412:
        _log.info("Termin existiert bereits, UID war schon vergeben")
        return True
    _log.warning("Kalenderschreiben abgelehnt: HTTP %d", antwort.status_code)
    return False
