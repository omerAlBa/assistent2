# Radicale als CalDAV-Server, siehe ADR-0002.
#
# Eigenes Image statt eines Fremd-Images aus der Registry: die Lieferkette ist damit
# Python plus eine festgelegte Radicale-Version von PyPI, nichts weiter.

ARG IMAGE_PYTHON=python:3.12-slim-bookworm

FROM ${IMAGE_PYTHON}

ARG RADICALE_VERSION

RUN test -n "${RADICALE_VERSION}" || (echo "RADICALE_VERSION fehlt, siehe deploy/versionen.env" && exit 1) \
    && pip install --no-cache-dir "radicale==${RADICALE_VERSION}" "bcrypt>=4,<5" \
    && useradd --system --uid 10002 --no-create-home --shell /usr/sbin/nologin radicale \
    && mkdir -p /daten/collections \
    && chown -R radicale:radicale /daten

# Healthcheck. Radicale antwortet ohne Zugangsdaten mit 401, das ist ein gueltiges
# Zeichen von Betriebsbereitschaft und darf nicht als Fehler gewertet werden.
COPY pruefung.py /pruefung.py

USER radicale
EXPOSE 5232

ENTRYPOINT ["python", "-m", "radicale", "--config", "/etc/radicale/config"]
