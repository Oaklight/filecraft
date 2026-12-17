"""Optional server exposure for filewright — requires ``pip install filewright[server]``.

Core ``filewright`` stays zero-dependency and is never imported by
``toolregistry-hub``'s submodule shim through this module.
"""

from __future__ import annotations

try:
    from toolregistry import ToolRegistry, ToolTag  # noqa: F401
    from toolregistry_server import ServerIdentity
    from toolregistry_server.app import App

    _SERVER_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dep
    _SERVER_AVAILABLE = False
    ToolRegistry = None  # type: ignore[assignment,misc]
    ServerIdentity = None  # type: ignore[assignment,misc]
    App = object  # type: ignore[assignment,misc]
    ToolTag = None  # type: ignore[assignment,misc]

from filewright import (
    ApplyPatch,
    ChunkedOps,
    FileOps,
    FileReader,
    FileSearch,
    PathInfo,
    __version__,
)

SERVER_NAME = "filewright"
SERVER_DESCRIPTION = "Atomic file operations for LLM agents (standalone)"


def _require_server_deps() -> None:
    if not _SERVER_AVAILABLE:
        raise ImportError(
            "filewright server layer requires the [server] extra: "
            "pip install 'filewright[server]' (pulls toolregistry + toolregistry-server)"
        )


def build_registry(**kwargs):
    """Build a :class:`ToolRegistry` with the filewright tools exposed."""
    _require_server_deps()
    registry = ToolRegistry(name="filewright")
    # Namespaces match toolregistry-hub's tools.yaml entries.
    registry.register(FileOps, namespace="file_ops")
    registry.register(FileReader, namespace="reader")
    registry.register(FileSearch, namespace="fs")
    registry.register(PathInfo, namespace="fs")
    registry.register(ApplyPatch, namespace="filewright")
    registry.register(ChunkedOps, namespace="filewright")
    return registry


class FilewrightApp(App):  # type: ignore[valid-type,misc]
    """Standalone server app for filewright."""

    def __init__(self, identity=None, **kwargs) -> None:
        _require_server_deps()
        ident = identity or ServerIdentity(
            name=SERVER_NAME,
            version=__version__,
            description=SERVER_DESCRIPTION,
        )
        super().__init__(identity=ident)
        self._filewright_kwargs = kwargs

    def prepare_registry(self, **kwargs):  # type: ignore[override]
        if "registry" in kwargs and kwargs["registry"] is not None:
            return kwargs["registry"]
        return build_registry(**self._filewright_kwargs)


def build_app(**kwargs) -> App:
    """Create a :class:`FilewrightApp` ready to serve."""
    return FilewrightApp(**kwargs)


def main(argv: list[str] | None = None) -> None:
    """CLI: ``filewright-server openapi|mcp|gateway [options]``."""
    _require_server_deps()
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        prog="filewright-server", description="filewright standalone server"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_openapi = sub.add_parser("openapi", help="Serve OpenAPI (REST)")
    p_openapi.add_argument("--host", default="127.0.0.1")
    p_openapi.add_argument("--port", type=int, default=8000)
    p_openapi.add_argument("--reload", action="store_true")

    p_mcp = sub.add_parser("mcp", help="Serve MCP")
    p_mcp.add_argument(
        "--transport", choices=["stdio", "sse", "streamable-http"], default="stdio"
    )
    p_mcp.add_argument("--host", default="127.0.0.1")
    p_mcp.add_argument("--port", type=int, default=8000)

    p_gateway = sub.add_parser("gateway", help="Serve unified gateway")
    p_gateway.add_argument("--host", default="0.0.0.0")
    p_gateway.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    app = FilewrightApp()

    if args.command == "openapi":
        app.serve_openapi(host=args.host, port=args.port, reload=args.reload)
    elif args.command == "mcp":
        app.serve_mcp(transport=args.transport, host=args.host, port=args.port)
    elif args.command == "gateway":
        app.serve_gateway(host=args.host, port=args.port)
    else:  # pragma: no cover
        parser.print_help()
        sys.exit(2)


if __name__ == "__main__":  # pragma: no cover
    main()
