"""Policy: allowed-roots enforcement + minimal sensitive-path denylist."""

from __future__ import annotations

import os
from pathlib import Path

from filewright._path.guards import isProtectedPath
from filewright._path.resolve import resolveDeepestExistingAncestor

# Minimal denylist for sensitive children when no allowed_roots is configured.
# Defense-in-depth: even without an explicit root, refuse obvious credential/system writes.
_SENSITIVE_SUFFIXES = (
    "/.ssh/authorized_keys",
    "/.ssh/authorized_keys2",
    "/.ssh/config",
    "/.aws/credentials",
    "/.aws/config",
    "/etc/shadow",
    "/etc/gshadow",
    "/etc/passwd",
    "/etc/sudoers",
)


def _get_allowed_roots(explicit: list[str | Path] | None = None) -> list[Path] | None:
    if explicit is not None:
        return [Path(p).expanduser().resolve() for p in explicit]
    env = os.environ.get("FILEWRIGHT_ALLOWED_ROOTS", "").strip()
    if env:
        return [
            Path(p).expanduser().resolve() for p in env.split(os.pathsep) if p.strip()
        ]
    return None


def _is_within_roots(resolved: str, roots: list[Path]) -> bool:
    rp = Path(resolved)
    for r in roots:
        try:
            rp.relative_to(r)
            return True
        except ValueError:
            if rp == r:
                return True
    return False


def enforcePolicy(
    path: str | Path,
    *,
    allowed_roots: list[str | Path] | None = None,
    operation: str = "write",
) -> None:
    """Raise if *path* violates protected-root or allowed-roots policy.

    - Always refuse protected paths (/, HOME, allowed roots themselves).
    - When allowed_roots is configured (explicit or env), refuse any resolved
      path outside those roots (handles symlinked parents via deepest-existing-ancestor).
    - Otherwise (no roots), refuse writes/deletes to sensitive suffixes above.

    Raises:
        PermissionError: on violation.
    """
    roots = _get_allowed_roots(allowed_roots)
    # 1. Protected-root check (FS root, HOME, each allowed root)
    if isProtectedPath(path, allowed_roots=roots if roots else None):  # type: ignore[arg-type]
        raise PermissionError(f"Refusing {operation} of protected path: {path}")

    # 2. Resolve deepest existing ancestor for missing-target hardening
    resolved = resolveDeepestExistingAncestor(str(path))

    # 3. Allowed-roots prefix check (when configured)
    if roots is not None:
        if not _is_within_roots(resolved, roots):
            raise PermissionError(
                f"Refusing {operation} outside allowed roots {roots}: {path} -> {resolved}"
            )
        return

    # 4. Minimal denylist when no roots configured (defense-in-depth)
    if operation in ("write", "delete", "move", "copy"):
        low = resolved.lower()
        for suffix in _SENSITIVE_SUFFIXES:
            if low.endswith(suffix.lower()) or f"{suffix.lower()}/" in low:
                raise PermissionError(
                    f"Refusing {operation} of sensitive path: {path} -> {resolved}"
                )
