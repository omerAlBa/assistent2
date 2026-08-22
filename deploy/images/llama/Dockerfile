# llama.cpp Server, CPU-only, aus den Quellen gebaut.
#
# Aus den Quellen und nicht aus einem fertigen Image, damit die verwendete Version ein
# nachvollziehbarer Git-Tag ist und die Uebersetzungsoptionen zur Hardware passen:
# Zen 3 hat AVX2 und FMA, aber kein AVX-512.
#
# Der Bau braucht Netzzugang und findet deshalb im Wartungsfenster statt, siehe
# docs/netzwerk.md Abschnitt 4.

ARG IMAGE_DEBIAN=debian:bookworm-slim

FROM ${IMAGE_DEBIAN} AS bau

ARG LLAMA_CPP_REF

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        build-essential \
        cmake \
        git \
        ca-certificates \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /quelle

# Kein Klonen von master. Ohne festen Ref ist der Bau nicht reproduzierbar.
RUN test -n "${LLAMA_CPP_REF}" || (echo "LLAMA_CPP_REF fehlt, siehe deploy/versionen.env" && exit 1) \
    && git clone --depth 1 --branch "${LLAMA_CPP_REF}" https://github.com/ggml-org/llama.cpp.git .

# GGML_NATIVE=OFF plus explizite Befehlssaetze: der Bau soll nicht von der CPU des
# Bauhosts abhaengen, sondern von der bekannten Ziel-CPU.
# LLAMA_CURL=OFF: kein Modell-Download zur Laufzeit, Regel 1 und Regel 3.
RUN cmake -B build \
        -DCMAKE_BUILD_TYPE=Release \
        -DGGML_NATIVE=OFF \
        -DGGML_AVX=ON \
        -DGGML_AVX2=ON \
        -DGGML_FMA=ON \
        -DGGML_F16C=ON \
        -DGGML_AVX512=OFF \
        -DLLAMA_CURL=OFF \
        -DLLAMA_BUILD_TESTS=OFF \
        -DLLAMA_BUILD_EXAMPLES=OFF \
        -DLLAMA_BUILD_SERVER=ON \
    && cmake --build build --config Release --target llama-server -j "$(nproc)"

FROM ${IMAGE_DEBIAN} AS laufzeit

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        libgomp1 \
        curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin llama

COPY --from=bau /quelle/build/bin/llama-server /usr/local/bin/llama-server
# Bei statisch gelinkten Bauten sind hier keine Bibliotheken; der Aufruf darf nicht
# scheitern, wenn das Verzeichnis leer ist.
COPY --from=bau /quelle/build/bin/ /tmp/bin/
RUN find /tmp/bin -name '*.so*' -exec cp -a {} /usr/local/lib/ \; 2>/dev/null || true \
    && rm -rf /tmp/bin \
    && ldconfig

USER llama
EXPOSE 8080

ENTRYPOINT ["/usr/local/bin/llama-server"]
