"""pytest plugin: fixtures for testing your own MCP server."""

import json
import shlex
from pathlib import Path

import pytest

from .checks import run_checks
from .client import Client


def pytest_addoption(parser):
    group = parser.getgroup("mcp-server-test")
    group.addoption("--mcp-command", help="command that starts the MCP server")
    parser.addini("mcp_command", "command that starts the MCP server")
    parser.addini("mcp_inputs", "JSON file with an input per tool")


@pytest.fixture(scope="session")
def mcp_command(pytestconfig):
    """The server command as a list. Override it to build your own."""
    command = pytestconfig.getoption("--mcp-command") or pytestconfig.getini("mcp_command")
    if not command:
        pytest.fail("set mcp_command in your pytest settings, or use --mcp-command")
    return shlex.split(command)


@pytest.fixture
def mcp_client(mcp_command):
    """A started client. Use .tools() and .call(name, arguments)."""
    with Client(mcp_command) as client:
        client.start()
        yield client


@pytest.fixture
def mcp_checks(mcp_command, pytestconfig):
    """Run all checks and fail the test when one fails."""
    inputs = pytestconfig.getini("mcp_inputs")
    given = json.loads((Path(pytestconfig.rootpath) / inputs).read_text("utf-8")) if inputs else None
    with Client(mcp_command) as client:
        checks = run_checks(client, given)
    failed = [f"{check.name}: {check.detail}" for check in checks if check.status == "fail"]
    if failed:
        pytest.fail("MCP server problems:\n  " + "\n  ".join(failed), pytrace=False)
    return checks
