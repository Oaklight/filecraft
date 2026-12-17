"""Shim: re-export from FileOps front-end (FileOps.stat/read_chunk/write_chunk/copy/move/delete)."""

from filewright.file_ops import FileOps as _FOps  # noqa: F401

ChunkedOps = _FOps  # type: ignore[assignment]
file_sha256 = _FOps._file_sha256  # type: ignore[attr-defined]
chunk_sha256 = _FOps._chunk_sha256  # type: ignore[attr-defined]
stat = _FOps.stat  # type: ignore[attr-defined]
read_chunk = _FOps.read_chunk  # type: ignore[attr-defined]
write_chunk = _FOps.write_chunk  # type: ignore[attr-defined]
copy = _FOps.copy  # type: ignore[attr-defined]
move = _FOps.move  # type: ignore[attr-defined]
delete = _FOps.delete  # type: ignore[attr-defined]

__all__ = ["ChunkedOps", "file_sha256", "chunk_sha256", "stat", "read_chunk", "write_chunk", "copy", "move", "delete"]
