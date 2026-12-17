"""PDF handler — thin re-export."""

from __future__ import annotations

try:
    from filewright.file_reader import (
        FileReader as PdfHandler,  # type: ignore[import-not-found]
    )
except ImportError:
    PdfHandler = None  # type: ignore[assignment]
