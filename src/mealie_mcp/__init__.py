"""MCP server for Mealie"""

import argparse

from .server import mcp


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(prog="mcp-mealie")
    parser.add_argument(
        "--http",
        action="store_true",
        help="Serve Streamable HTTP at /mcp on 127.0.0.1 instead of stdio.",
    )
    parser.add_argument("--port", type=int, default=8000, help="HTTP port.")
    parser.add_argument(
        "--allowed-host",
        action="append",
        default=[],
        metavar="HOST",
        help="Extra Host header to accept, e.g. a tunnel hostname. Repeatable.",
    )
    args = parser.parse_args(argv)
    if not args.http:
        mcp.run(transport="stdio")
        return
    # Loopback only; anything public goes through a reverse proxy/tunnel.
    # FastMCP's DNS-rebinding guard only knows localhost names, so a tunnel
    # hostname has to be added or its requests get 421 Misdirected Request.
    mcp.settings.host = "127.0.0.1"
    mcp.settings.port = args.port
    security = mcp.settings.transport_security
    if security is not None:
        security.allowed_hosts += args.allowed_host
        security.allowed_origins += [f"https://{h}" for h in args.allowed_host]
    mcp.run(transport="streamable-http")


__all__ = ["main", "mcp"]
