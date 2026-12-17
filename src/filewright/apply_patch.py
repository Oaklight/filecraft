"""Shim: re-export from FileOps front-end (FileOps.apply_patch is the canonical entry)."""

from filewright.file_ops import FileOps as _FileOps  # noqa: F401

# Re-export for backward compat: `from filewright.apply_patch import ApplyPatch`
ApplyPatch = _FileOps  # type: ignore[assignment]
apply_patch = _FileOps.apply_patch  # type: ignore[attr-defined]
EditItem = _FileOps  # type: ignore[assignment]  # keep importable, actual TypedDict in file_ops
try:
    from filewright.file_ops import ApplyPatchResult  # noqa: F401
    from filewright.file_ops import EditItem as _EditItem

    EditItem = _EditItem  # type: ignore[no-redef]
except ImportError:
    pass

__all__ = ["ApplyPatch", "apply_patch", "EditItem", "ApplyPatchResult"]
