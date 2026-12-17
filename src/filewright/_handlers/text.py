"""Text file handler — extracts text-specific helpers from file_reader."""

from __future__ import annotations

from filewright.file_ops import FileOps

# Re-export text helpers for handler dispatch
detect_encoding = FileOps._detect_encoding  # type: ignore[attr-defined]
detect_line_ending = FileOps._detect_line_ending  # type: ignore[attr-defined]
decode = FileOps._decode  # type: ignore[attr-defined]
read_with_metadata = FileOps._read_with_metadata  # type: ignore[attr-defined]

__all__ = ["detect_encoding", "detect_line_ending", "decode", "read_with_metadata"]
