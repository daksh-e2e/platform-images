# =============================================================================
# PYTHON CI/CD BASE IMAGE — Python 3.14
# =============================================================================
# Pre-baked CI image for Python services. Patch version floats on rebuild
# (3.14-slim-trixie always resolves to the latest 3.14.x). Debian is pinned to
# 13 (trixie): /opt/wheels is installed into python:3.14-slim-trixie build
# stages and run on python:3.14-distroless (Debian 13), so its mysqlclient wheel
# must be built against the same glibc and libmariadb.
# Differs from 3.11 by MySQL, FreeType and libxml2/libxslt/libxmlsec headers
# and the e2e-gpu /opt/wheels wheelhouse.
#
# Components:
#   python 3.14 (slim)         — from official python image
#   uv, uvx                    — pinned, from official astral-sh image
#   /opt/wheels                — e2e-gpu Python 3.14 compatibility wheels
#   pipenv, ansible            — env + deploy tooling
#   ruff, pyright, semgrep     — lint / typecheck / SAST
#   pytest + django stack      — test + framework batteries
# =============================================================================

FROM mirror.gcr.io/library/python:3.14-slim-trixie

LABEL org.opencontainers.image.source="https://github.com/e2enetworks-oss/platform-images" \
      org.opencontainers.image.description="Python 3.14 CI base image (uv, pipenv, ansible, ruff, pytest, Django stack, MySQL headers, libxmlsec, e2e-gpu wheelhouse)" \
      org.opencontainers.image.licenses="MIT"

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

# Install uv from official image (single static binary, pinned)
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uvx /usr/local/bin/uvx

# Install system dependencies (including MySQL, FreeType and XML headers)
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    git \
    openssh-client \
    build-essential \
    pkg-config \
    default-libmysqlclient-dev \
    libfreetype6-dev \
    libxml2-dev \
    libxslt1-dev \
    libxmlsec1-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# Build reusable wheels for e2e-gpu's Python 3.14 pins that PyPI does not
# publish as wheels (sdist-only packages, and mysqlclient, which never ships
# Linux wheels). This runs once per target architecture, so /opt/wheels
# contains native amd64 or arm64 wheels and consumers can install with
# source builds disabled.
#
# - PIP_NO_CACHE_DIR is unset, not set to 0: pip disables its cache for ANY
#   value of that variable, so `=0` would leave the cache mount unused.
# - A single `-r` install tolerates comments and blank lines in the pin list.
# - wheelhouse-build-constraints.txt pins the isolated build backend, so these
#   legacy sdists do not break when a newer setuptools drops an API they use.
COPY wheelhouse-requirements.txt wheelhouse-build-constraints.txt /tmp/
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    unset PIP_NO_CACHE_DIR \
    && export PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10 \
    && mkdir -p /opt/wheels \
    && python -m pip wheel \
        --no-deps \
        --build-constraint=/tmp/wheelhouse-build-constraints.txt \
        --wheel-dir=/opt/wheels \
        --requirement=/tmp/wheelhouse-requirements.txt \
    && cp /tmp/wheelhouse-requirements.txt /opt/wheels/requirements.txt \
    && rm -f /tmp/wheelhouse-requirements.txt /tmp/wheelhouse-build-constraints.txt

# Install all Python packages in a single layer. --find-links reuses the
# mysqlclient wheel built above instead of compiling it a second time.
RUN pip install --no-cache-dir --no-compile --prefer-binary \
    --find-links=/opt/wheels \
    pipenv \
    ansible \
    # Quality tools
    ruff==0.17.6 \
    pre-commit==4.7.0 \
    pyright==1.1.414 \
    semgrep==1.188.0 \
    coverage==7.18.0 \
    # Testing
    pytest==9.2.0 \
    pytest-django==4.14.0 \
    pytest-html==4.2.0 \
    pytest-sugar==1.1.1 \
    # Core Django (stable versions)
    Django==5.2.20 \
    djangorestframework==3.18.3 \
    django-environ==0.14.0 \
    mysqlclient==2.3.2 \
    # Django extensions and additional packages
    django-allauth==65.23.0 \
    django-appconf==1.2.0 \
    django-cors-headers==4.9.0 \
    django-countries==7.6.1 \
    django-dbtemplates==4.0 \
    django-extensions==4.1 \
    django-tinymce==4.1.0 \
    django-safedelete==1.5.0 \
    drf-spectacular==0.30.0 \
    # Additional testing and development tools
    django-stubs==5.2.9 \
    djangorestframework-stubs==3.16.9 \
    factory-boy==3.3.3 \
    Werkzeug==3.1.9 \
    ipdb==0.13.13 \
    # Core dependencies
    asgiref==3.13.0 \
    cryptography==51.0.0 \
    pycparser==2.23 \
    PyJWT==2.15.1 \
    pymemcache==4.0.0 \
    sqlparse==0.6.1 \
    typing_extensions==4.16.0 \
    whitenoise==6.12.0 \
    # Common utilities
    setuptools \
    wheel \
    && pipenv --version \
    && find /usr/local -type d -name __pycache__ -prune -exec rm -rf {} +

# The same smoke test is run during both native architecture builds. Keeping it
# in the final image also lets consumers verify a pulled manifest explicitly.
COPY --chmod=0755 smoke-test.sh /usr/local/bin/python314-smoke-test
RUN python314-smoke-test

# Set working directory
WORKDIR /app

# Create a non-root user for security
RUN useradd --create-home --shell /bin/bash app \
    && chown -R app:app /app
USER app
