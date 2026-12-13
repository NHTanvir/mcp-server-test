import json
import os
import subprocess
import sys
from pathlib import Path

from mcp_server_test.cli import main

ROOT = Path(__file__).parent.parent
SERVER = [sys.executable, str(ROOT / "examples/server.py")]


def test_text_json_and_exit_codes(capsys, tmp_path):
    assert main(["--", *SERVER]) == 0
    assert "SKIP  delete_all: calls: not marked read-only" in capsys.readouterr().out
    assert main(["--json", "--", *SERVER, "--broken"]) == 1
    assert {check["status"] for check in json.loads(capsys.readouterr().out)} == {"pass", "fail", "skip"}
    assert main(["no-such-program-x"]) == 2
    (tmp_path / "in.json").write_text("[]")
    assert main(["--inputs", str(tmp_path / "in.json"), "--", *SERVER]) == 2


def test_pytest_plugin(tmp_path):
    (tmp_path / "test_it.py").write_text(
        "def test_checks(mcp_checks):\n    assert mcp_checks\n\n"
        "def test_call(mcp_client):\n    assert mcp_client.call('add', {'a': 2, 'b': 3})['content'][0]['text'] == '5'\n"
    )
    for option, expected in (("", "2 passed"), (" --broken", "1 passed, 1 error")):
        command = f"'{SERVER[0]}' '{SERVER[1]}'{option}"
        arguments = ["-m", "pytest", "-p", "mcp_server_test.plugin", "--mcp-command", command, str(tmp_path)]
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        done = subprocess.run(
            [sys.executable, *arguments], capture_output=True, text=True, env=env, cwd=tmp_path
        )
        assert expected in done.stdout, done.stdout + done.stderr
