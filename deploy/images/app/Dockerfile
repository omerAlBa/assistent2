# Anwendungscontainer: FastAPI, APScheduler, Piper. Whisper laeuft im eigenen Dienst,
# siehe ADR-0006 und deploy/images/stt.
#
# Bau-Kontext ist die Repo-Wurzel, nicht dieses Verzeichnis, siehe compose.yml.
#
# Genau ein Uvicorn-Prozess, siehe ADR-0005. Der Start laeuft ueber app/start.py und
# nicht ueber die uvicorn-Kommandozeile, damit --workers nicht versehentlich gesetzt
# werden kann.

ARG IMAGE_PYTHON=python:3.12-slim-bookworm

FROM ${IMAGE_PYTHON}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /anwendung

# ffmpeg normalisiert hochgeladenes Audio auf 16 kHz Mono WAV, bevor es den
# STT-Dienst erreicht, siehe app/audio/verarbeitung.py und HANDOFF.md 12.3.
RUN apt-get update \
    && apt-get install --no-install-recommends -y ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Keine Telemetrie, Regel 2. Zusaetzlich zur Firewall.
ENV DO_NOT_TRACK=1 \
    ANONYMIZED_TELEMETRY=False \
    HF_HUB_DISABLE_TELEMETRY=1 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

COPY requirements.txt requirements.lock* ./

# Wenn requirements.lock vorhanden ist, wird ausschliesslich diese verwendet. Die Datei
# entsteht im Wartungsfenster, siehe requirements.txt.
RUN if [ -f requirements.lock ]; then \
        pip install --require-hashes -r requirements.lock; \
    else \
        echo "WARNUNG: requirements.lock fehlt, es wird ungebunden installiert" >&2; \
        pip install -r requirements.txt; \
    fi

COPY alembic.ini ./
COPY app ./app

RUN useradd --system --uid 10003 --no-create-home --shell /usr/sbin/nologin punkt \
    && chown -R punkt:punkt /anwendung

USER punkt
EXPOSE 8443

CMD ["python", "-m", "app.start"]
