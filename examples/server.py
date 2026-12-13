"""A tiny MCP server without dependencies. `--broken` adds typical mistakes."""

import json
import sys

BROKEN = "--broken" in sys.argv
ADD = {
    "name": "add",
    "description": "Add two numbers",
    "inputSchema": {
        "type": "object",
        "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
        "required": ["a", "b"],
    },
    "annotations": {"readOnlyHint": True},
}
DELETE = {"name": "delete_all", "description": "Delete everything", "inputSchema": {"type": "object"}}
BAD = {"name": "bad", "inputSchema": {"type": "object", "properties": {}, "required": ["x"]}}


def call(params):
    name, arguments = params["name"], params.get("arguments", {})
    if name == "delete_all":
        sys.exit("delete_all was called")
    if name != "add":
        raise ValueError(f"unknown tool {name}")
    if not BROKEN and not all(isinstance(arguments.get(key), (int, float)) for key in "ab"):
        return {"content": [{"type": "text", "text": "a and b must be numbers"}], "isError": True}
    total = sum(value for value in arguments.values() if isinstance(value, (int, float)))
    return {"content": [{"type": "text", "text": str(total)}]}


if BROKEN:
    print("Server started!", flush=True)
for line in sys.stdin:
    request = json.loads(line)
    if "id" not in request:
        continue
    answer = {"jsonrpc": "2.0", "id": request["id"]}
    try:
        if request["method"] == "initialize":
            info = {"name": "example", "version": "1.0.0"}
            answer["result"] = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": info,
            }
        elif request["method"] == "tools/list":
            answer["result"] = {"tools": [ADD, DELETE, BAD] if BROKEN else [ADD, DELETE]}
        else:
            answer["result"] = call(request["params"])
    except ValueError as error:
        answer["error"] = {"code": -32602, "message": str(error)}
    print(json.dumps(answer), flush=True)
