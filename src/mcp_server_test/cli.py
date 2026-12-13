"""Start an MCP server and check its tools, schemas and errors."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .checks import run_checks
from .client import Client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mcp-server-test", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--inputs", type=Path, help='JSON file with an input per tool: {"tool": {...}}')
    parser.add_argument(
        "--call-all", action="store_true", help="call every tool, also ones that may change things"
    )
    parser.add_argument("--timeout", type=float, default=10, help="seconds to wait for an answer")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("command", nargs="+", help="the server command, after --")
    args = parser.parse_args(argv)
    try:
        inputs = json.loads(args.inputs.read_text("utf-8")) if args.inputs else {}
        if not isinstance(inputs, dict) or not all(isinstance(value, dict) for value in inputs.values()):
            raise ValueError("--inputs must map tool names to objects")
        with Client(args.command, args.timeout) as client:
            checks = run_checks(client, inputs, args.call_all)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([asdict(check) for check in checks], indent=2))
    else:
        for check in checks:
            print(f"{check.status.upper()}  {check.name}" + (f": {check.detail}" if check.detail else ""))
        counts = [
            f"{sum(check.status == name for check in checks)} {name}" for name in ("pass", "fail", "skip")
        ]
        print(", ".join(counts))
    return int(any(check.status == "fail" for check in checks))


if __name__ == "__main__":
    sys.exit(main())
