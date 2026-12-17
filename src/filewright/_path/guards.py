"""Protected-root guard — refuse write/delete of FS root, home, and allowed roots."""

from __future__ import annotations

from pathlib import Path


def _canonical(p: str | Path) -> Path:
    """Resolve to absolute canonical path without requiring existence."""
    # resolve(strict=False) normalises symlinks where possible and makes absolute.
    # For non-existent paths it still resolves parent components.
    return Path(p).expanduser().resolve(strict=False)


def isProtectedPath(
    path: str | Path, allowed_roots: list[str | Path] | None = None
) -> bool:
    """Return True if *path* equals a protected location.

    Protected locations are:
    - filesystem root ``/``
    - current user's home directory (``Path.home()``)
    - any entry in *allowed_roots* (when provided)

    Comparison is done on resolved canonical absolute paths so that
    ``/``, ``//``, ``/./``, ``/tmp/..`` (which resolves to ``/``) etc.
    are all recognised. ``~`` and ``~/`` are recognised as home.

    Args:
        path: Candidate target path.
        allowed_roots: Optional list of allowed-root directories that
            themselves must not be overwritten/deleted.

    Returns:
        True if *path* is protected and should be refused.
    """
    target = _canonical(path)

    protected: list[Path] = [_canonical(Path("/")), _canonical(Path.home())]

    if allowed_roots:
        for r in allowed_roots:
            protected.append(_canonical(r))

    return any(target == p for p in protected)


def assertNotProtected(
    path: str | Path, allowed_roots: list[str | Path] | None = None
) -> None:
    """Raise if *path* is protected.

    Args:
        path: Candidate target path.
        allowed_roots: Optional list of allowed-root directories.

    Raises:
        PermissionError: If *path* equals ``/``, ``Path.home()``, or any
            entry in *allowed_roots* (canonical comparison).
    """
    if isProtectedPath(path, allowed_roots=allowed_roots):
        raise PermissionError(f"Refusing to write/delete protected path: {path!r}")


__all__ = ["isProtectedPath", "assertNotProtected"]
