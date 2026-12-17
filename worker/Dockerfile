# syntax=docker/dockerfile:1
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
# The optional CA is supplied only at build time. Remove the base image's
# standalone Pebble service manager, which has no role in a one-shot worker.
RUN --mount=type=secret,id=proxy_ca \
    set -e; export DEBIAN_FRONTEND=noninteractive; \
    aptcmd() { apt-get -o Acquire::http::Proxy="$HTTP_PROXY" -o Acquire::https::Proxy="$HTTPS_PROXY" -o Acquire::https::CaInfo=/run/secrets/proxy_ca -o APT::Update::Error-Mode=any "$@"; }; \
    aptcmd update -qq; \
    aptcmd upgrade --no-install-recommends -y; \
    aptcmd install --no-install-recommends -y python3 prusa-slicer=2.9.4+dfsg-4; \
    rm -f /usr/bin/pebble; \
    rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN --mount=type=bind,source=worker,target=/src/worker,readonly \
    --mount=type=bind,source=backend/app,target=/src/app,readonly \
    mkdir -p /opt/worker /work \
    && cp /src/worker/*.py /opt/worker/ \
    && cp /src/app/analysis/cgroups.py /opt/worker/cgroups.py \
    && cp /src/app/analysis/profile_config.py /opt/worker/profiles.py \
    && cp /src/app/intake/validation.py /opt/worker/structural.py \
    && dpkg-query -W > /opt/worker/debian-packages.txt \
    && chmod -R a+rX /opt/worker
USER 10001:10001
WORKDIR /work
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8", "HOME=/work/home", "XDG_CONFIG_HOME=/work/home", "PYTHONDONTWRITEBYTECODE=1", "/usr/bin/python3", "-I", "-B", "/opt/worker/main.py"]
