# Transkriptionsdienst, siehe ADR-0006. Eigenes Image statt eines Fremd-Images: die
# Lieferkette ist damit Python plus festgelegte Paketversionen, nichts weiter.

ARG IMAGE_PYTHON=python:3.12-slim-bookworm

FROM ${IMAGE_PYTHON}

# libgomp1: Laufzeitabhaengigkeit von CTranslate2 (faster-whisper). curl: Healthcheck.
RUN apt-get update \
    && apt-get install --no-install-recommends -y libgomp1 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10004 --no-create-home --shell /usr/sbin/nologin stt

WORKDIR /dienst

COPY requirements.txt requirements.lock* .

# Gleiche Disziplin wie im Anwendungscontainer, siehe ADR-0008: sobald
# requirements.lock vorliegt, wird ausschliesslich daraus installiert.
RUN if [ -f requirements.lock ]; then \
        pip install --no-cache-dir --require-hashes -r requirements.lock; \
    else \
        echo "WARNUNG: requirements.lock fehlt, es wird ungebunden installiert" >&2; \
        pip install --no-cache-dir -r requirements.txt; \
    fi

COPY server.py .

RUN chown -R stt:stt /dienst

USER stt
EXPOSE 8090

# Keine Telemetrie, Regel 2.
ENV DO_NOT_TRACK=1 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8090"]
