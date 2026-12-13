import sys
from pathlib import Path

import pytest

from mcp_server_test import Client, ProtocolError, run_checks
from mcp_server_test.schema import CannotBuild, example, problems

SERVER = [sys.executable, str(Path(__file__).parent.parent / "examples/server.py")]


def run(*options, **settings):
    with Client([*SERVER, *options]) as client:
        return {check.name: check for check in run_checks(client, **settings)}


def test_good_server():
    checks = run()
    assert {c.status for c in checks.values()} == {"pass", "skip"}
    assert checks["add: without a"].status == "pass"
    assert checks["delete_all: calls"].status == "skip"


def test_broken_server():
    failed = {name for name, check in run("--broken").items() if check.status == "fail"}
    assert failed == {"add: without a", "add: with an object as a", "bad: schema", "clean stdout"}


def test_call_all_and_inputs():
    assert "delete_all was called" in run(call_all=True)["delete_all"].detail
    assert run(inputs={"add": {"a": "x"}})["add: valid input"].status == "fail"
    assert run(inputs={"nope": {}})["nope: calls"].status == "fail"


def test_dead_and_silent_servers():
    for code, message in (("import sys; sys.exit('no config')", "no config"), ("input(); input()", "within")):
        with Client([sys.executable, "-c", code], timeout=0.5) as client:
            with pytest.raises(ProtocolError):
                client.start()
            client._threads[1].join(0.2)
        with Client([sys.executable, "-c", code], timeout=0.5) as client:
            assert run_checks(client)[0].status == "fail", message


def test_schema():
    assert problems({"type": "object"}) == []
    assert (
        len(problems({"type": "object", "properties": {"a": {"type": "text"}, "b": {"pattern": "("}}})) == 2
    )
    assert problems(None) and problems({"type": "string"})
    ref = {"type": "object", "required": ["p"], "properties": {"p": {"$ref": "#/$defs/p"}}}
    assert example({**ref, "$defs": {"p": {"type": "integer", "minimum": 5}}}) == {"p": 5}
    assert example({"type": "string", "minLength": 9}) == "examplexx"
    for schema in ({**ref, "$defs": {"p": {"$ref": "#/$defs/p"}}}, {"type": "string", "pattern": "^a"}):
        with pytest.raises(CannotBuild):
            example(schema)
