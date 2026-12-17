"""Binary file handler — delegates to FileOps chunked methods."""

from __future__ import annotations

from filewright.file_ops import FileOps

# Re-export binary helpers for handler dispatch
read_chunk = FileOps.read_chunk  # type: ignore[attr-defined]
write_chunk = FileOps.write_chunk  # type: ignore[attr-defined]
file_sha256 = FileOps._file_sha256  # type: ignore[attr-defined]
chunk_sha256 = FileOps._chunk_sha256  # type: ignore[attr-defined]

__all__ = ["read_chunk", "write_chunk", "file_sha256", "chunk_sha256"]
