"""Notebook handler — thin re-export."""

from __future__ import annotations

try:
    from filewright.file_reader import (
        FileReader as NotebookHandler,  # type: ignore[import-not-found]
    )
except ImportError:
    NotebookHandler = None  # type: ignore[assignment]
