# syntax=docker/dockerfile:1
FROM python:3.12-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS build
ENV PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8
COPY scripts/runtime_root.py /build/
COPY backend/requirements.txt /build/
RUN --mount=type=secret,id=proxy_ca \
    set -eu; \
    ca=/etc/ssl/certs/ca-certificates.crt; \
    if [ -f /run/secrets/proxy_ca ]; then ca=/run/secrets/proxy_ca; fi; \
    apt_secure() { apt-get -o Acquire::http::Proxy="${HTTP_PROXY:-}" -o Acquire::https::Proxy="${HTTPS_PROXY:-}" -o Acquire::https::CaInfo="$ca" -o APT::Update::Error-Mode=any "$@"; }; \
    apt_secure update -qq; \
    apt_secure -y --no-install-recommends upgrade; \
    apt_secure -y --no-install-recommends install binutils libseccomp2; \
    PIP_CERT="$ca" pip install --only-binary=:all: --target=/runtime/usr/local/lib/python3.12/site-packages --no-cache-dir --no-compile --require-hashes -r /build/requirements.txt; \
    mkdir -p -m 0700 /private/private_uploads; \
    python /build/runtime_root.py api /runtime

FROM scratch
COPY --from=build /runtime/ /
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV STORAGE_ROOT=/srv/private_uploads PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv/backend:/srv PATH=/usr/local/bin:/usr/bin:/bin
WORKDIR /srv/backend
COPY --chmod=u=rwX,go=rX backend/app ./app
COPY --chmod=u=rwX,go=rX backend/alembic ./alembic
COPY --chmod=644 backend/alembic.ini ./alembic.ini
COPY --chmod=u=rwX,go=rX backend/scripts/cleanup_uploads.py backend/scripts/check_operations.py ./scripts/
COPY --chmod=u=rwX,go=rX telegram_bot /srv/telegram_bot
COPY --from=build --chown=10001:10001 /private/ /srv/
COPY --from=build --chmod=755 /runtime/usr/local/lib/python3.12/site-packages/bin/alembic /usr/local/bin/alembic
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log", "--limit-concurrency", "64", "--timeout-keep-alive", "5", "--h11-max-incomplete-event-size", "16384"]
