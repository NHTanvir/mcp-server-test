"""A small MCP client for servers that talk over stdio."""

import json
import queue
import subprocess
import threading
import time
from collections import deque
from typing import Any

PROTOCOL = "2025-06-18"


class ProtocolError(RuntimeError):
    """The server broke the protocol, stopped, or did not answer in time."""


class RpcError(RuntimeError):
    def __init__(self, error: Any) -> None:
        self.error = error
        super().__init__(str(error))

    @property
    def well_formed(self) -> bool:
        error = self.error
        return (
            isinstance(error, dict)
            and type(error.get("code")) is int
            and isinstance(error.get("message"), str)
        )


class Client:
    def __init__(self, command: list[str], timeout: float = 10, env: dict[str, str] | None = None) -> None:
        self.timeout = timeout
        self.noise: list[str] = []  # stdout lines that are not JSON-RPC
        self.stderr: deque[str] = deque(maxlen=20)
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._id = 0
        self._process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self._threads = [
            threading.Thread(target=target, daemon=True) for target in (self._read, self._read_errors)
        ]
        for thread in self._threads:
            thread.start()

    def _read(self) -> None:
        for line in self._process.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _read_errors(self) -> None:
        for line in self._process.stderr:
            self.stderr.append(line.rstrip())

    def _send(self, message: dict[str, Any]) -> None:
        try:
            self._process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            self._process.stdin.flush()
        except (OSError, ValueError) as error:
            raise ProtocolError(self._stopped()) from error

    def _stopped(self) -> str:
        last = f", last stderr line: {self.stderr[-1]}" if self.stderr else ""
        return f"the server stopped{last}"

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"method": method, "params": params or {}})

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._id += 1
        self._send({"id": self._id, "method": method, "params": params or {}})
        end = time.monotonic() + self.timeout
        while True:
            try:
                line = self._lines.get(timeout=max(0, end - time.monotonic()))
            except queue.Empty:
                raise ProtocolError(f"no answer to {method} within {self.timeout:g} seconds") from None
            if line is None:
                self._lines.put(None)
                raise ProtocolError(self._stopped())
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                message = None
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                self.noise.append(line.strip()[:200])
            elif "method" in message:
                if "id" in message:  # the server asks us something
                    known = {"result": {}} if message["method"] == "ping" else None
                    self._send(
                        {
                            "id": message["id"],
                            **(known or {"error": {"code": -32601, "message": "unsupported"}}),
                        }
                    )
            elif message.get("id") == self._id:
                if "error" in message:
                    raise RpcError(message["error"])
                if not isinstance(message.get("result"), dict):
                    raise ProtocolError(f"the result of {method} is not an object")
                return message["result"]

    def start(self) -> dict[str, Any]:
        info = {"name": "mcp-server-test", "version": "0.1.0"}
        result = self.request(
            "initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": info}
        )
        self.notify("notifications/initialized")
        return result

    def tools(self) -> list[Any]:
        found: list[Any] = []
        params: dict[str, Any] = {}
        for _ in range(100):
            result = self.request("tools/list", params)
            if not isinstance(result.get("tools"), list):
                raise ProtocolError("tools/list has no list called tools")
            found += result["tools"]
            if not result.get("nextCursor"):
                return found
            params = {"cursor": result["nextCursor"]}
        raise ProtocolError("tools/list never ends")

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments})

    def close(self) -> None:
        for action in (self._process.stdin.close, self._process.terminate, self._process.kill):
            try:
                action()
            except OSError:
                pass
            try:
                self._process.wait(2)
                break
            except subprocess.TimeoutExpired:
                continue
        for thread in self._threads:
            thread.join(1)
        self._process.stdout.close()
        self._process.stderr.close()

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
