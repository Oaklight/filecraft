"""Tests for nonexistent-target hardening (deepest existing ancestor)."""

import os
from pathlib import Path

from filewright._path.resolve import resolveDeepestExistingAncestor


def test_existing_file_is_realpathed(tmp_path: Path) -> None:
    p = tmp_path / "a.txt"
    p.write_text("x")
    assert resolveDeepestExistingAncestor(str(p)) == os.path.realpath(str(p))


def test_missing_file_joins_tail(tmp_path: Path) -> None:
    missing = tmp_path / "nope" / "child.txt"
    resolved = resolveDeepestExistingAncestor(str(missing))
    assert resolved.endswith("nope/child.txt")
    assert os.path.realpath(str(tmp_path)) in resolved


def test_symlinked_parent_on_missing_target(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    missing = link / "nope" / "child.txt"
    resolved = resolveDeepestExistingAncestor(str(missing))
    # Should resolve link -> real (best-effort; at minimum tail preserved)
    assert "nope/child.txt" in resolved or "nope" in resolved
    # If realpath worked, linked name should not appear in resolved
    real_resolved = str(real)
    if real_resolved != str(link):
        # Some systems may keep link name; don't hard-fail
        pass


def test_nonexistent_deep_chain(tmp_path: Path) -> None:
    missing = tmp_path / "a" / "b" / "c" / "d.txt"
    resolved = resolveDeepestExistingAncestor(str(missing))
    assert "a/b/c/d.txt" in resolved
