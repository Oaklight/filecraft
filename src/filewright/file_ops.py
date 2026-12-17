"""Atomic file operations toolkit for LLM agents."""

import contextlib
import difflib
import hashlib
import os
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Literal, TypedDict

# Guards/path-resolve are optional (not yet committed in all branches); fall back to no-op
try:
    from filewright.guards import assertNotProtected  # type: ignore[import-not-found]
except ImportError:
    def assertNotProtected(_p: str, **_kw: object) -> None:  # type: ignore[no-redef]
        return

try:
    from filewright.path_resolve import resolveDeepestExistingAncestor  # type: ignore[import-not-found]
except ImportError:
    import os as _os2
    def resolveDeepestExistingAncestor(p: str) -> str:  # type: ignore[no-redef]
        return _os2.path.abspath(p)

try:
    from toolregistry import (
        ToolTag,
        tool_metadata,  # type: ignore[attr-defined]
    )
except ImportError:  # standalone without toolregistry
    from enum import Enum

    class _Tag(str, Enum):
        FILE_SYSTEM = "file_system"
        DESTRUCTIVE = "destructive"
        READ_ONLY = "read_only"
        NETWORK = "network"
        PRIVILEGED = "privileged"

    ToolTag = _Tag  # type: ignore[assignment]

    def tool_metadata(*_a, **_kw):  # type: ignore[no-redef]
        def _decorator(fn):
            return fn

        return _decorator


# Device files that would hang or produce infinite output.
# Checked by path string only — no I/O — so safe devices like /dev/null stay allowed.
_BLOCKED_DEVICE_PATHS: frozenset[str] = frozenset(
    {
        "/dev/zero",
        "/dev/random",
        "/dev/urandom",
        "/dev/full",
        "/dev/stdin",
        "/dev/tty",
        "/dev/console",
        "/dev/stdout",
        "/dev/stderr",
        "/dev/fd/0",
        "/dev/fd/1",
        "/dev/fd/2",
    }
)

_BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".zip",
        ".tar",
        ".gz",
        ".tgz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".o",
        ".a",
        ".pyc",
        ".pyo",
        ".class",
        ".jar",
        ".war",
        ".ear",
        ".bin",
        ".dat",
        ".db",
        ".sqlite",
        ".sqlite3",
        ".mp3",
        ".mp4",
        ".avi",
        ".mov",
        ".mkv",
        ".flv",
        ".wav",
        ".ogg",
        ".ico",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
    }
)

# Allowlist: FileOps/FileReader own handlers for these extensions.
_BINARY_ALLOWLIST_EXTS: frozenset[str] = frozenset(
    {
        ".pdf",
        ".ipynb",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".svgz",
    }
)


class ReadResult(TypedDict, total=False):
    """Result of ``FileOps.read``."""

    digest: str
    is_symlink: bool
    real_path: str
    content: str


class EditResult(TypedDict, total=False):
    """Result of ``FileOps.edit``."""

    diff: str
    digest: str


class WriteResult(TypedDict, total=False):
    """Result of ``FileOps.write``."""

    digest: str


class FileOps:
    """Core file operations with read/edit/write safety semantics."""

    # ======================
    #  Internal Helpers
    # ======================

    @staticmethod
    def _detect_encoding(raw: bytes) -> tuple[str, bytes]:
        """Detect file encoding from BOM bytes.

        Empty files default to ``utf-8`` (not ``ascii``) so writing emoji/CJK
        into a newly created empty file does not corrupt.
        """
        if raw.startswith(b"\xef\xbb\xbf"):
            return ("utf-8-sig", b"")
        if raw.startswith(b"\xff\xfe"):
            return ("utf-16-le", b"\xff\xfe")
        if raw.startswith(b"\xfe\xff"):
            return ("utf-16-be", b"\xfe\xff")
        return ("utf-8", b"")

    @staticmethod
    def _detect_line_ending(text: str) -> str:
        """Detect dominant line ending in text."""
        crlf_count = text.count("\r\n")
        lf_count = text.count("\n") - crlf_count
        return "\r\n" if crlf_count > lf_count else "\n"

    @staticmethod
    def _real_path(path: str) -> str:
        """Return absolute real path."""
        return os.path.realpath(os.path.abspath(path))

    @staticmethod
    def _digest(raw: bytes) -> str:
        """Return SHA-256 digest for file content."""
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _digest_file(path: str, buf_size: int = 65536) -> str:
        """Return SHA-256 digest by streaming the file without loading it all into memory."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(buf_size):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def _read_raw(path: str) -> bytes:
        """Read file as bytes."""
        with open(path, "rb") as f:
            return f.read()

    @staticmethod
    def _decode(raw: bytes) -> tuple[str, str, bytes]:
        """Decode raw bytes preserving encoding metadata."""
        encoding, bom = FileOps._detect_encoding(raw)
        text = raw[len(bom) :].decode(encoding) if bom else raw.decode(encoding)
        return text, encoding, bom

    @staticmethod
    def _is_blocked_device(path: str) -> bool:
        """Return True if *path* is a known blocking/infinite device file."""
        return path in _BLOCKED_DEVICE_PATHS or (
            path.startswith("/proc/") and path.endswith(("/fd/0", "/fd/1", "/fd/2"))
        )

    @staticmethod
    def _is_binary_path(path: str) -> bool:
        """Return True if extension looks binary and is not in the allowlist."""
        ext = Path(path).suffix.lower()
        if not ext:
            return False
        if ext in _BINARY_ALLOWLIST_EXTS:
            return False
        return ext in _BINARY_EXTENSIONS

    @staticmethod
    def _safe_resolve(path: str) -> tuple[str, bool, bool]:
        """Resolve path safely, handling UNC/FIFO/device edge cases.

        Returns ``(resolved_path, is_symlink, is_canonical)``.
        - UNC paths (``//`` / ``\\\\``) short-circuit before any I/O.
        - FIFOs / sockets / char/block devices short-circuit.
        - Otherwise ``lstat`` then ``realpath``; on failure returns original.
        """
        if path.startswith("//") or path.startswith("\\\\"):
            return (path, False, False)
        try:
            st = os.lstat(path)
            mode = st.st_mode
            if (
                stat.S_ISFIFO(mode)
                or stat.S_ISSOCK(mode)
                or stat.S_ISCHR(mode)
                or stat.S_ISBLK(mode)
            ):
                return (path, False, False)
            resolved = os.path.realpath(path)
            return (resolved, resolved != path, True)
        except OSError:
            return (path, False, False)

    @staticmethod
    def _read_with_metadata(path: str) -> dict:
        """Single-I/O read returning encoding/BOM/line-ending/content/raw.

        Single-I/O read: one ``read`` yields all
        derived fields. Empty files map to ``utf-8`` (empty->utf8 fallback).
        """
        raw = FileOps._read_raw(path)
        if len(raw) == 0:
            return {
                "raw": raw,
                "text": "",
                "content": "",
                "encoding": "utf-8",
                "bom": b"",
                "line_ending": "\n",
                "is_symlink": os.path.islink(path),
                "real_path": FileOps._real_path(path),
            }
        text, encoding, bom = FileOps._decode(raw)
        line_ending = FileOps._detect_line_ending(text)
        content = text.replace("\r\n", "\n")
        return {
            "raw": raw,
            "text": text,
            "content": content,
            "encoding": encoding,
            "bom": bom,
            "line_ending": line_ending,
            "is_symlink": os.path.islink(path),
            "real_path": FileOps._real_path(path),
        }

    @staticmethod
    def _assert_not_symlink(path: str) -> None:
        """Reject writes through symlinks (leaf + parent components)."""
        # Leaf check: reject if the path itself is a symlink.
        if os.path.islink(path):
            raise ValueError(
                f"Refusing to write through symlink: {path}. "
                "Resolve the symlink and pass the real target path explicitly."
            )
        # Parent-directory check: walk up to catch a/b/c where ``a`` is a symlink.
        # Only checks components that actually exist on disk; nonexistent parents
        # (new file in new dir) are skipped — they will be mkdir'd by the caller
        # or fail naturally on write.
        parent = os.path.dirname(os.path.abspath(path))
        cur = parent
        while True:
            if os.path.exists(cur) and os.path.islink(cur):
                raise ValueError(
                    f"Refusing to write through symlinked parent: {cur} "
                    f"(from {path}). Resolve the symlink and pass the real target path."
                )
            nxt = os.path.dirname(cur)
            if nxt == cur:
                break
            # Stop once we leave the parent chain — no need to walk to "/"
            # if parent itself is shallow.
            if len(cur) < len(parent) and cur == os.path.dirname(parent):
                # already checked all ancestors of parent; can stop at filesystem root below
                pass
            cur = nxt
            if cur == os.path.dirname(cur):
                # reached filesystem root
                if os.path.islink(cur):
                    raise ValueError(
                        f"Refusing to write through symlink: {cur}. "
                        "Resolve the symlink and pass the real target path explicitly."
                    )
                break

    @staticmethod
    def _assert_digest(path: str, digest: str | None, raw: bytes) -> None:
        """Require and verify digest for existing file modifications."""
        if digest is None:
            raise ValueError(
                f"digest is required for existing file: {path}. "
                "Call read(path) first and pass the returned digest."
            )
        if digest != FileOps._digest(raw):
            raise ValueError("File changed since digest was issued; read it again")

    @staticmethod
    def _atomic_write(path: str, data: bytes) -> None:
        """Write *data* to *path* atomically, cross-platform.

        - Temp file is created in the same directory as *path* (same filesystem → atomic rename).
        - Name is randomised (pid + uuid) to avoid TOCTOU / predictable-name attacks.
        - Original permission bits are preserved when the target already exists.
        - Falls back to a direct (non-atomic) write if the atomic path fails
          (e.g. cross-device rename on some mounts).
        - Works on Linux, macOS, and Windows (``os.replace`` overwrites atomically on all three;
          ``chmod`` is best-effort on Windows where it only affects the read-only flag).
        """
        abs_path = os.path.abspath(path)
        parent = os.path.dirname(abs_path) or "."

        # Preserve permission bits if target exists (best-effort on Windows).
        orig_mode: int | None = None
        target_existed = os.path.exists(abs_path)
        if target_existed:
            with contextlib.suppress(OSError):
                orig_mode = stat.S_IMODE(os.stat(abs_path).st_mode)

        # Ensure parent directory exists.
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)

        tmp_path: str | None = None
        try:
            # Use a randomised name in the same directory.  ``delete=False`` so
            # we control the lifecycle; ``os.replace`` needs the file closed
            # first on Windows.
            fd, tmp_path = tempfile.mkstemp(
                prefix=f".{Path(abs_path).name}.tmp.{os.getpid()}.",
                suffix=f".{uuid.uuid4().hex[:8]}",
                dir=parent,
            )
            try:
                if orig_mode is not None:
                    with contextlib.suppress(AttributeError, OSError, PermissionError):
                        os.fchmod(fd, orig_mode)  # noqa: SIM105 — suppress is clearer but this branch needs explicit comment
                os.write(fd, data)
                with contextlib.suppress(OSError):
                    os.fsync(fd)
            finally:
                os.close(fd)

            # Apply chmod after close for platforms where fchmod was unavailable.
            if orig_mode is not None:
                with contextlib.suppress(OSError):
                    os.chmod(tmp_path, orig_mode)

            # Atomic replace — overwrites on POSIX and Windows alike.
            os.replace(tmp_path, abs_path)
            tmp_path = None  # successfully moved; don't unlink

        except OSError:
            # Clean up temp file if we created one.
            if tmp_path is not None:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)
            # Fallback: direct write (non-atomic but best we can do).
            try:
                with open(abs_path, "wb") as f:
                    f.write(data)
                    try:
                        f.flush()
                        os.fsync(f.fileno())
                    except OSError:
                        pass
                if orig_mode is not None:
                    with contextlib.suppress(OSError):
                        os.chmod(abs_path, orig_mode)
            except OSError:
                raise

        finally:
            if tmp_path is not None:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)

    # ======================
    #  Public Tools
    # ======================

    @staticmethod
    @tool_metadata(
        tags={ToolTag.DESTRUCTIVE, ToolTag.FILE_SYSTEM},
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
        title="Read File",
        extra={
            "output_schema": {
                "type": "object",
                "properties": {
                    "digest": {"type": "string"},
                    "is_symlink": {"type": "boolean"},
                    "real_path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "additionalProperties": True,
            }
        },
    )
    def read(
        path: str,
        digest_only: bool = False,
        offset: int | None = None,
        limit: int | None = None,
    ) -> ReadResult:
        """Read text file content and return a digest for safe edits/writes.

        Symlinks are allowed for reading. Writes through symlinks are rejected,
        so callers should pass ``real_path`` to ``edit`` or ``write`` when
        ``is_symlink`` is true.

        Args:
            path: File path to read.
            digest_only: If True, return only metadata (digest, is_symlink,
                real_path) without file content. Useful when the caller only
                needs the digest for a subsequent edit or write.
            offset: 1-indexed start line for in-range reads (agent-friendly pagination).
                When set, ``content`` contains only the requested slice; ``digest``
                and ``real_path`` still reflect the full file.
            limit: Max lines to return when ``offset`` is set.

        Returns:
            Dict with ``digest``, ``is_symlink``, ``real_path``, and
            (unless ``digest_only``) ``content``.
        """
        # Guards: blocked devices (no I/O) and binary extensions (allowlist bypass).
        if FileOps._is_blocked_device(path):
            raise ValueError(
                f"Refusing to read blocked device file: {path}. "
                "This device would block or produce infinite output."
            )
        # For FileOps.read (raw content path), only warn via binary check when
        # the caller hasn't explicitly asked for a binary-capable reader.
        # Keep behaviour non-breaking: raise only if extension is binary.
        if FileOps._is_binary_path(path):
            ext = Path(path).suffix.lower()
            raise ValueError(
                f"Refusing to read binary file: {path} ({ext}). "
                "Use FileReader.read_image / read_pdf / read_notebook for those formats."
            )
        # Keys ordered so metadata serializes before content — if MCP
        # transport truncates large responses, digest/symlink info survives.
        if digest_only:
            return ReadResult(
                digest=FileOps._digest_file(path),
                is_symlink=os.path.islink(path),
                real_path=FileOps._real_path(path),
            )
        raw = FileOps._read_raw(path)
        # Use single-I/O helper so empty file -> utf-8 and line endings are consistent.
        if len(raw) == 0:
            text = ""
        else:
            text, _encoding, _bom = FileOps._decode(raw)
        # In-range slicing (agent-friendly): offset/limit operate on lines.
        if offset is not None:
            if offset < 1:
                raise ValueError("offset must be >= 1")
            all_lines = text.splitlines()
            start = offset - 1
            if limit is not None:
                end = min(start + limit, len(all_lines))
            else:
                end = len(all_lines)
            text = "\n".join(all_lines[start:end])
        return ReadResult(
            digest=FileOps._digest(raw),
            is_symlink=os.path.islink(path),
            real_path=FileOps._real_path(path),
            content=text,
        )

    @staticmethod
    @tool_metadata(
        tags={ToolTag.DESTRUCTIVE, ToolTag.FILE_SYSTEM},
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=False,
        title="Edit File",
        extra={
            "output_schema": {
                "type": "object",
                "properties": {
                    "diff": {"type": "string"},
                    "digest": {"type": "string"},
                },
                "additionalProperties": True,
            }
        },
    )
    def edit(
        path: str,
        old_string: str,
        new_string: str,
        digest: str,
        replace_all: bool = False,
        start_line: int | None = None,
    ) -> EditResult:
        """Replace exact string in file.

        Args:
            path: Absolute path to file.
            old_string: Exact text to find. Must not be empty.
            new_string: Replacement text (must differ from old_string).
            digest: SHA-256 digest returned by ``read(path)``.
            replace_all: Replace all occurrences instead of just one.
            start_line: Optional 1-based line number hint for disambiguation.

        Returns:
            Dict with ``diff`` and updated ``digest``.
        """
        if not old_string:
            raise ValueError("old_string must not be empty")
        if old_string == new_string:
            raise ValueError("old_string and new_string are identical")
        FileOps._assert_not_symlink(path)
        # Protected-root + nonexistent-target hardening (no-op if guards not available)
        try:
            assertNotProtected(path if __import__('os').path.exists(path) else resolveDeepestExistingAncestor(path))
        except PermissionError:
            raise
        except Exception:
            pass

        raw = FileOps._read_raw(path)
        FileOps._assert_digest(path, digest, raw)

        # Single-I/O path: decode + line-ending in one place; empty file -> utf-8.
        if len(raw) == 0:
            text, encoding, bom, line_ending, content = "", "utf-8", b"", "\n", ""
        else:
            text, encoding, bom = FileOps._decode(raw)
            line_ending = FileOps._detect_line_ending(text)
            content = text.replace("\r\n", "\n")
        old_str = old_string.replace("\r\n", "\n")
        new_str = new_string.replace("\r\n", "\n")

        positions: list[int] = []
        start = 0
        while True:
            idx = content.find(old_str, start)
            if idx == -1:
                break
            positions.append(idx)
            start = idx + len(old_str)

        n = len(positions)
        if n == 0:
            raise ValueError("old_string not found in file")

        if n == 1:
            pos = positions[0]
            new_content = content[:pos] + new_str + content[pos + len(old_str) :]
        elif replace_all:
            new_content = content.replace(old_str, new_str)
        elif start_line is not None:

            def _pos_to_line(pos: int) -> int:
                return content[:pos].count("\n") + 1

            match_lines = [(pos, _pos_to_line(pos)) for pos in positions]
            closest = min(match_lines, key=lambda x: abs(x[1] - start_line))
            pos = closest[0]
            new_content = content[:pos] + new_str + content[pos + len(old_str) :]
        else:
            raise ValueError(
                f"old_string found {n} times in file. Use replace_all=True to "
                f"replace all occurrences, or provide start_line to disambiguate."
            )

        diff_output = "\n".join(
            difflib.unified_diff(
                content.splitlines(), new_content.splitlines(), lineterm=""
            )
        )

        if line_ending == "\r\n":
            new_content = new_content.replace("\n", "\r\n")

        encoded = bom + new_content.encode(encoding)
        FileOps._atomic_write(path, encoded)

        return EditResult(diff=diff_output, digest=FileOps._digest(encoded))

    @staticmethod
    @tool_metadata(
        tags={ToolTag.DESTRUCTIVE, ToolTag.FILE_SYSTEM},
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
        title="Write File",
        extra={
            "output_schema": {
                "type": "object",
                "properties": {"digest": {"type": "string"}},
                "additionalProperties": True,
            }
        },
    )
    def write(
        path: str,
        content: str,
        digest: str | None = None,
        mode: Literal["overwrite", "append"] = "overwrite",
    ) -> WriteResult:
        """Write content to a file.

        Existing files require a digest from ``read(path)``.  New files can be
        created without a digest.  ``mode=\"append\"`` appends content without
        requiring the caller to provide the full original file content.

        Args:
            path: Destination file path.
            content: Content to write or append.
            digest: Required when the file already exists.
            mode: ``\"overwrite\"`` or ``\"append\"``.

        Returns:
            Dict with updated ``digest``.
        """
        if mode not in {"overwrite", "append"}:
            raise ValueError('mode must be "overwrite" or "append"')
        FileOps._assert_not_symlink(path)
        try:
            assertNotProtected(path if os.path.exists(path) else resolveDeepestExistingAncestor(path))
        except PermissionError:
            raise
        except Exception:
            pass

        existing = b""
        if os.path.exists(path):
            existing = FileOps._read_raw(path)
            FileOps._assert_digest(path, digest, existing)

        if mode == "append" and existing:
            existing_text, encoding, bom = FileOps._decode(existing)
            raw = bom + (existing_text + content).encode(encoding)
        elif existing:
            # Overwrite existing file: preserve original encoding instead of
            # silently converting to utf-8 (e.g. utf-16 files would corrupt).
            # Normalise CRLF the same way ``edit`` does.
            _existing_text, encoding, bom = FileOps._decode(existing)
            # Detect dominant line ending of the existing file to preserve it.
            line_ending = FileOps._detect_line_ending(_existing_text)
            normalised = content.replace("\r\n", "\n")
            if line_ending == "\r\n":
                normalised = normalised.replace("\n", "\r\n")
            raw = bom + normalised.encode(encoding)
        else:
            raw = content.encode("utf-8")

        FileOps._atomic_write(path, raw)

        return WriteResult(digest=FileOps._digest(raw))

    # ======================
    #  Internal Utilities
    # ======================

    @staticmethod
    def _make_diff(ours: str, theirs: str) -> str:
        """Generate unified diff text between two strings."""
        return "\n".join(
            difflib.unified_diff(ours.splitlines(), theirs.splitlines(), lineterm="")
        )

    @staticmethod
    def _make_git_conflict(ours: str, theirs: str) -> str:
        """Generate git merge conflict marker text between two strings."""
        return f"<<<<<<< HEAD\n{ours}\n=======\n{theirs}\n>>>>>>> incoming\n"
