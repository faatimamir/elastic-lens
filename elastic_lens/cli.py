"""Command-line entry point for Elastic Lens."""

from __future__ import annotations

import argparse
from importlib.metadata import PackageNotFoundError, version


def _version() -> str:
    try:
        return version("elastic-lens")
    except PackageNotFoundError:
        from elastic_lens import __version__

        return __version__


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="elastic-lens",
        description="Explore and manage Elasticsearch from Python or a browser.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {_version()}")
    subparsers = parser.add_subparsers(dest="command")
    serve = subparsers.add_parser("serve", help="Start the Elastic Lens web dashboard")
    serve.add_argument("--host", default="127.0.0.1", help="Interface to bind")
    serve.add_argument("--port", type=int, default=8000, help="Port to bind")
    serve.add_argument("--reload", action="store_true", help="Enable development auto-reload")

    args = parser.parse_args()
    if args.command in (None, "serve"):
        host, port, reload = (
            (args.host, args.port, args.reload)
            if args.command == "serve"
            else ("127.0.0.1", 8000, False)
        )
        try:
            import uvicorn
            from app.main import app
        except ImportError as error:
            raise SystemExit(
                "Dashboard dependencies are missing. Install them with "
                'pip install "elastic-lens[dashboard]".'
            ) from error
        uvicorn.run(app, host=host, port=port, reload=reload)


if __name__ == "__main__":
    main()
