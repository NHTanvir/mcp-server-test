"""The checks. Each one gives a Check with pass, fail or skip."""

import re
from dataclasses import dataclass
from typing import Any

from .client import Client, ProtocolError, RpcError
from .schema import CannotBuild, example, problems, wrong_inputs

_CONTENT = {
    "text": ("text",),
    "image": ("data", "mimeType"),
    "audio": ("data", "mimeType"),
    "resource": ("resource",),
}
_CONTENT["resource_link"] = ("uri", "name")


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # "pass", "fail" or "skip"
    detail: str = ""


def _result_problem(result: dict[str, Any]) -> str:
    content = result.get("content")
    if not isinstance(content, list):
        return "the result has no content list"
    for item in content:
        kind = item.get("type") if isinstance(item, dict) else None
        if kind not in _CONTENT:
            return f"unknown content type {kind!r}"
        if missing := [key for key in _CONTENT[kind] if key not in item]:
            return f"{kind} content has no {missing[0]}"
    if "isError" in result and not isinstance(result["isError"], bool):
        return "isError is not true or false"
    return ""


def _expect_error(client: Client, name: str, label: str, arguments: dict[str, Any]) -> Check:
    try:
        result = client.call(name, arguments)
    except RpcError as error:
        good = error.well_formed
        return Check(label, "pass" if good else "fail", "" if good else f"malformed error: {error.error}")
    if problem := _result_problem(result):
        return Check(label, "fail", problem)
    return (
        Check(label, "pass") if result.get("isError") else Check(label, "fail", "accepted without an error")
    )


def _check_tool(client: Client, tool: dict[str, Any], given: dict[str, Any], call_all: bool) -> list[Check]:
    name = tool["name"]
    schema = tool.get("inputSchema")
    if found := problems(schema):
        return [Check(f"{name}: schema", "fail", "; ".join(found))]
    checks = [Check(f"{name}: schema", "pass")]
    hints = tool.get("annotations")
    read_only = isinstance(hints, dict) and hints.get("readOnlyHint") is True
    if not (read_only or call_all or name in given):
        return [*checks, Check(f"{name}: calls", "skip", "not marked read-only")]
    try:
        valid = given[name] if name in given else example(schema)
    except CannotBuild as error:
        return [*checks, Check(f"{name}: calls", "skip", str(error))]
    label = f"{name}: valid input"
    try:
        result = client.call(name, valid)
        problem = _result_problem(result)
        if not problem and result.get("isError") and name in given:
            problem = "your input gave an error"
        checks.append(Check(label, "fail" if problem else "pass", problem))
    except RpcError as error:
        checks.append(Check(label, "fail", f"error instead of a result: {error}"))
    for what, arguments in wrong_inputs(schema, valid):
        checks.append(_expect_error(client, name, f"{name}: {what}", arguments))
    return checks


def run_checks(client: Client, inputs: dict[str, Any] | None = None, call_all: bool = False) -> list[Check]:
    """Check a server that was just started. Only read-only tools are called by default."""
    checks: list[Check] = []
    step = "initialize"
    try:
        info = client.start()
        missing = [key for key in ("protocolVersion", "capabilities", "serverInfo") if key not in info]
        checks.append(
            Check(step, "fail" if missing else "pass", f"missing {', '.join(missing)}" if missing else "")
        )
        step = "tools/list"
        tools = client.tools()
        names = [tool.get("name") if isinstance(tool, dict) else None for tool in tools]
        bad = [
            str(name)
            for name in names
            if not isinstance(name, str) or not re.fullmatch(r"[\w.-]{1,128}", name)
        ]
        twice = sorted({name for name in names if isinstance(name, str) and names.count(name) > 1})
        detail = "; ".join(
            [*(f"bad name {name}" for name in bad), *(f"{name} is listed twice" for name in twice)]
        )
        checks.append(Check(step, "fail" if detail else "pass", detail or f"{len(tools)} tool(s)"))
        for tool, name in zip(tools, names, strict=True):
            if isinstance(name, str):
                step = name
                checks += _check_tool(client, tool, inputs or {}, call_all)
        for name in sorted((inputs or {}).keys() - set(names)):
            checks.append(
                Check(f"{name}: calls", "fail", "you gave input for it, but the server has no such tool")
            )
        step = "unknown tool"
        checks.append(_expect_error(client, "no_such_tool_mcp_server_test", step, {}))
        step = "still running after errors"
        client.tools()
        checks.append(Check(step, "pass"))
    except (ProtocolError, RpcError) as error:
        checks.append(Check(step, "fail", str(error)))
    noise = client.noise
    checks.append(
        Check("clean stdout", "fail" if noise else "pass", f"not JSON-RPC: {noise[0]}" if noise else "")
    )
    return checks
