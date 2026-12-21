FROM alpine:3.20 AS helm-cli

ARG TARGETARCH
RUN apk add --no-cache ca-certificates curl \
    && case "$TARGETARCH" in \
         amd64) helm_sha=61f88ab166748cb19604d7884cb100ae9ccb13804ddeb98e08af167eacbb6a14 ;; \
         arm64) helm_sha=b54c04b4e0b2540bbdc08c17a121dab70e9a2ed0de5705528fec68a5fd3b85a7 ;; \
         *) echo "unsupported Helm architecture: $TARGETARCH" >&2; exit 1 ;; \
       esac \
    && curl --fail --location --silent --show-error \
         "https://get.helm.sh/helm-v3.21.4-linux-${TARGETARCH}.tar.gz" -o /tmp/helm.tar.gz \
    && echo "$helm_sha  /tmp/helm.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/helm.tar.gz -C /tmp "linux-${TARGETARCH}/helm"

FROM python:3.12-slim

ARG TARGETARCH

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HELM_BINARY_PATH=/usr/local/bin/helm

WORKDIR /app

COPY --from=helm-cli /tmp/linux-${TARGETARCH}/helm /usr/local/bin/helm

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# Entrypoint waits for the DB, runs migrations and seeds the admin user
RUN chmod +x /app/entrypoint.sh

# Drop privileges: create an unprivileged user, hand it the app dir, switch.
RUN groupadd --system --gid 1001 appuser \
    && useradd --system --uid 1001 --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data/audit-spool \
    && chmod 700 /app/data/audit-spool \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health/ready', timeout=3).read()" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["python", "-m", "scripts.run_api"]
