# syntax=docker/dockerfile:1
# Development and disposable tests. Keep the upstream server, clients and package records.
FROM postgres:16-alpine3.25@sha256:32d89e53fae4fdd5b1dfc4d5b3bab30ddc63bc11828467ac89f80e4fcb9ae585
# Require the Alpine security fix for CVE-2026-155441. Keep repository
# signature checks enabled and fail the build if the fix is unavailable.
RUN apk add --no-cache --upgrade 'krb5-libs>=1.22.5-r0'
# PostgreSQL needs /bin/sh. Supply it from the installed Bash instead of
# BusyBox. The only local package contains one symlink created here. Disable
# all network and repository access while installing this unsigned link.
RUN --network=none --mount=type=tmpfs,target=/tmp \
    set -eu; \
    mkdir -p /tmp/shell/bin; ln -s bash /tmp/shell/bin/sh; \
    apk mkpkg --info name:postgres-binsh --info version:1-r0 \
        --info 'provides:/bin/sh' --info 'depends:bash' \
        --files /tmp/shell --output /tmp/shell.apk; \
    rm /usr/local/bin/gosu /usr/local/bin/su-exec /usr/local/bin/docker-*.sh; \
    for path in /bin/* /sbin/* /usr/bin/* /usr/sbin/*; do \
        if [ -L "$path" ] && [ "$path" != /bin/sh ] && [ "$path" -ef /bin/busybox ]; then \
            /bin/busybox rm "$path"; \
        fi; \
    done; \
    apk --no-network --repositories-file /dev/null add --no-scripts --allow-untrusted \
        /tmp/shell.apk '!busybox' '!busybox-binsh' '!ssl_client'; \
    /bin/sh -ec 'test ! -e /bin/busybox && test ! -e /usr/bin/ssl_client && test ! -e /usr/local/bin/gosu'
COPY --chmod=0555 postgres-init.sh /usr/local/bin/postgres-init.sh
USER 70:70
ENTRYPOINT ["/bin/bash", "/usr/local/bin/postgres-init.sh"]
CMD ["postgres"]
