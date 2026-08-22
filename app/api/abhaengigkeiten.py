"""Gemeinsame Abhaengigkeiten der Endpunkte.

Die langlebigen Objekte haengen am Anwendungszustand und werden in app/main.py beim
Start gesetzt. Kein globaler Zustand auf Modulebene, damit Tests eigene Instanzen
einsetzen koennen.
"""

from fastapi import Request

from app.ansagen.verteiler import AnsageVerteiler
from app.config import Einstellungen
from app.llm.client import LlamaKlient
from app.scheduler.jobs import Zeitplaner
from app.stt.klient import SttKlient
from app.tts.piper import PiperKlient


def llama(anfrage: Request) -> LlamaKlient:
    return anfrage.app.state.llama


def stt(anfrage: Request) -> SttKlient:
    return anfrage.app.state.stt


def piper(anfrage: Request) -> PiperKlient:
    return anfrage.app.state.piper


def ansage_verteiler(anfrage: Request) -> AnsageVerteiler:
    return anfrage.app.state.ansage_verteiler


def konfiguration(anfrage: Request) -> Einstellungen:
    return anfrage.app.state.einstellungen


def zeitplaner(anfrage: Request) -> Zeitplaner:
    return anfrage.app.state.zeitplaner
