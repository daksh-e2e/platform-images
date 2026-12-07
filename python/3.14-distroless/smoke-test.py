"""Smoke test for the Python 3.14 distroless runtime image.

Runs inside the image itself (there is no shell). Fails the build when:
- the image has a shell, a package manager or pip;
- it does not run as the distroless nonroot user;
- any native module or copied shared library cannot be loaded;
- the standard library's native pieces, CA certificates or time zones break;
- the MySQL client library or its MySQL 8 auth plugin is missing;
- the standard library is not precompiled, or shelve (dbm) does not work.
"""

import ctypes
import os
import pathlib
import sys

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


# Python itself.
check(sys.version_info[:2] == (3, 14), f"expected Python 3.14, got {sys.version}")

# Non-root: the distroless nonroot user.
check(os.getuid() == 65532, f"expected uid 65532, got {os.getuid()}")
check(os.getgid() == 65532, f"expected gid 65532, got {os.getgid()}")

# Distroless: no shell, no package manager, no pip.
for tool in (
    "/bin/sh", "/bin/bash", "/bin/dash", "/usr/bin/sh",
    "/usr/bin/apt", "/usr/bin/apt-get", "/usr/bin/dpkg",
    "/usr/local/bin/pip", "/usr/local/bin/pip3",
):
    check(not os.path.lexists(tool), f"{tool} must not exist")
try:
    import pip  # noqa: F401
except ImportError:
    pass
else:
    failures.append("pip must not be importable")

# Every native module and every copied shared library loads. A library missing
# from RUNTIME_PACKAGES shows up here as "cannot open shared object file".
native = sorted(pathlib.Path("/usr/local/lib/python3.14/lib-dynload").glob("*.so"))
native += sorted(pathlib.Path("/usr/lib").glob("*-linux-gnu/libmariadb3/plugin/*.so"))
check(len(native) > 50, f"expected the lib-dynload modules, found {len(native)} files")
for path in native:
    try:
        ctypes.CDLL(str(path))
    except OSError as error:
        failures.append(f"cannot load {path}: {error}")

# The standard library's native pieces work end to end.
import bz2  # noqa: E402
import datetime  # noqa: E402
import hashlib  # noqa: E402
import lzma  # noqa: E402
import sqlite3  # noqa: E402
import ssl  # noqa: E402
import uuid  # noqa: E402
import zlib  # noqa: E402
import zoneinfo  # noqa: E402
from compression import zstd  # noqa: E402

data = b"platform-images" * 64
for name, module in (("bz2", bz2), ("lzma", lzma), ("zlib", zlib), ("zstd", zstd)):
    check(module.decompress(module.compress(data)) == data, f"{name} round trip failed")
check(hashlib.sha256(data).hexdigest() != "", "hashlib failed")
check(sqlite3.connect(":memory:").execute("select 1").fetchone() == (1,), "sqlite3 failed")
check(uuid.uuid4().version == 4, "uuid failed")
check(
    ssl.create_default_context().cert_store_stats()["x509_ca"] > 0,
    "no CA certificates loaded",
)
ist_offset = datetime.datetime(2026, 1, 1, tzinfo=zoneinfo.ZoneInfo("Asia/Kolkata")).utcoffset()
check(ist_offset == datetime.timedelta(hours=5, minutes=30), f"time zone data wrong: {ist_offset}")

# The standard library is precompiled with the final /usr/local paths. Without
# the .pyc files every process recompiles each stdlib module on start, because
# the non-root user cannot write the caches.
import importlib.util  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import shelve  # noqa: E402
import tempfile  # noqa: E402

for module in (json, logging, shelve, ssl, zoneinfo):
    cached = importlib.util.cache_from_source(module.__file__ or "")
    check(os.path.exists(cached), f"no precompiled bytecode for {module.__name__}: {cached}")
check(
    logging.__spec__.loader.get_code("logging").co_filename.startswith("/usr/local/"),
    "bytecode records the staging path instead of /usr/local",
)

# shelve works through the pure-Python dbm package (dbm.sqlite3), so Celery
# beat's default PersistentScheduler can open its schedule file.
with tempfile.TemporaryDirectory() as scratch:
    with shelve.open(os.path.join(scratch, "schedule")) as db:
        db["key"] = {"value": 1}
    with shelve.open(os.path.join(scratch, "schedule")) as db:
        check(db.get("key") == {"value": 1}, "shelve round trip failed")

# MySQL client library, as mysqlclient (MySQLdb) loads it, plus the plugin
# MySQL 8's default authentication needs.
libmariadb = ctypes.CDLL("libmariadb.so.3")
libmariadb.mysql_get_client_info.restype = ctypes.c_char_p
client_version = libmariadb.mysql_get_client_info().decode()
check(client_version.startswith("3."), f"unexpected MariaDB client version {client_version}")
plugins = {path.name for path in native if "plugin" in path.parts}
check("caching_sha2_password.so" in plugins, f"caching_sha2_password plugin missing: {plugins}")

if failures:
    print("python314-distroless smoke test FAILED:", file=sys.stderr)
    for failure in failures:
        print(f"  - {failure}", file=sys.stderr)
    sys.exit(1)

print(
    f"python314-distroless smoke test passed: Python {sys.version.split()[0]}, "
    f"uid {os.getuid()}, {len(native)} native files loaded, "
    f"{ssl.OPENSSL_VERSION}, MariaDB client {client_version}"
)
