"""Tool metadata helpers with a no-op fallback for zero-dependency use."""

from __future__ import annotations

try:
    from toolregistry import ToolTag, tool_metadata
except ImportError:  # standalone without toolregistry

    class _FallbackTag:
        FILE_SYSTEM = "file_system"
        READ_ONLY = "read_only"
        NETWORK = "network"
        DESTRUCTIVE = "destructive"
        PRIVILEGED = "privileged"

    ToolTag = _FallbackTag  # type: ignore[assignment,misc]

    def tool_metadata(*_args, **_kwargs):  # type: ignore[no-redef]
        def _decorator(fn):
            return fn

        return _decorator


__all__ = ["ToolTag", "tool_metadata"]
