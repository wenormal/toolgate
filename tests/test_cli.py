import io
import json
from pathlib import Path

import pytest

from toolgate import cli

DATA = Path(__file__).parent / "data"
CLEAN = str(DATA / "clean.yaml")

ALLOW = {"tool": "shell", "input": {"command": "ls"}}
WARN = {"tool": "Edit", "input": {"path": "$HOME/app/.env"}}
BLOCK = {"tool": "Bash", "input": {"command": "git push --force origin main"}}


def run_check(monkeypatch, capsys, stdin, rules=CLEAN):
    if not isinstance(stdin, str):
        stdin = json.dumps(stdin)
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    code = cli.main(["check", "--rules", rules])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_exit_codes(monkeypatch, capsys):
    keys = ["decision", "rule_id", "message", "cite"]
    for call, want_code, want_decision in [(ALLOW, 0, "allow"), (WARN, 0, "warn"), (BLOCK, 2, "block")]:
        code, out, _err = run_check(monkeypatch, capsys, call)
        assert code == want_code
        assert out.count("\n") == 1
        body = json.loads(out)
        assert list(body) == keys
        assert body["decision"] == want_decision


@pytest.mark.parametrize(
    "stdin, rules, expect",
    [
        ("", CLEAN, "toolgate: error: no input. Pipe a JSON tool call on stdin.\n"),
        ("   \n", CLEAN, "toolgate: error: no input. Pipe a JSON tool call on stdin.\n"),
        ("{not json", CLEAN, "toolgate: error: input is not valid JSON: "),
        ('{"tool": "shell"}', CLEAN, 'toolgate: error: input needs a "tool" and an "input" field\n'),
        ("[1, 2]", CLEAN, 'toolgate: error: input needs a "tool" and an "input" field\n'),
        (json.dumps(ALLOW), str(DATA / "nope.yaml"), "toolgate: error: rules file not found: "),
        (json.dumps(ALLOW), str(DATA / "bad_yaml.yaml"), "toolgate: error: " + str(DATA / "bad_yaml.yaml") + " line 3: "),
        (json.dumps(ALLOW), str(DATA / "missing_id.yaml"), "toolgate: error: " + str(DATA / "missing_id.yaml") + " line 2: "),
        (
            json.dumps(ALLOW),
            str(DATA / "nested_quantifier.yaml"),
            "toolgate: error: " + str(DATA / "nested_quantifier.yaml") + " rule nested-plus: nested quantifier in command_pattern\n",
        ),
    ],
)
def test_error_exits_2(monkeypatch, capsys, stdin, rules, expect):
    code, out, err = run_check(monkeypatch, capsys, stdin, rules)
    assert code == 2
    assert out == ""
    assert err.startswith(expect)
    assert err.count("\n") == 1
    assert "Traceback" not in err


def test_injected_exception_exits_2(monkeypatch, capsys):
    def boom(call, rules):
        raise ValueError("boom")

    monkeypatch.setattr(cli, "decide", boom)
    code, out, err = run_check(monkeypatch, capsys, ALLOW)
    assert code == 2
    assert out == ""
    assert err == "toolgate: error: internal error: ValueError: boom\n"


def test_never_exits_1(monkeypatch, capsys):
    for stdin in ["", "x", json.dumps(ALLOW), json.dumps(BLOCK)]:
        code, _out, _err = run_check(monkeypatch, capsys, stdin)
        assert code in (0, 2)
