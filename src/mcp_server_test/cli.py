"""Start an MCP server and check its tools, schemas and errors."""

import argparse
import sys

from . import __version__
from .checks import run_checks
from .client import Client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mcp-server-test", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("command", nargs="+", help="the server command, after --")
    args = parser.parse_args(argv)
    with Client(args.command) as client:
        checks = run_checks(client)
    for check in checks:
        print(f"{check.status}  {check.name}  {check.detail}".rstrip())
    return int(any(check.status == "fail" for check in checks))


if __name__ == "__main__":
    sys.exit(main())
