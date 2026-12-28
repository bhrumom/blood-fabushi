# syntax=docker/dockerfile:1.7
# Multi-stage production Dockerfile for Blood-Fabushi v4.0.0-beta.1
# Builds pure-Blood release binaries (`fabushi-server`, `fabushi-miniapp-server`,
# `fabushi-cli`, `fabushi-remote-daemon`) with zero `unsafe`.

FROM ubuntu:24.04 AS builder

ARG BLOOD_VERSION=0.0.25
ARG TARGETARCH=amd64

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl clang git lld tar xz-utils \
    && rm -rf /var/lib/apt/lists/*

RUN ARCH=$([ "$TARGETARCH" = "arm64" ] && echo "arm64" || echo "x86_64") \
    && mkdir -p /opt/blood \
    && curl -fsSL "https://github.com/anomalyco/blood/releases/download/v${BLOOD_VERSION}/blood-${BLOOD_VERSION}-linux-${ARCH}.tar.gz" \
       | tar -xz -C /opt/blood

ENV PATH="/opt/blood:${PATH}"
WORKDIR /src
COPY . .

RUN mkdir -p /out \
    && blood pkg fetch \
    && blood build --release fabushi_server.main -o /out/fabushi-server \
    && blood build --release fabushi_miniapp_server.main -o /out/fabushi-miniapp-server \
    && blood build --release fabushi_cli.main -o /out/fabushi-cli \
    && blood build --release fabushi_remote_daemon.main -o /out/fabushi-remote-daemon

FROM ubuntu:24.04 AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl tini \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 10001 -s /usr/sbin/nologin fabushi \
    && mkdir -p /data && chown -R fabushi:fabushi /data

COPY --from=builder /out/fabushi-server /usr/local/bin/fabushi-server
COPY --from=builder /out/fabushi-miniapp-server /usr/local/bin/fabushi-miniapp-server
COPY --from=builder /out/fabushi-cli /usr/local/bin/fabushi-cli
COPY --from=builder /out/fabushi-remote-daemon /usr/local/bin/fabushi-remote-daemon

USER fabushi
WORKDIR /data

ENV FABUSHI_PORT=8080 \
    FABUSHI_MINIAPP_PORT=8090 \
    FABUSHI_DB_PATH=/data/fabushi.db \
    FABUSHI_PUBLIC_ORIGIN=https://connect.ombhrum.com

EXPOSE 8080 8090

HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8080/ready || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["fabushi-server", "--host", "0.0.0.0", "--port", "8080", "--db", "/data/fabushi.db"]
