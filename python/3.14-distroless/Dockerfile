# =============================================================================
# PYTHON RUNTIME BASE IMAGE — Python 3.14, distroless, non-root
# =============================================================================
# Runtime base for Python services, not a CI image. It has no shell, no package
# manager and no pip, and it runs as the distroless `nonroot` user (65532).
# Someone who gets into a running container finds only Python and the app.
#
# Build applications in two stages: install dependencies into a venv on
# python:3.14-slim-trixie (same Debian 13, same Python build), then COPY the
# venv and the code onto this image. See "Python 3.14 distroless runtime" in
# the README.
#
# Components:
#   distroless cc-debian13:nonroot — glibc, libgcc, libstdc++, OpenSSL,
#                                    CA certificates, tzdata, nonroot user
#   python 3.14 (/usr/local)       — from the official python:3.14-slim-trixie
#   libffi, bz2, lzma, sqlite3,
#   uuid                           — shared libraries the standard library needs
#                                    (zstd and zlib already ship with distroless)
#   libmariadb3 + auth plugins     — MySQL client library used by mysqlclient,
#                                    including caching_sha2_password (MySQL 8)
#
# Left out on purpose: pip, ensurepip, idle, tkinter, readline, curses, the
# gdbm/ndbm backends of dbm, and the C headers. A server runtime needs none of
# them. The pure-Python dbm package stays, so shelve (and Celery beat's default
# scheduler) still work through dbm.sqlite3.
#
# The standard library is precompiled to bytecode (unchecked-hash .pyc). The
# image is read-only to its non-root user, so Python could never write those
# caches itself, and every process start would otherwise recompile each
# stdlib module it imports.
# =============================================================================

FROM mirror.gcr.io/library/python:3.14-slim-trixie AS python

SHELL ["/bin/bash", "-eo", "pipefail", "-c"]

# Debian packages whose shared libraries are copied into the runtime image.
# Everything else Python links against (glibc, OpenSSL, zlib, zstd, libgcc)
# is already part of distroless/cc. The smoke test loads every native module, so
# a library missing from this list fails the image build.
ARG RUNTIME_PACKAGES="libbz2-1.0 libffi8 liblzma5 libmariadb3 libsqlite3-0 libuuid1"

# hadolint ignore=DL3008
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends libmariadb3 \
    && rm -rf /var/lib/apt/lists/*

# Stage the runtime filesystem under /rootfs:
# - the shared-library files of RUNTIME_PACKAGES, plus each package's copyright
#   file as distroless keeps them (other docs and /etc left out). Debian
#   13 is merged-/usr and distroless has /lib as a symlink to /usr/lib, so any
#   /lib path is written under /usr/lib instead;
# - a dpkg status entry per package in /var/lib/dpkg/status.d, the layout
#   distroless uses, so image scanners such as Trivy still see these packages
#   and their CVEs;
#
# The loop is a RUN step of its own, not part of an && chain: bash ignores
# `set -e` inside a compound command that is followed by &&, so a failed
# dpkg-query or cp would otherwise not stop the build.
RUN mkdir -p /rootfs/var/lib/dpkg/status.d
RUN for pkg in ${RUNTIME_PACKAGES}; do \
        dpkg-query --status "$pkg" > "/rootfs/var/lib/dpkg/status.d/${pkg}"; \
        dpkg-query --listfiles "$pkg" | while IFS= read -r path; do \
            case "$path" in \
                /usr/share/doc/*/copyright) ;; \
                /usr/share/*|/etc/*) continue ;; \
            esac; \
            if [ -f "$path" ] || [ -L "$path" ]; then \
                case "$path" in \
                    /lib/*) dest="/rootfs/usr${path}" ;; \
                    *) dest="/rootfs${path}" ;; \
                esac; \
                mkdir -p "$(dirname "$dest")"; \
                cp -a "$path" "$dest"; \
            fi; \
        done; \
    done

# - /usr/local (Python) without pip, ensurepip, idle, tkinter, readline,
#   curses, the gdbm/ndbm backends and the headers, with the standard library
#   precompiled. unchecked-hash .pyc files are never re-validated against the
#   source, which is right for an image whose files cannot change. `-s/-p`
#   record the final /usr/local paths (not /rootfs/...) for tracebacks.
RUN cp -a /usr/local /rootfs/usr/ \
    && prefix=/rootfs/usr/local lib=/rootfs/usr/local/lib/python3.14 \
    && rm -rf "${prefix}/include" \
        "${prefix}"/bin/pip* "${prefix}"/bin/idle* "${prefix}"/bin/pydoc* \
        "${prefix}"/bin/python*-config \
        "${lib}"/site-packages/pip* \
        "${lib}/ensurepip" "${lib}/idlelib" "${lib}/tkinter" \
        "${lib}/turtledemo" "${lib}/turtle.py" "${lib}/curses" \
        "${lib}"/config-3.14-* \
        "${lib}"/lib-dynload/_tkinter.* "${lib}"/lib-dynload/readline.* \
        "${lib}"/lib-dynload/_curses* "${lib}"/lib-dynload/_dbm.* \
        "${lib}"/lib-dynload/_gdbm.* \
    && find /rootfs -type d -name __pycache__ -prune -exec rm -rf {} + \
    && python -m compileall -q -j0 --invalidation-mode unchecked-hash \
        -s /rootfs -p / "${lib}"

FROM gcr.io/distroless/cc-debian13:nonroot

LABEL org.opencontainers.image.source="https://github.com/e2enetworks-oss/platform-images" \
      org.opencontainers.image.description="Python 3.14 distroless runtime base image (no shell, no package manager, non-root, MySQL client library)" \
      org.opencontainers.image.licenses="MIT"

ENV LANG=C.UTF-8 \
    PYTHONUNBUFFERED=1

COPY --from=python /rootfs/ /

# The smoke test runs during both native architecture builds (exec form, as
# there is no shell). Keeping it in the image lets consumers re-run it on a
# pulled manifest: docker run --rm <image> /usr/local/lib/platform-images/python314-distroless-smoke-test.py
COPY --chmod=0755 smoke-test.py /usr/local/lib/platform-images/python314-distroless-smoke-test.py

USER 65532:65532

RUN ["/usr/local/bin/python3", "/usr/local/lib/platform-images/python314-distroless-smoke-test.py"]

ENTRYPOINT ["/usr/local/bin/python3"]
