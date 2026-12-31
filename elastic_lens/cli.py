"""Command-line entry point for Elastic Lens."""

from __future__ import annotations

import argparse
import errno
import socket
from importlib.metadata import PackageNotFoundError, version


def _version() -> str:
    try:
        return version("elastic-lens")
    except PackageNotFoundError:
        from elastic_lens import __version__

        return __version__


def _bind_available_socket(
    host: str, start_port: int, attempts: int = 100
) -> tuple[socket.socket, int]:
    """Bind the requested port, trying subsequent ports when it is occupied."""
    if not 0 <= start_port <= 65535:
        raise SystemExit("Port must be between 0 and 65535.")

    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    last_error: OSError | None = None
    port_count = 1 if start_port == 0 else min(attempts, 65536 - start_port)

    for offset in range(port_count):
        port = start_port + offset
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.bind((host, port))
            sock.listen(socket.SOMAXCONN)
            sock.setblocking(False)
            return sock, int(sock.getsockname()[1])
        except OSError as error:
            sock.close()
            address_in_use = (
                error.errno == errno.EADDRINUSE
                or getattr(error, "winerror", None) == 10048
            )
            if address_in_use:
                last_error = error
                continue
            raise SystemExit(
                f"Could not start Elastic Lens on {host}:{port}: {error}"
            ) from error

    raise SystemExit(
        f"No available port found starting at {start_port}. "
        f"Tried {port_count} port(s); specify another with --port."
    ) from last_error


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="elastic-lens",
        description="Explore and manage Elasticsearch from Python or a browser.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {_version()}")
    subparsers = parser.add_subparsers(dest="command")
    serve = subparsers.add_parser("serve", help="Start the Elastic Lens web dashboard")
    serve.add_argument("--host", default="127.0.0.1", help="Interface to bind")
    serve.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Starting port (uses the next available port if this one is occupied)",
    )
    serve.add_argument("--reload", action="store_true", help="Enable development auto-reload")

    args = parser.parse_args()
    if args.command in (None, "serve"):
        host, start_port, reload = (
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

        sock, port = _bind_available_socket(host, start_port)
        if start_port != 0 and port != start_port:
            print(
                f"Port {start_port} is occupied; "
                f"starting Elastic Lens on port {port} instead."
            )
        display_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
        if ":" in display_host and not display_host.startswith("["):
            display_host = f"[{display_host}]"
        print(f"Elastic Lens is running at: http://{display_host}:{port}")
        print("Press CTRL+C to stop the server.")
        config = uvicorn.Config(app, host=host, port=port, reload=reload)
        server = uvicorn.Server(config)
        try:
            server.run(sockets=[sock])
        finally:
            sock.close()


if __name__ == "__main__":
    main()
