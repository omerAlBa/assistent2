"""Gemeinsame Abhaengigkeiten der Endpunkte.

Die langlebigen Objekte haengen am Anwendungszustand und werden in app/main.py beim
Start gesetzt. Kein globaler Zustand auf Modulebene, damit Tests eigene Instanzen
einsetzen koennen.
"""

from fastapi import Request

from app.config import Einstellungen
from app.llm.client import LlamaKlient
from app.scheduler.jobs import Zeitplaner


def llama(anfrage: Request) -> LlamaKlient:
    return anfrage.app.state.llama


def konfiguration(anfrage: Request) -> Einstellungen:
    return anfrage.app.state.einstellungen


def zeitplaner(anfrage: Request) -> Zeitplaner:
    return anfrage.app.state.zeitplaner
