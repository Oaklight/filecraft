"""filewright — atomic file operations toolkit for LLM agents."""

from .file_ops import FileOps
from .file_reader import FileReader
from .file_search import FileSearch
from .gitignore import GitIgnoreFilter
from .path_info import PathInfo

__version__ = "0.13.0"

__all__ = [
    "FileOps",
    "FileReader",
    "FileSearch",
    "GitIgnoreFilter",
    "PathInfo",
    "__version__",
]
