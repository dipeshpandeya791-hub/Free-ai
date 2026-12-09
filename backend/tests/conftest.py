"""Shared test setup.

Pure-logic tests must run even where optional network libraries are not installed,
so a stub is registered only when the real package is missing. In CI the real
packages from requirements.txt are installed and no stub is used.
"""
import os
import sys
import types
from pathlib import Path

os.environ.setdefault("FREEAI_ENV", "development")
os.environ.setdefault("FREEAI_SECRET_KEY", "test-secret-key-test-secret-key-1234")
os.environ.setdefault("FREEAI_DATA_DIR", str(Path(__file__).parent / ".tmp_data"))

try:
    import httpx  # noqa: F401
except ImportError:  # pragma: no cover
    stub = types.ModuleType("httpx")
    class HTTPError(Exception): ...
    class AsyncClient:  # never used by the pure-logic tests
        def __init__(self, *a, **k): raise RuntimeError("httpx stub")
    stub.HTTPError, stub.AsyncClient, stub.Response = HTTPError, AsyncClient, object
    sys.modules["httpx"] = stub
