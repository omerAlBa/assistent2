"""Alembic-Umgebung.

Die Datenbank-URL kommt ausschliesslich aus der Umgebung, damit keine Zugangsdaten im
Repo stehen. Aufruf im laufenden Stack:

    docker compose exec app alembic upgrade head
"""

import asyncio
import os
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.db.models import Basis

konfiguration = context.config

if konfiguration.config_file_name is not None:
    fileConfig(konfiguration.config_file_name)

datenbank_url = os.environ.get("DATENBANK_URL")
if not datenbank_url:
    raise RuntimeError("DATENBANK_URL ist nicht gesetzt")
konfiguration.set_main_option("sqlalchemy.url", datenbank_url)

ziel_metadaten = Basis.metadata


def offline_ausfuehren() -> None:
    context.configure(
        url=datenbank_url,
        target_metadata=ziel_metadaten,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _migrationen(verbindung: Connection) -> None:
    context.configure(
        connection=verbindung,
        target_metadata=ziel_metadaten,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def online_ausfuehren() -> None:
    maschine = async_engine_from_config(
        konfiguration.get_section(konfiguration.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with maschine.connect() as verbindung:
        await verbindung.run_sync(_migrationen)
    await maschine.dispose()


if context.is_offline_mode():
    offline_ausfuehren()
else:
    asyncio.run(online_ausfuehren())
