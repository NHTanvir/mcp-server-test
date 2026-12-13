# mcp-server-test

[![CI](https://github.com/NHTanvir/mcp-server-test/actions/workflows/ci.yml/badge.svg)](https://github.com/NHTanvir/mcp-server-test/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

`mcp-server-test` is a Python CLI and pytest plugin that starts an MCP server over stdio and checks its tools, schemas and errors. It has no dependencies and works with servers in any language.

## Install

```bash
pip install git+https://github.com/NHTanvir/mcp-server-test
```

## Use

```bash
mcp-server-test -- python server.py
mcp-server-test --inputs examples/inputs.json -- python examples/server.py
```

```console
$ mcp-server-test -- python examples/server.py --broken
PASS  initialize
PASS  tools/list: 3 tool(s)
PASS  add: schema
PASS  add: valid input
FAIL  add: without a: accepted without an error
FAIL  add: with an object as a: accepted without an error
PASS  delete_all: schema
SKIP  delete_all: calls: not marked read-only
FAIL  bad: schema: inputSchema.required names 'x', which is not a property
PASS  unknown tool
PASS  still running after errors
FAIL  clean stdout: not JSON-RPC: Server started!
7 pass, 4 fail, 1 skip
```

It checks the handshake, tool names and input schemas. Then it calls tools with a valid input, without a required value and with a wrong type, and calls a tool that doesn't exist. It also finds text on stdout that isn't JSON-RPC, a common reason why clients fail.

**Only tools with `readOnlyHint: true` and tools in `--inputs` are called.** `--call-all` calls every tool, so use it only where nothing can be lost.

Exit codes: `0` all good, `1` a check failed, `2` the server or inputs could not be loaded. `--json` prints JSON, `--timeout` sets the wait per answer.

## With pytest

```toml
[tool.pytest.ini_options]
mcp_command = "python server.py"
mcp_inputs = "inputs.json"    # optional
```

```python
def test_server(mcp_checks):
    pass  # fails when any check fails


def test_add(mcp_client):
    result = mcp_client.call("add", {"a": 2, "b": 3})
    assert result["content"][0]["text"] == "5"
```

## Limits

- stdio only, no HTTP servers yet. It uses the `initialize` handshake with protocol version 2025-06-18.
- Made-up inputs fit the schema but may mean nothing to your tool. An error result is accepted for them. Use `--inputs` for real values.
- Schemas with `pattern` or `allOf` need your own input.
- Resources and prompts are not checked.

## License

MIT
