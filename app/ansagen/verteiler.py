"""Verteiler fuer Ansagen an verbundene Browser, siehe ADR-0011.

Nur innerhalb dieses einen Anwendungsprozesses gueltig, siehe ADR-0005: es gibt keinen
zweiten Prozess, an den eine Ansage sonst nicht ankaeme. Uebertragen wird nur die
Kennung, nicht der Inhalt: der Browser holt Text und Audio anschliessend per REST ab,
das haelt die Warteschlangen klein und die Serialisierung an einer Stelle.
"""

import asyncio
import logging

_log = logging.getLogger(__name__)


class AnsageVerteiler:
    def __init__(self) -> None:
        self._abonnenten: set[asyncio.Queue] = set()

    def abonnieren(self) -> asyncio.Queue:
        warteschlange: asyncio.Queue = asyncio.Queue()
        self._abonnenten.add(warteschlange)
        return warteschlange

    def abbestellen(self, warteschlange: asyncio.Queue) -> None:
        self._abonnenten.discard(warteschlange)

    async def sende(self, ansage_id: int) -> None:
        for warteschlange in list(self._abonnenten):
            await warteschlange.put(ansage_id)
        _log.info("Ansage %d an %d verbundene Browser gemeldet", ansage_id, len(self._abonnenten))
