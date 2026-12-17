"""Nonexistent-target hardening — resolve deepest existing ancestor."""

from __future__ import annotations

import os


def resolveDeepestExistingAncestor(path: str) -> str:
    """Return *path* with its deepest existing ancestor resolved.

    Walks up from *path* until an existing filesystem entry is found,
    ``realpath``-resolves that ancestor (following symlinks), then
    re-joins the non-existent tail.  This lets a caller safely compare
    the result against ``allowed_roots`` even when the target does not
    yet exist but a parent component is a symlink.

    Example:
        If ``/a`` is a symlink to ``/x``, then
        ``resolveDeepestExistingAncestor(\"/a/b/c\")`` returns ``/x/b/c``
        even when ``/a/b/c`` does not exist.

    Args:
        path: Candidate path (absolute or relative).

    Returns:
        Resolved absolute path with deepest existing prefix
        canonicalised.
    """
    abs_path = os.path.abspath(path)

    # Walk up collecting non-existent tail components.
    cur = abs_path
    tail: list[str] = []
    while not os.path.lexists(cur):
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        tail.append(os.path.basename(cur))
        cur = parent

    # ``cur`` is now the deepest existing ancestor (or \"/\" which always exists).
    # ``realpath`` follows symlinks for that ancestor.
    resolved_base = os.path.realpath(cur) if os.path.lexists(cur) else cur

    if tail:
        tail.reverse()
        return os.path.join(resolved_base, *tail)
    return resolved_base


__all__ = ["resolveDeepestExistingAncestor"]
