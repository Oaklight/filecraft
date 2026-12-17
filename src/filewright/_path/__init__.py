"""Path handling — guards, ignore matcher, and deepest-ancestor resolve."""

from filewright._path.guards import assertNotProtected, isProtectedPath  # noqa: F401
from filewright._path.ignore import GitIgnoreFilter  # noqa: F401
from filewright._path.resolve import resolveDeepestExistingAncestor  # noqa: F401

__all__ = [
    "assertNotProtected",
    "isProtectedPath",
    "GitIgnoreFilter",
    "resolveDeepestExistingAncestor",
]
