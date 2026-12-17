"""filewright — atomic file operations toolkit for LLM agents."""

from filewright.file_ops import ApplyPatchResult, EditItem, FileOps
from filewright.file_reader import FileReader
from filewright.file_search import FileSearch
from filewright.gitignore import GitIgnoreFilter
from filewright.path_info import PathInfo

__version__ = "0.13.0"

__all__ = [
    "ApplyPatchResult",
    "EditItem",
    "FileOps",
    "FileReader",
    "FileSearch",
    "GitIgnoreFilter",
    "PathInfo",
    "__version__",
]
