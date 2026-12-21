# syntax=docker/dockerfile:1
FROM python:3.14.11-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76 AS interpreter
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd AS builder
RUN --mount=type=secret,id=proxy_ca \
    set -e; export DEBIAN_FRONTEND=noninteractive; \
    aptcmd() { apt-get -o Acquire::http::Proxy="$HTTP_PROXY" -o Acquire::https::Proxy="$HTTPS_PROXY" -o Acquire::https::CaInfo=/run/secrets/proxy_ca -o APT::Update::Error-Mode=any "$@"; }; \
    aptcmd update -qq; \
    aptcmd install --no-install-recommends -y \
        ca-certificates curl patch xz-utils cmake ninja-build clang g++ pkg-config \
        libbgcode-dev libboost-filesystem-dev libboost-thread-dev libboost-log-dev \
        libboost-locale-dev libboost-regex-dev libboost-chrono-dev libboost-atomic-dev \
        libboost-date-time-dev libboost-iostreams-dev libboost-nowide-dev \
        libcereal-dev libcgal-dev libcurl4-gnutls-dev libdbus-1-dev libeigen3-dev \
        libexpat1-dev libglew-dev libheatshrink-dev libjpeg-dev libnanosvg-dev \
        libnlopt-cxx-dev libopenvdb-dev libpng-dev libqhull-dev libssl-dev libtbb-dev \
        libudev-dev libz3-dev nlohmann-json3-dev zlib1g-dev; \
    rm -rf /var/lib/apt/lists/*

# Same Ubuntu source release and distribution patches as the audited GUI package.
# Both archives must verify before either is unpacked.
RUN --mount=type=secret,id=proxy_ca \
    set -eu; mkdir /src; cd /src; \
    if [ -f /run/secrets/proxy_ca ]; then export CURL_CA_BUNDLE=/run/secrets/proxy_ca; fi; \
    url=https://archive.ubuntu.com/ubuntu/pool/universe/s/slic3r-prusa; \
    curl -fsS --retry 3 "$url/slic3r-prusa_2.9.4+dfsg.orig.tar.xz" -o upstream.tar.xz; \
    curl -fsS --retry 3 "$url/slic3r-prusa_2.9.4+dfsg-4.debian.tar.xz" -o packaging.tar.xz; \
    echo 'bf2a2c7c09d3743e9d9cdf1443d80638f77e3a0c3919110395cba684f1ce9a67  upstream.tar.xz' | sha256sum -c -; \
    echo '00e8bc4f7e80a94a1f49f2ccc541955cb1b3570dd831cfdc3df6c3412159ffad  packaging.tar.xz' | sha256sum -c -; \
    tar -xJf upstream.tar.xz --strip-components=1; tar -xJf packaging.tar.xz; \
    while read -r name; do patch --batch --fuzz=0 -p1 < "debian/patches/$name"; done < debian/patches/series; \
    rm upstream.tar.xz packaging.tar.xz

# Build only the CLI. NanoSVG is normally linked via the GUI target.
ARG BUILD_JOBS=4
RUN --network=none --mount=type=cache,id=3dps-prusa-2.9.4-dfsg4,target=/build,sharing=locked \
    --mount=type=bind,source=worker/build-cli.sh,target=/build-cli.sh,readonly \
    sh /build-cli.sh

FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd AS runtime
# The optional CA is supplied only at build time. Remove the base image's
# standalone Pebble service manager, which has no role in a one-shot worker.
RUN --mount=type=secret,id=proxy_ca \
    set -e; export DEBIAN_FRONTEND=noninteractive; \
    aptcmd() { apt-get -o Acquire::http::Proxy="$HTTP_PROXY" -o Acquire::https::Proxy="$HTTPS_PROXY" -o Acquire::https::CaInfo=/run/secrets/proxy_ca -o APT::Update::Error-Mode=any "$@"; }; \
    aptcmd update -qq; \
    aptcmd upgrade --no-install-recommends -y; \
    aptcmd install --no-install-recommends -y python3 binutils libffi8 libbz2-1.0 libzstd1 \
        libboost-chrono1.90.0 libboost-filesystem1.90.0 libboost-log1.90.0 \
        libboost-nowide1.90.0 libboost-thread1.90.0 libexpat1 libjpeg8 libmpfr6 \
        libnlopt0 libopenvdb10.0t64 libpng16-16t64 libqhull-r8.0 libqhullcpp8.0 \
        libtbb12 libtbbmalloc2 libz3-4; \
    rm -f /usr/bin/pebble; \
    rm -rf /var/lib/apt/lists/*

FROM runtime AS assemble
COPY --from=interpreter /usr/local/ /usr/local/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN --network=none --mount=type=bind,from=builder,source=/out,target=/engine,readonly \
    --mount=type=bind,source=scripts/runtime_root.py,target=/assemble.py,readonly \
    set -eu; \
    install -m 755 /engine/prusa-slicer /usr/bin/; \
    install -Dm644 -t /usr/share/doc/prusa-slicer /engine/LICENSE /engine/copyright; \
    ldd /usr/bin/prusa-slicer > /tmp/linked; \
    if grep -iE 'not found|webkit|javascriptcore|libwx|libgtk' /tmp/linked; then exit 1; fi; \
    rm /tmp/linked; \
    prusa-slicer --help | grep -F '(without GUI support)'; \
    /usr/bin/python3 -B /assemble.py worker /runtime; \
    mkdir -p /runtime/opt/worker; \
    z3=$(dpkg-query --admindir=/runtime/var/lib/dpkg -W -f='${Version}' libz3-4); \
    echo "Worker Z3 version $z3"; dpkg --compare-versions "$z3" ge 4.8.8; \
    dpkg-query --admindir=/runtime/var/lib/dpkg -W > /runtime/opt/worker/debian-packages.txt

FROM scratch AS worker
ENV LANG=C.UTF-8
COPY --from=assemble /runtime/ /
COPY --chmod=644 worker/*.py /opt/worker/
COPY --chmod=644 backend/app/analysis/cgroups.py /opt/worker/cgroups.py
COPY --chmod=644 backend/app/analysis/profile_config.py /opt/worker/profiles.py
COPY --chmod=644 backend/app/intake/validation.py /opt/worker/structural.py
USER 10001:10001
WORKDIR /work
# Boost resolves the native executable through /proc/self/exe, which is
# available in the final build container but absent in a bare chroot.
RUN --network=none ["/usr/local/bin/python3", "-IB", "-c", "import asyncio, hashlib, pyexpat, subprocess, sys, zipfile; print(sys.version, pyexpat.EXPAT_VERSION); assert sys.version_info[:3] == (3,14,11) and pyexpat.version_info >= (2,8,0) and hashlib.sha256(b'').digest_size == 32; banner = subprocess.check_output(['/usr/bin/prusa-slicer', '--help'], text=True).splitlines()[0]; print(banner); assert '(without GUI support)' in banner"]
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8", "HOME=/work/home", "XDG_CONFIG_HOME=/work/home", "PYTHONDONTWRITEBYTECODE=1", "/usr/local/bin/python3", "-I", "-B", "/opt/worker/main.py"]
