"""filewright — atomic file operations toolkit for LLM agents."""

from filewright.apply_patch import ApplyPatch, apply_patch
from filewright.chunked import ChunkedOps
from filewright.file_ops import FileOps
from filewright.file_reader import FileReader
from filewright.file_search import FileSearch
from filewright.gitignore import GitIgnoreFilter
from filewright.path_info import PathInfo

__version__ = "0.13.0"

__all__ = [
    "FileOps",
    "FileReader",
    "FileSearch",
    "GitIgnoreFilter",
    "PathInfo",
    "ApplyPatch",
    "apply_patch",
    "ChunkedOps",
    "__version__",
]
