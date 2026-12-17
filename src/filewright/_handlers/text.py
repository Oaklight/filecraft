"""Text file handler — UTF-8/UTF-16, BOM, EOL, empty-file fallback."""
from __future__ import annotations

from filewright.file_ops import FileOps as _FileOps


class TextHandler:
    """Thin wrapper around FileOps text helpers (encoding/BOM/EOL/digest)."""
    detect_encoding = staticmethod(_FileOps._detect_encoding)
    detect_line_ending = staticmethod(_FileOps._detect_line_ending)
    decode = staticmethod(_FileOps._decode)
    digest = staticmethod(_FileOps._digest)
    digest_file = staticmethod(_FileOps._digest_file)
