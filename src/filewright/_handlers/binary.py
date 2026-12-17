"""Binary file handler — delegates to chunked ops."""
from __future__ import annotations

try:
    from filewright.chunked import ChunkedOps as BinaryHandler  # type: ignore[import-not-found]
except ImportError:
    BinaryHandler = None  # type: ignore[assignment]
