"""Chunked binary transfer — byte-range read/write with sha256 verification.

Zero external dependencies (stdlib only: base64, hashlib, shutil, os, pathlib).
All public methods validate kwargs via a per-action allowlist; extras are rejected.
"""
from __future__ import annotations

import base64
import hashlib
import os
import shutil
from pathlib import Path
from typing import Any

try:
    from filewright.guards import assertNotProtected  # type: ignore[import-not-found]
except ImportError:
    def assertNotProtected(_p: str, **_kw: object) -> None:  # type: ignore[no-redef]
        return
try:
    from filewright._path.policy import enforcePolicy  # type: ignore[import-not-found]
except ImportError:
    def enforcePolicy(path, **kw):  # type: ignore[no-redef]
        return
try:
    from filewright.path_resolve import resolveDeepestExistingAncestor  # type: ignore[import-not-found]
except ImportError:
    def resolveDeepestExistingAncestor(p: str) -> str:  # type: ignore[no-redef]
        import os as _os3
        return _os3.path.abspath(p)

try:
    from toolregistry import ToolTag, tool_metadata  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover - standalone
    from enum import Enum

    class _Tag(str, Enum):
        FILE_SYSTEM = "file_system"
        DESTRUCTIVE = "destructive"
        READ_ONLY = "read_only"
        NETWORK = "network"
        PRIVILEGED = "privileged"

    ToolTag = _Tag  # type: ignore[assignment]

    def tool_metadata(*_a, **_kw):  # type: ignore[no-redef]
        def _dec(fn):
            return fn

        return _dec

# Per-action allowlist: only these kwargs are accepted.
_ALLOWLISTS: dict[str, frozenset[str]] = {
    "stat": frozenset({"path"}),
    "read_chunk": frozenset({"path", "offset", "length"}),
    "write_chunk": frozenset({"path", "offset", "data_b64", "sha256"}),
    "copy": frozenset({"src", "dst", "overwrite"}),
    "move": frozenset({"src", "dst", "overwrite"}),
    "delete": frozenset({"path", "recursive"}),
    "file_sha256": frozenset({"path"}),
}


def _check_kwargs(action: str, kwargs: dict[str, Any]) -> None:
    allowed = _ALLOWLISTS[action]
    extra = set(kwargs) - allowed
    if extra:
        raise ValueError(f"{action}: unexpected arguments: {sorted(extra)}")


def file_sha256(path: str | os.PathLike[str]) -> str:
    """Return hex sha256 of the whole file at *path*."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def chunk_sha256(data: bytes) -> str:
    """Return hex sha256 of *data* bytes."""
    return hashlib.sha256(data).hexdigest()


class ChunkedOps:
    """Chunked binary transfer ops with offset/length, sha256, and allowlist checks."""

    @staticmethod
    @tool_metadata(tags={ToolTag.FILE_SYSTEM, ToolTag.READ_ONLY}, defer=True)  # type: ignore[misc]
    def stat(path: str, **kwargs: Any) -> dict[str, Any]:
        """Return size/mtime/sha256 for *path*.

        Args:
            path: File path.
        """
        _check_kwargs("stat", {"path": path, **kwargs})
        p = Path(path)
        st = p.stat()
        return {
            "path": str(p),
            "size": st.st_size,
            "mtime": st.st_mtime,
            "sha256": file_sha256(p),
            "is_file": p.is_file(),
            "is_dir": p.is_dir(),
        }

    @staticmethod
    @tool_metadata(tags={ToolTag.FILE_SYSTEM, ToolTag.READ_ONLY}, defer=True)  # type: ignore[misc]
    def read_chunk(path: str, offset: int, length: int, **kwargs: Any) -> dict[str, Any]:
        """Read *length* bytes from *path* at *offset*; return base64 + sha256.

        Args:
            path: File path.
            offset: Byte offset (>=0).
            length: Bytes to read (>0).
        """
        _check_kwargs("read_chunk", {"path": path, "offset": offset, "length": length, **kwargs})
        if offset < 0 or length <= 0:
            raise ValueError("offset must be >=0 and length must be >0")
        p = Path(path)
        size = p.stat().st_size
        if offset > size:
            raise ValueError(f"offset {offset} beyond file size {size}")
        # Clamp length to EOF
        length = min(length, size - offset)
        with open(p, "rb") as f:
            f.seek(offset)
            data = f.read(length)
        b64 = base64.b64encode(data).decode("ascii")
        return {
            "path": str(p),
            "offset": offset,
            "length": len(data),
            "data_b64": b64,
            "sha256": chunk_sha256(data),
        }

    @staticmethod
    @tool_metadata(tags={ToolTag.FILE_SYSTEM, ToolTag.DESTRUCTIVE}, defer=True)  # type: ignore[misc]
    def write_chunk(
        path: str, offset: int, data_b64: str, sha256: str | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        """Write base64-decoded bytes at *offset* in *path*.

        Creates the file if missing. Validates per-chunk sha256 when provided.

        Args:
            path: File path.
            offset: Byte offset (>=0).
            data_b64: Base64-encoded bytes to write.
            sha256: Optional expected hex sha256 of the decoded bytes.
        """
        kw: dict[str, Any] = {"path": path, "offset": offset, "data_b64": data_b64}
        if sha256 is not None:
            kw["sha256"] = sha256
        kw.update(kwargs)
        enforcePolicy(path, operation="write")
        _check_kwargs("write_chunk", kw)
        try:
            assertNotProtected(path if os.path.exists(path) else resolveDeepestExistingAncestor(path))
        except PermissionError:
            raise
        except Exception:
            pass
        if offset < 0:
            raise ValueError("offset must be >=0")
        data = base64.b64decode(data_b64, validate=True)
        if sha256 is not None and chunk_sha256(data) != sha256.lower():
            raise ValueError(f"chunk sha256 mismatch: expected {sha256}")
        p = Path(path)
        if p.parent and str(p.parent) != ".":
            p.parent.mkdir(parents=True, exist_ok=True)
        # Grow / overwrite at offset
        if p.exists():
            with open(p, "r+b") as f:
                f.seek(offset)
                f.write(data)
        else:
            if offset != 0:
                # Sparse prefix: write zeros then data
                with open(p, "wb") as f:
                    if offset > 0:
                        f.write(b"\x00" * offset)
                    f.write(data)
            else:
                p.write_bytes(data)
        return {"path": str(p), "offset": offset, "written": len(data), "sha256": chunk_sha256(data)}

    @staticmethod
    @tool_metadata(tags={ToolTag.FILE_SYSTEM, ToolTag.DESTRUCTIVE}, defer=True)  # type: ignore[misc]
    def copy(src: str, dst: str, overwrite: bool = False, **kwargs: Any) -> dict[str, Any]:
        """Copy file *src* to *dst*.

        Args:
            src: Source path.
            dst: Destination path.
            overwrite: Allow overwriting *dst* when True.
        """
        enforcePolicy(dst, operation="copy")
        enforcePolicy(src, operation="read")
        _check_kwargs("copy", {"src": src, "dst": dst, "overwrite": overwrite, **kwargs})
        try:
            assertNotProtected(dst if os.path.exists(dst) else resolveDeepestExistingAncestor(dst))
        except PermissionError:
            raise
        except Exception:
            pass
        s, d = Path(src), Path(dst)
        if not s.exists():
            raise FileNotFoundError(str(s))
        if d.exists() and not overwrite:
            raise FileExistsError(f"destination exists: {d} (pass overwrite=True)")
        if d.parent and str(d.parent) != ".":
            d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, d)
        return {"src": str(s), "dst": str(d), "size": d.stat().st_size, "sha256": file_sha256(d)}

    @staticmethod
    @tool_metadata(tags={ToolTag.FILE_SYSTEM, ToolTag.DESTRUCTIVE}, defer=True)  # type: ignore[misc]
    def move(src: str, dst: str, overwrite: bool = False, **kwargs: Any) -> dict[str, Any]:
        """Move *src* to *dst*.

        Args:
            src: Source path.
            dst: Destination path.
            overwrite: Allow overwriting *dst* when True.
        """
        enforcePolicy(dst, operation="move")
        enforcePolicy(src, operation="read")
        _check_kwargs("move", {"src": src, "dst": dst, "overwrite": overwrite, **kwargs})
        try:
            assertNotProtected(dst if os.path.exists(dst) else resolveDeepestExistingAncestor(dst))
        except PermissionError:
            raise
        except Exception:
            pass
        s, d = Path(src), Path(dst)
        if not s.exists():
            raise FileNotFoundError(str(s))
        if d.exists() and not overwrite:
            raise FileExistsError(f"destination exists: {d} (pass overwrite=True)")
        if d.parent and str(d.parent) != ".":
            d.parent.mkdir(parents=True, exist_ok=True)
        if d.exists() and overwrite:
            if d.is_dir() and not s.is_dir():
                raise IsADirectoryError(str(d))
            if d.is_dir():
                shutil.rmtree(d)
            else:
                d.unlink()
        shutil.move(str(s), str(d))
        return {"src": str(s), "dst": str(d)}

    @staticmethod
    @tool_metadata(tags={ToolTag.FILE_SYSTEM, ToolTag.DESTRUCTIVE}, defer=True)  # type: ignore[misc]
    def delete(path: str, recursive: bool = False, **kwargs: Any) -> dict[str, Any]:
        """Delete *path* (file or directory).

        Args:
            path: Path to delete.
            recursive: Allow deleting non-empty directories.
        """
        enforcePolicy(path, operation="delete")
        _check_kwargs("delete", {"path": path, "recursive": recursive, **kwargs})
        try:
            assertNotProtected(path)
        except PermissionError:
            raise
        except Exception:
            pass
        p = Path(path)
        if not p.exists() and not p.is_symlink():
            raise FileNotFoundError(str(p))
        if p.is_dir() and not p.is_symlink():
            if recursive:
                shutil.rmtree(p)
            else:
                p.rmdir()  # raises OSError if non-empty
        else:
            p.unlink()
        return {"path": str(p), "deleted": True}


# Module-level aliases for non-class usage.
stat = ChunkedOps.stat  # type: ignore[assignment]
read_chunk = ChunkedOps.read_chunk  # type: ignore[assignment]
write_chunk = ChunkedOps.write_chunk  # type: ignore[assignment]
copy = ChunkedOps.copy  # type: ignore[assignment]
move = ChunkedOps.move  # type: ignore[assignment]
delete = ChunkedOps.delete  # type: ignore[assignment]

__all__ = ["ChunkedOps", "file_sha256", "chunk_sha256"]
