<p align="center">
  <h1 align="center">filecraft</h1>
</p>

<p align="center">
  <a href="https://pypi.org/project/filecraft/"><img src="https://img.shields.io/pypi/v/filecraft?color=green" alt="PyPI"></a>
  <a href="https://test.pypi.org/project/filecraft/"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Ftest.pypi.org%2Fpypi%2Ffilecraft%2Fjson&query=%24.info.version&label=TestPyPI&color=blue" alt="TestPyPI"></a>
  <a href="https://github.com/Oaklight/filecraft/releases/latest"><img src="https://img.shields.io/github/v/release/Oaklight/filecraft?color=green" alt="Release"></a>
  <a href="https://github.com/Oaklight/filecraft/actions/workflows/ci.yml"><img src="https://github.com/Oaklight/filecraft/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://hub.docker.com/r/oaklight/filecraft"><img src="https://img.shields.io/docker/v/oaklight/filecraft?label=DockerHub&color=blue" alt="DockerHub"></a>
</p>

<p align="center">
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/runtime%20deps-zero-brightgreen.svg" alt="zero runtime dependencies">
</p>

**Atomic file operations for LLM agents — safe by default.**

Filecraft gives agents a small set of file tools with strong safety defaults: cross-platform atomic writes, encoding-aware edits, symlink/path hardening, and opt-in discovery.

## Install

```bash
pip install filecraft
# with PDF/image extras
pip install filecraft[reader]        # pypdf
pip install filecraft[reader_image]  # Pillow
pip install filecraft[toolregistry] # ToolRegistry adapter
```

## Quick start

```python
from filecraft import FileOps

# read → edit (digest guards against concurrent changes)
info = FileOps.read("app.py")
FileOps.edit("app.py", old_string="foo", new_string="bar", digest=info["digest"])

# in-range read (agent-friendly pagination)
FileOps.read("app.py", offset=100, limit=50)

# write (new file needs no digest)
FileOps.write("new.py", content="print('hi')")

# append with encoding preservation
FileOps.write("log.txt", content="\nmore", digest=info["digest"], mode="append")
```

```python
from filecraft import FileReader, FileSearch, PathInfo

FileReader.read("README.md", offset=1, limit=100)
FileSearch.grep("TODO", path="src/")
PathInfo.info("src/filecraft/file_ops.py")
```

## Features

- Cross-platform atomic write (randomised `mkstemp` in target dir, permission preservation, `os.replace` + fallback)
- Encoding/BOM/line-ending preservation (utf-8/utf-16 detection, CRLF handling, empty-file utf-8 fallback)
- Symlink & blocked-device hardening (`BLOCKED_DEVICE_PATHS`, parent-symlink walk)
- In-range reads (`offset`/`limit`) + binary-extension allowlist
- Optional ToolRegistry integration via `filecraft[toolregistry]`

## Docker

```bash
# Build local image (uses local wheel)
docker build -t oaklight/filecraft:latest .
# Or pull
docker pull oaklight/filecraft:latest
docker run --rm oaklight/filecraft:latest --help
```

See [`docker/`](docker/) for compose examples.

## License

MIT
