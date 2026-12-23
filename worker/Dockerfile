# syntax=docker/dockerfile:1
FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e AS builder
RUN apk add --no-cache build-base clang22 cmake ninja-is-really-ninja curl patch xz linux-headers \
    boost1.89-dev cereal cgal-dev gmp-dev mpfr-dev curl-dev dbus-dev eigen-dev expat-dev glew-dev \
    libjpeg-turbo-dev nlopt-dev openvdb-dev libpng-dev qhull-dev qhull-static openssl-dev onetbb-dev \
    eudev-dev z3-dev nlohmann-json zlib-dev mesa-dev blosc-dev imath-dev gettext-dev
ARG BUILD_JOBS=2
FROM builder AS cxx
COPY worker/gcc.lock /gcc/
COPY worker/gcc-patches/ /gcc/
RUN set -eu; cd /gcc; \
    while read -r hash file url; do \
        if [ ! -f "$file" ]; then \
            echo "Fetching $file"; \
            curl --retry 3 --retry-all-errors --connect-timeout 25 --retry-max-time 150 -fsSL "$url" -o "$file" || { \
                test "$file" = gcc-15.2.0.tar.xz; \
                curl --retry 3 --retry-all-errors --connect-timeout 25 --retry-max-time 150 -fsSL "https://ftp.gnu.org/gnu/gcc/gcc-15.2.0/$file" -o "$file"; \
            }; \
        fi; \
        echo "$hash  $file" | sha512sum -c -; \
    done < gcc.lock
RUN --network=none --mount=type=bind,source=worker/build-cxx.sh,target=/build-cxx.sh,readonly \
    sh /build-cxx.sh

FROM builder AS native
RUN --network=none --mount=type=bind,from=cxx,source=/fixed/headers,target=/headers,readonly \
    set -eu; header=$(find /usr/include -name stl_bvector.h | head -1); \
    test -n "$header"; cp -R /headers/. "${header%/bits/stl_bvector.h}/"
COPY worker/sources.lock /deps/
RUN set -eu; cd /deps; \
    while read -r hash path; do \
        file=${path##*/}; name=${file%%_*}; mkdir -p "$name"; \
        curl --retry 6 --retry-all-errors --connect-timeout 25 --retry-max-time 300 -fsSL "https://archive.ubuntu.com/ubuntu/$path" -o "$file"; \
        echo "$hash  $file" | sha256sum -c -; \
        case "$file" in \
            *.orig.tar.*) tar -xf "$file" --strip-components=1 -C "$name" ;; \
            *.debian.tar.*) tar -xf "$file" -C "$name" ;; \
            *) exit 1 ;; \
        esac; \
    done < sources.lock
RUN --network=none --mount=type=bind,source=worker/build-deps.sh,target=/build-deps.sh,readonly \
    sh /build-deps.sh

# Same Ubuntu source release and distribution patches as the audited GUI package.
# Both archives must verify before either is unpacked.
RUN --mount=type=secret,id=proxy_ca \
    set -eu; mkdir /src; cd /src; \
    if [ -f /run/secrets/proxy_ca ]; then export CURL_CA_BUNDLE=/run/secrets/proxy_ca; fi; \
    url=https://archive.ubuntu.com/ubuntu/pool/universe/s/slic3r-prusa; \
    curl -fsS --retry 6 --retry-all-errors --connect-timeout 25 --retry-max-time 300 "$url/slic3r-prusa_2.9.4+dfsg.orig.tar.xz" -o upstream.tar.xz; \
    curl -fsS --retry 6 --retry-all-errors --connect-timeout 25 --retry-max-time 300 "$url/slic3r-prusa_2.9.4+dfsg-4.debian.tar.xz" -o packaging.tar.xz; \
    echo 'bf2a2c7c09d3743e9d9cdf1443d80638f77e3a0c3919110395cba684f1ce9a67  upstream.tar.xz' | sha256sum -c -; \
    echo '00e8bc4f7e80a94a1f49f2ccc541955cb1b3570dd831cfdc3df6c3412159ffad  packaging.tar.xz' | sha256sum -c -; \
    tar -xJf upstream.tar.xz --strip-components=1; tar -xJf packaging.tar.xz; \
    while read -r name; do patch --batch --fuzz=0 -p1 < "debian/patches/$name"; done < debian/patches/series; \
    rm upstream.tar.xz packaging.tar.xz

# Build only the CLI. NanoSVG is normally linked via the GUI target.
RUN --network=none --mount=type=cache,id=3dps-musl-cxxfix-prusa-2.9.4-dfsg4,target=/build,sharing=locked \
    --mount=type=bind,source=worker/build-cli.sh,target=/build-cli.sh,readonly \
    sh /build-cli.sh

COPY worker/launch.c /deps/
RUN --network=none cc -O2 -Wall -Werror -fstack-protector-strong -Wl,-z,relro,-z,now /deps/launch.c -o /out/launch

FROM python:3.14.11-alpine3.25@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS assemble
COPY --from=native /out/ /engine/
COPY worker/sources.lock /engine/licenses/
COPY --from=cxx /fixed/ /fixed/
COPY scripts/runtime_root.py /assemble.py
RUN set -eu; \
    apk add --no-cache pax-utils; \
    mkdir -p /runtime/opt/worker /runtime/etc/apk /runtime/usr/bin /runtime/usr/share/doc/prusa-slicer /runtime/work; \
    cp -R /etc/apk/keys /etc/apk/repositories /runtime/etc/apk/; \
    cp /engine/launch /engine/prusa-slicer /runtime/usr/bin/; \
    cp -R /engine/licenses /engine/LICENSE /engine/copyright /runtime/usr/share/doc/prusa-slicer/; \
    scanelf -nBF '%n#p' /runtime/usr/bin/prusa-slicer | tr ',' '\n' | sort -u | sed 's/^/so:/' > /deps.txt; \
    cat /deps.txt; \
    apk --root /runtime --initdb --no-scripts --no-cache add alpine-release musl libffi libbz2 zlib zstd-libs onetbb $(cat /deps.txt); \
    apk --root /runtime info -e 'libstdc++=15.2.0-r9'; \
    cp /fixed/libstdc++.so.6 "$(readlink -f /runtime/usr/lib/libstdc++.so.6)"; \
    cp -R /fixed/licenses /runtime/usr/share/doc/prusa-slicer/gcc; \
    (cd /runtime/usr/lib && sha256sum -c /fixed/licenses/library.sha256); \
    python3 -B /assemble.py worker /runtime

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
RUN --network=none ["/usr/local/bin/python3", "-IB", "-c", "import asyncio, hashlib, pyexpat, subprocess, sys, zipfile; sys.path.insert(0, '/opt'); import worker.main; print(sys.version, pyexpat.EXPAT_VERSION); assert sys.version_info[:3] == (3,14,11) and pyexpat.version_info >= (2,8,0) and hashlib.sha256(b'').digest_size == 32; banner = subprocess.check_output(['/usr/bin/prusa-slicer', '--help'], text=True).splitlines()[0]; print(banner); assert '(without GUI support)' in banner"]
ENTRYPOINT ["/usr/bin/launch"]
