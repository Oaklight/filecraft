"""Tests for FileOps.apply_patch — real files, EOL, diff cap, digest, guards."""

import hashlib
from pathlib import Path

from filewright import FileOps


def digest_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_add(tmp_path: Path) -> None:
    p = tmp_path / "new.txt"
    r = FileOps.apply_patch(
        [{"path": str(p), "action": "add", "new_string": "hello\n"}]
    )
    assert r["results"][0]["status"] == "ok"
    assert p.read_text() == "hello\n"


def test_add_existing_without_digest_fails(tmp_path: Path) -> None:
    p = tmp_path / "x.txt"
    p.write_text("hi\n")
    r = FileOps.apply_patch([{"path": str(p), "action": "add", "new_string": "bye\n"}])
    assert r["results"][0]["status"] == "error"


def test_update_eol_preserved(tmp_path: Path) -> None:
    p = tmp_path / "eol.txt"
    p.write_bytes(b"a\r\nb\r\n")
    d = digest_of(p)
    r = FileOps.apply_patch(
        [
            {
                "path": str(p),
                "action": "update",
                "old_string": "b",
                "new_string": "c",
                "digest": d,
            }
        ]
    )
    assert r["results"][0]["status"] == "ok"
    assert b"\r\n" in p.read_bytes()


def test_update_old_string_not_found(tmp_path: Path) -> None:
    p = tmp_path / "u.txt"
    p.write_text("hello\n")
    d = digest_of(p)
    r = FileOps.apply_patch(
        [
            {
                "path": str(p),
                "action": "update",
                "old_string": "missing",
                "new_string": "x",
                "digest": d,
            }
        ]
    )
    assert r["results"][0]["status"] == "error"


def test_delete(tmp_path: Path) -> None:
    p = tmp_path / "del.txt"
    p.write_text("bye\n")
    d = digest_of(p)
    r = FileOps.apply_patch([{"path": str(p), "action": "delete", "digest": d}])
    assert r["results"][0]["status"] == "ok"
    assert not p.exists()


def test_move(tmp_path: Path) -> None:
    src = tmp_path / "src.txt"
    src.write_text("move me\n")
    d = digest_of(src)
    dst = tmp_path / "sub" / "dst.txt"
    r = FileOps.apply_patch(
        [{"path": str(src), "action": "move", "move_path": str(dst), "digest": d}]
    )
    assert r["results"][0]["status"] == "ok"
    assert not src.exists() and dst.read_text() == "move me\n"


def test_diff_capped(tmp_path: Path) -> None:
    edits = [
        {
            "path": str(tmp_path / f"a{i}.txt"),
            "action": "add",
            "new_string": "x\n" * 500,
        }
        for i in range(20)
    ]
    r = FileOps.apply_patch(edits)
    assert len(r["diff"]) <= 4100


def test_digest_race(tmp_path: Path) -> None:
    p = tmp_path / "race.txt"
    p.write_text("orig\n")
    d = digest_of(p)
    p.write_text("tampered\n")
    r = FileOps.apply_patch(
        [
            {
                "path": str(p),
                "action": "update",
                "old_string": "orig",
                "new_string": "x",
                "digest": d,
            }
        ]
    )
    assert r["results"][0]["status"] == "error"


def test_unknown_action(tmp_path: Path) -> None:
    r = FileOps.apply_patch([{"path": str(tmp_path / "x"), "action": "bogus"}])
    assert r["results"][0]["status"] == "error"


def test_unicode_content(tmp_path: Path) -> None:
    p = tmp_path / "uni.txt"
    p.write_text("héllo 🌍\n")
    d = digest_of(p)
    r = FileOps.apply_patch(
        [
            {
                "path": str(p),
                "action": "update",
                "old_string": "héllo",
                "new_string": "hola",
                "digest": d,
            }
        ]
    )
    assert r["results"][0]["status"] == "ok"
    assert "hola" in p.read_text()
