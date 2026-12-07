#!/bin/sh
set -eu

python_version=$(python -c 'import platform; print(platform.python_version())')
case "$python_version" in
    3.14.*) ;;
    *)
        echo "expected Python 3.14.x, got $python_version" >&2
        exit 1
        ;;
esac

# The smoke environment is disposable. Do not retain its downloaded packages
# in the published image (or expose test-only package metadata to scanners).
export UV_NO_CACHE=1

smoke_venv=$(mktemp -d)
# Clean up on every exit. The signal traps only exit, which runs the EXIT
# trap: trapping a signal with the cleanup alone would let the script carry on.
trap 'rm -rf "$smoke_venv"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

uv venv --python python "$smoke_venv"

# Prove every compatibility artifact is a wheel uv can install without an
# index or build backend. Dependencies are intentionally handled by the
# consumer's normal requirements resolution.
uv pip install \
    --python "$smoke_venv/bin/python" \
    --no-index \
    --no-deps \
    --find-links=/opt/wheels \
    --requirement=/opt/wheels/requirements.txt

# e2e-gpu's native pins that are NOT in the wheelhouse must come from published
# Python 3.14 wheels. Force binaries so a pin without a wheel for this
# architecture fails the image build here instead of in a consumer's CI job.
uv pip install \
    --python "$smoke_venv/bin/python" \
    --only-binary=:all: \
    Django==6.1.4 \
    cffi==2.0.0 \
    pycparser==2.21 \
    numpy==2.3.2 \
    pandas==2.3.3 \
    pillow==11.3.0 \
    matplotlib==3.10.5 \
    regex==2025.7.31

"$smoke_venv/bin/python" -c 'from cffi import FFI; import cffi; ffi = FFI(); ffi.cdef("size_t strlen(const char *s);"); assert ffi.dlopen(None).strlen(b"wheelhouse") == 10; assert cffi.__version__ == "2.0.0"'
"$smoke_venv/bin/python" -c 'import matplotlib, numpy, pandas; assert matplotlib.__version__ == "3.10.5"; assert numpy.__version__ == "2.3.2"; assert pandas.__version__ == "2.3.3"'
"$smoke_venv/bin/python" -c 'import regex; assert regex.match(r"\p{L}+", "wheelhouse")'
"$smoke_venv/bin/python" - <<'PY'
from django.conf import settings

settings.configure(
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": "wheelhouse_smoke",
        }
    },
)

import django

django.setup()

from django.db import connections

# Loading the backend (no connection is opened) runs Django's own
# mysqlclient version gate against the wheel built into /opt/wheels.
database = connections["default"].Database
assert database.version_info[:3] == (2, 3, 2), database.version_info
PY
