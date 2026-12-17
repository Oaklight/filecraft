"""Multi-file Add/Update/Delete/Move patch with EOL preservation and capped diff.

Zero-dependency core; optional ToolTag via _metadata fallback.
"""

from __future__ import annotations

import difflib
import os
from typing import Any, TypedDict

from filewright._metadata import ToolTag, tool_metadata
from filewright.file_ops import FileOps

try:
    from filewright.guards import assertNotProtected
except ImportError:  # pragma: no cover

    def assertNotProtected(_path: str, **_kw: Any) -> None:  # type: ignore[no-redef]
        return

try:
    from filewright._path.policy import enforcePolicy  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    def enforcePolicy(path, **kw):  # type: ignore[no-redef]
        return

try:
    from filewright.path_resolve import resolveDeepestExistingAncestor
except ImportError:  # pragma: no cover
    def resolveDeepestExistingAncestor(path: str) -> str:  # type: ignore[no-redef]
        return os.path.abspath(path)

DIFF_CAP = 4000
TRUNCATE_MARKER = "\n... [diff truncated, showing first {cap} chars] ..."


class EditItem(TypedDict, total=False):
    """Single item in an apply_patch batch."""

    path: str
    action: str  # add | update | delete | move
    old_string: str | None
    new_string: str | None
    move_path: str | None
    digest: str | None


class ApplyPatchResult(TypedDict, total=False):
    """Result of :meth:`ApplyPatch.apply_patch`."""

    results: list[dict[str, Any]]
    diff: str
    error: str


def _cap_diff(diff: str, cap: int = DIFF_CAP) -> str:
    if len(diff) <= cap:
        return diff
    return diff[:cap] + TRUNCATE_MARKER.format(cap=cap)


def _make_diff(path: str, old: str, new: str) -> str:
    return "\n".join(
        difflib.unified_diff(
            old.splitlines(),
            new.splitlines(),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            lineterm="",
        )
    )


class ApplyPatch:
    """Batch file patch: add / update / delete / move with atomic writes."""

    @staticmethod
    @tool_metadata(
        tags={ToolTag.DESTRUCTIVE, ToolTag.FILE_SYSTEM},
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=False,
        title="Apply Patch",
    )
    def apply_patch(edits: list[dict[str, Any]]) -> ApplyPatchResult:
        """Apply multiple file edits atomically per file.

        Args:
            edits: List of edit dicts, each with:
                - path: target file path (required).
                - action: one of ``add`` | ``update`` | ``delete`` | ``move``.
                - old_string: expected substring for ``update`` (optional).
                - new_string: replacement / new content for ``add``/``update``.
                - move_path: destination for ``move``.
                - digest: SHA-256 digest for existing-file guard.

        Returns:
            Dict with ``results`` (per-file status) and combined ``diff``
            string capped at ~4000 chars with a truncate marker.
        """
        if not isinstance(edits, list):
            raise ValueError("edits must be a list")
        results: list[dict[str, Any]] = []
        diff_parts: list[str] = []
        for edit in edits:
            path: str = edit.get("path") or ""
            action: str = (edit.get("action") or "").lower().strip()
            old_string: str | None = edit.get("old_string")
            new_string: str | None = edit.get("new_string")
            move_path: str | None = edit.get("move_path")
            digest: str | None = edit.get("digest")
            if not path:
                results.append({"path": path, "action": action, "status": "error", "error": "path is required"})
                continue
            if action not in ("add", "update", "delete", "move"):
                results.append({"path": path, "action": action, "status": "error", "error": f"unknown action: {action}"})
                continue
            try:
                # Hardening: protected roots + deepest-existing-ancestor resolution for missing targets
                # For missing paths, check the resolved deepest ancestor against protected roots
                check_path = resolveDeepestExistingAncestor(path) if not os.path.exists(path) else os.path.realpath(path) if os.path.exists(path) else path
                # Use both raw and resolved for guard (belt and suspenders)
                assertNotProtected(path)
                enforcePolicy(path, operation="write")
                if check_path != path:
                    assertNotProtected(check_path)
                if action == "move" and move_path:
                    assertNotProtected(move_path)
                    enforcePolicy(move_path, operation="move")
                    if not os.path.exists(move_path):
                        assertNotProtected(resolveDeepestExistingAncestor(move_path))
                # Dispatch
                if action == "add":
                    if new_string is None:
                        results.append({"path": path, "action": action, "status": "error", "error": "new_string required for add"})
                        continue
                    FileOps._assert_not_symlink(path)
                    if os.path.exists(path):
                        if digest is not None:
                            raw = FileOps._read_raw(path)
                            FileOps._assert_digest(path, digest, raw)
                        else:
                            results.append({"path": path, "action": action, "status": "error", "error": f"file already exists: {path}"})
                            continue
                    raw_new = new_string.encode("utf-8")
                    FileOps._atomic_write(path, raw_new)
                    diff_parts.append(_make_diff(path, "", new_string))
                    results.append({"path": path, "action": action, "status": "ok", "digest": FileOps._digest(raw_new)})
                elif action == "update":
                    if not os.path.exists(path):
                        results.append({"path": path, "action": action, "status": "error", "error": f"file not found: {path}"})
                        continue
                    if os.path.islink(path):
                        FileOps._assert_not_symlink(path)
                    raw = FileOps._read_raw(path)
                    if digest is not None:
                        FileOps._assert_digest(path, digest, raw)
                    if len(raw) == 0:
                        _text, encoding, bom, line_ending, content = "", "utf-8", b"", "\n", ""
                    else:
                        _text, encoding, bom = FileOps._decode(raw)
                        line_ending = FileOps._detect_line_ending(_text)
                        content = _text.replace("\r\n", "\n")
                    if old_string is not None and new_string is not None:
                        old_norm = old_string.replace("\r\n", "\n")
                        new_norm = new_string.replace("\r\n", "\n")
                        if old_norm not in content:
                            results.append({"path": path, "action": action, "status": "error", "error": "old_string not found in file"})
                            continue
                        count = content.count(old_norm)
                        if count > 1:
                            results.append({"path": path, "action": action, "status": "error", "error": f"old_string found {count} times; provide more context"})
                            continue
                        new_content = content.replace(old_norm, new_norm, 1)
                    elif new_string is not None:
                        new_content = new_string.replace("\r\n", "\n")
                    else:
                        results.append({"path": path, "action": action, "status": "error", "error": "new_string required for update"})
                        continue
                    diff_parts.append(_make_diff(path, content, new_content))
                    if line_ending == "\r\n":
                        new_content = new_content.replace("\n", "\r\n")
                    encoded = bom + new_content.encode(encoding)
                    FileOps._atomic_write(path, encoded)
                    results.append({"path": path, "action": action, "status": "ok", "digest": FileOps._digest(encoded)})
                elif action == "delete":
                    if not os.path.exists(path):
                        results.append({"path": path, "action": action, "status": "error", "error": f"file not found: {path}"})
                        continue
                    if os.path.islink(path):
                        FileOps._assert_not_symlink(path)
                    raw = FileOps._read_raw(path)
                    if digest is not None:
                        FileOps._assert_digest(path, digest, raw)
                    try:
                        t2, _, _ = FileOps._decode(raw)
                        content2 = t2.replace("\r\n", "\n")
                    except Exception:
                        content2 = ""
                    diff_parts.append(_make_diff(path, content2, ""))
                    os.unlink(path)
                    results.append({"path": path, "action": action, "status": "ok"})
                elif action == "move":
                    if not move_path:
                        results.append({"path": path, "action": action, "status": "error", "error": "move_path required for move"})
                        continue
                    if not os.path.exists(path):
                        results.append({"path": path, "action": action, "status": "error", "error": f"file not found: {path}"})
                        continue
                    FileOps._assert_not_symlink(path)
                    FileOps._assert_not_symlink(move_path)
                    raw = FileOps._read_raw(path)
                    if digest is not None:
                        FileOps._assert_digest(path, digest, raw)
                    parent = os.path.dirname(os.path.abspath(move_path))
                    if parent and not os.path.exists(parent):
                        os.makedirs(parent, exist_ok=True)
                    FileOps._atomic_write(move_path, raw)
                    os.unlink(path)
                    diff_parts.append(f"rename from {path}\nrename to {move_path}")
                    results.append({"path": path, "action": action, "status": "ok", "move_path": move_path})
            except Exception as exc:  # noqa: BLE001
                results.append({"path": path, "action": action, "status": "error", "error": str(exc)})
        combined = "\n".join(p for p in diff_parts if p)
        return ApplyPatchResult(results=results, diff=_cap_diff(combined))

    # Alias matching git terminology
    apply = apply_patch


def apply_patch(edits: list[dict[str, Any]]) -> ApplyPatchResult:
    """Standalone alias for :meth:`ApplyPatch.apply_patch`."""
    return ApplyPatch.apply_patch(edits)
