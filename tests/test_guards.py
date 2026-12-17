"""Tests for protected-root guards."""

from pathlib import Path

import pytest

from filewright._path.guards import assertNotProtected, isProtectedPath


def test_protected_root_is_blocked() -> None:
    assert isProtectedPath("/")


def test_protected_home_is_blocked() -> None:
    assert isProtectedPath(str(Path.home()))
    assert isProtectedPath("~/")


def test_allowed_root_itself_is_blocked(tmp_path: Path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    assert isProtectedPath(str(root), allowed_roots=[str(root)])


def test_child_of_allowed_root_is_not_blocked(tmp_path: Path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    assert not isProtectedPath(str(root / "child.txt"), allowed_roots=[str(root)])


def test_regular_path_not_blocked(tmp_path: Path) -> None:
    assert not isProtectedPath(str(tmp_path / "ok.txt"))


def test_assert_raises(tmp_path: Path) -> None:
    with pytest.raises(PermissionError):
        assertNotProtected("/", allowed_roots=None)


def test_symlink_form_of_root_is_blocked(tmp_path: Path) -> None:
    # "/tmp/.." resolves to "/" canonically
    assert isProtectedPath("/tmp/..")
