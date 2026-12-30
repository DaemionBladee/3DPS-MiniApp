# syntax=docker/dockerfile:1
FROM python:3.12-alpine3.25@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc AS build
ENV PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8
COPY scripts/runtime_root.py /build/
COPY backend/requirements.txt /build/
# Keep apk signatures and package records. Build greenlet from its locked
# sdist so it links to the maintained system runtime instead of a private GCC 14.
RUN --mount=type=secret,id=proxy_ca \
    set -eu; \
    if [ -f /run/secrets/proxy_ca ]; then export SSL_CERT_FILE=/run/secrets/proxy_ca PIP_CERT=/run/secrets/proxy_ca; fi; \
    apk add --no-cache g++ musl-dev; \
    mkdir -p /runtime/etc/apk; cp -R /etc/apk/keys /etc/apk/repositories /runtime/etc/apk/; \
    apk --root /runtime --initdb --no-cache --no-scripts add \
        alpine-release ca-certificates-bundle musl libseccomp libpng libturbojpeg libffi libbz2 zlib zstd-libs \
        libcrypto3 libssl3 libstdc++ libgcc; \
    echo '#include <bits/c++config.h>' | g++ -dM -E -x c++ - > /build/config; \
    grep -qx '#define _GLIBCXX_HAVE_POSIX_MEMALIGN 1' /build/config; \
    mkdir -p /build/guard/ext/pb_ds/detail/binary_heap_; \
    echo '#error Unsupported binary heap erase_if implementation' > /build/guard/ext/pb_ds/detail/binary_heap_/erase_fn_imps.hpp; \
    echo 'setuptools==80.9.0 --hash=sha256:062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922' > /build/build-requirements.txt; \
    pip install --only-binary=:all: --no-cache-dir --require-hashes -r /build/build-requirements.txt; \
    CXXFLAGS="-I/build/guard" pip install --only-binary=:all: --no-binary=greenlet --no-build-isolation \
        --target=/runtime/usr/local/lib/python3.12/site-packages --no-cache-dir --no-compile \
        --require-hashes -r /build/requirements.txt; \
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
COPY --chmod=u=rwX,go=rX backend/telegram_bot /srv/backend/telegram_bot
COPY --from=build --chown=10001:10001 /private/ /srv/
COPY --from=build --chmod=755 /runtime/usr/local/lib/python3.12/site-packages/bin/alembic /usr/local/bin/alembic
USER 10001:10001
RUN --network=none ["/usr/local/bin/python", "-I", "-c", "import asyncio, ssl, ctypes, greenlet, asyncpg, uvloop, aiohttp; from importlib.util import find_spec; assert find_spec('PIL') is None; ctypes.CDLL('libpng16.so.16'); ctypes.CDLL('libturbojpeg.so.0'); print(ssl.OPENSSL_VERSION); assert ssl.create_default_context().get_ca_certs(); ctypes.CDLL('libseccomp.so.2')"]
RUN --network=none ["/usr/local/bin/python", "-IB", "-c", "import sys; sys.path.insert(0, '/srv/backend'); from app.intake.images import decode, encode_jpeg; pixel = decode(bytes.fromhex('89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c49444154789c63606060000000040001f61738550000000049454e44ae426082'), 1); assert decode(encode_jpeg(pixel, 4096), 1) == pixel"]
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log", "--limit-concurrency", "64", "--timeout-keep-alive", "5", "--h11-max-incomplete-event-size", "16384"]
