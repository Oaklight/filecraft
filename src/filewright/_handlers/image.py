"""Image handler — thin re-export."""

from __future__ import annotations

try:
    from filewright.file_reader import (
        FileReader as ImageHandler,  # type: ignore[import-not-found]
    )
except ImportError:
    ImageHandler = None  # type: ignore[assignment]
