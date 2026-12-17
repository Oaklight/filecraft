"""Tests for chunked binary transfer via FileOps (and chunked shim)."""

import base64
import hashlib
import os
from pathlib import Path

import pytest

from filewright import FileOps
from filewright.chunked import ChunkedOps, chunk_sha256, file_sha256

# Also verify FileOps front-end mirrors ChunkedOps
assert FileOps is ChunkedOps  # shim re-exports same class


def test_stat(tmp_path: Path) -> None:
    p = tmp_path / "a.bin"
    p.write_bytes(b"hello")
    st = FileOps.stat(str(p))
    assert st["size"] == 5 and len(st["sha256"]) == 64


def test_read_chunk(tmp_path: Path) -> None:
    p = tmp_path / "b.bin"
    p.write_bytes(b"abcdefgh")
    ch = FileOps.read_chunk(str(p), offset=2, length=3)
    assert ch["data_b64"] == base64.b64encode(b"cde").decode()
    assert ch["sha256"] == hashlib.sha256(b"cde").hexdigest()


def test_write_chunk_and_sha256_mismatch(tmp_path: Path) -> None:
    p = tmp_path / "c.bin"
    data = b"world"
    b64 = base64.b64encode(data).decode()
    sha = hashlib.sha256(data).hexdigest()
    FileOps.write_chunk(str(p), offset=0, data_b64=b64, sha256=sha)
    assert p.read_bytes() == data
    with pytest.raises(ValueError, match="sha256 mismatch"):
        FileOps.write_chunk(str(p), offset=0, data_b64=b64, sha256="0" * 64)


def test_write_chunk_sparse_prefix(tmp_path: Path) -> None:
    p = tmp_path / "sparse.bin"
    data = b"hi"
    b64 = base64.b64encode(data).decode()
    FileOps.write_chunk(str(p), offset=10, data_b64=b64)
    assert p.read_bytes()[10:] == data


def test_copy_move_delete(tmp_path: Path) -> None:
    src = tmp_path / "src.txt"
    src.write_text("copy me")
    FileOps.copy(str(src), str(tmp_path / "dst.txt"))
    assert (tmp_path / "dst.txt").read_text() == "copy me"
    FileOps.move(str(tmp_path / "dst.txt"), str(tmp_path / "moved.txt"))
    assert not (tmp_path / "dst.txt").exists()
    FileOps.delete(str(tmp_path / "moved.txt"))
    assert not (tmp_path / "moved.txt").exists()


def test_copy_overwrite_guard(tmp_path: Path) -> None:
    src = tmp_path / "s.txt"
    src.write_text("a")
    dst = tmp_path / "d.txt"
    dst.write_text("b")
    with pytest.raises(FileExistsError):
        FileOps.copy(str(src), str(dst))
    FileOps.copy(str(src), str(dst), overwrite=True)
    assert dst.read_text() == "a"


def test_arg_whitelist(tmp_path: Path) -> None:
    p = tmp_path / "w.bin"
    p.write_bytes(b"x")
    with pytest.raises(ValueError, match="unexpected arguments"):
        FileOps.stat(str(p), unexpected="yes")  # type: ignore[call-arg]


def test_large_chunks_round_trip(tmp_path: Path) -> None:
    src = tmp_path / "big.bin"
    src.write_bytes(os.urandom(64 * 1024))
    sha = file_sha256(src)
    assert len(sha) == 64
    dst = tmp_path / "big_out.bin"
    chunk_size = 8192
    offset = 0
    while offset < src.stat().st_size:
        ch = FileOps.read_chunk(str(src), offset=offset, length=chunk_size)
        decoded = base64.b64decode(ch["data_b64"])
        assert chunk_sha256(decoded) == ch["sha256"]
        FileOps.write_chunk(str(dst), offset=offset, data_b64=ch["data_b64"])
        offset += ch["length"]
    assert file_sha256(dst) == sha
