# syntax=docker/dockerfile:1
FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV STORAGE_ROOT=/srv/private_uploads
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/srv/backend:/srv
WORKDIR /srv/backend
COPY backend/requirements.txt ./requirements.txt
# The optional build secret supplies managed-cloud CA trust without putting it
# in any image layer. Ordinary local builders use the image's normal CA bundle.
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then \
      PIP_CERT=/run/secrets/proxy_ca pip install --no-cache-dir --require-hashes -r requirements.txt; \
    else \
      pip install --no-cache-dir --require-hashes -r requirements.txt; \
    fi
RUN useradd --uid 10001 --create-home app && mkdir -p /srv/private_uploads && chown app:app /srv/private_uploads && chmod 700 /srv/private_uploads
# Include Debian security updates for libraries flagged in the pinned base.
RUN --mount=type=secret,id=proxy_ca \
    export DEBIAN_FRONTEND=noninteractive; \
    apt-get -o Acquire::http::Proxy="$HTTP_PROXY" -o Acquire::https::Proxy="$HTTPS_PROXY" -o Acquire::https::CaInfo=/run/secrets/proxy_ca update -o APT::Update::Error-Mode=any -qq \
    && apt-get -o Acquire::http::Proxy="$HTTP_PROXY" -o Acquire::https::Proxy="$HTTPS_PROXY" -o Acquire::https::CaInfo=/run/secrets/proxy_ca install --only-upgrade --no-install-recommends -y libc-bin libc6 libzstd1 passwd libssl3t64 login.defs openssl openssl-provider-legacy \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=app:app backend/app ./app
COPY --chown=app:app backend/alembic ./alembic
COPY --chown=app:app backend/alembic.ini ./alembic.ini
COPY --chown=app:app backend/scripts/cleanup_uploads.py backend/scripts/check_operations.py ./scripts/
COPY --chown=app:app telegram_bot /srv/telegram_bot
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
