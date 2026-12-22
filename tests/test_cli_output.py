import io
import itertools
import json
import re
import shutil
from pathlib import Path

from toolgate import cli, engine

DATA = Path(__file__).parent / "data"
GATE = str(DATA / "gate.yaml")
SOLO = str(DATA / "solo.yaml")
FX_OK = DATA / "fx_ok"


def run(capsys, argv, stdin=None):
    import sys

    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def check(monkeypatch, capsys, call, rules=GATE):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(call)))
    code = cli.main(["check", "--rules", rules])
    out = capsys.readouterr()
    return code, out.out, out.err


# --- check ---------------------------------------------------------------


def test_allow_line(monkeypatch, capsys):
    code, out, err = check(monkeypatch, capsys, {"tool": "shell", "input": {"command": "ls"}})
    assert (code, err) == (0, "")
    assert out == '{"decision":"allow","rule_id":null,"message":"no rule matched","cite":null}\n'


def test_block_line_and_stderr(monkeypatch, capsys):
    code, out, err = check(monkeypatch, capsys, {"tool": "shell", "input": {"command": "rm a"}})
    assert code == 2
    assert out == (
        '{"decision":"block","rule_id":"never-delete","message":"Deleting files is blocked.",'
        '"cite":"docs/rules.md#never-delete"}\n'
    )
    assert err == "toolgate: blocked by never-delete: Deleting files is blocked. (docs/rules.md#never-delete)\n"


def test_warn_line(monkeypatch, capsys):
    code, out, err = check(monkeypatch, capsys, {"tool": "shell", "input": {"command": "truncate x"}})
    assert (code, err) == (0, "")
    assert json.loads(out) == {
        "decision": "warn",
        "rule_id": "never-truncate",
        "message": "Truncating a file loses data.",
        "cite": None,
    }


def test_over_cap_decision(monkeypatch, capsys):
    call = {"tool": "shell", "input": {"command": "a" * 50_001}}
    code, out, err = check(monkeypatch, capsys, call)
    assert code == 2
    assert out == (
        '{"decision":"block","rule_id":"input-cap",'
        '"message":"input over cap, too large to evaluate","cite":null}\n'
    )
    assert "toolgate: blocked by input-cap: input over cap, too large to evaluate\n" in err
    assert all(line.startswith("toolgate:") for line in err.splitlines())


def test_rule_failure_lines(monkeypatch, capsys):
    real = engine._rule_matches

    def fake(rule, *args):
        if rule.id == "never-delete":
            raise ValueError("boom")
        return real(rule, *args)

    monkeypatch.setattr(engine, "_rule_matches", fake)
    code, _out, err = check(monkeypatch, capsys, {"tool": "shell", "input": {"command": "ls"}})
    assert code == 2
    assert err.splitlines()[0] == (
        "toolgate: warning: rule never-delete failed (ValueError); blocking (fail closed)"
    )

    monkeypatch.setattr(
        engine, "_rule_matches", lambda rule, *a: (_ for _ in ()).throw(ValueError("boom"))
    )
    code, out, err = check(
        monkeypatch, capsys, {"tool": "shell", "input": {"command": "truncate x"}}, rules=str(DATA / "warn_only.yaml")
    )
    assert code == 0
    assert "toolgate: warning: rule never-truncate failed (ValueError); skipping (fail open)\n" in err


def test_bad_yaml_line_names_file(monkeypatch, capsys):
    path = str(DATA / "bad_yaml.yaml")
    code, out, err = check(monkeypatch, capsys, {"tool": "x", "input": {}}, rules=path)
    assert code == 2 and out == ""
    assert re.fullmatch(re.escape(f"toolgate: error: {path} line 3: ") + r"[^\n]+\n", err)


def test_rule_error_names_line(monkeypatch, capsys):
    path = str(DATA / "partial.yaml")
    code, out, err = check(monkeypatch, capsys, {"tool": "x", "input": {}}, rules=path)
    assert code == 2 and out == ""
    assert err.startswith(f"toolgate: error: {path} line 7: unknown action")


# --- test ----------------------------------------------------------------


def test_table_all_pass(capsys):
    code, out, err = run(capsys, ["test", "--rules", GATE, "--fixtures", str(FX_OK)])
    assert (code, err) == (0, "")
    assert out == (
        "never-delete   fire 2/2  quiet 2/2  ok\n"
        "never-truncate fire 2/2  quiet 2/2  ok\n"
        "2 rules, 0 failures\n"
    )


def test_table_singular_rule(capsys):
    code, out, _err = run(capsys, ["test", "--rules", SOLO, "--fixtures", str(FX_OK)])
    assert code == 0
    assert out == "never-delete fire 2/2  quiet 2/2  ok\n1 rule, 0 failures\n"


def test_failing_fixture_singular(capsys, tmp_path):
    fx = tmp_path / "fx"
    shutil.copytree(FX_OK, fx)
    (fx / "never-delete" / "fire" / "02.json").write_text(
        '{"tool": "shell", "input": {"command": "ls"}}\n', encoding="utf-8"
    )
    code, out, _err = run(capsys, ["test", "--rules", GATE, "--fixtures", str(fx)])
    assert code == 1
    assert out == (
        "never-delete   fire 1/2  quiet 2/2  FAIL\n"
        "never-truncate fire 2/2  quiet 2/2  ok\n"
        "FAIL never-delete fire 02.json: expected block, got allow\n"
        "2 rules, 1 failure\n"
    )


def test_failing_fixtures_plural(capsys, tmp_path):
    fx = tmp_path / "fx"
    shutil.copytree(FX_OK, fx)
    (fx / "never-delete" / "quiet" / "01.json").write_text(
        '{"tool": "shell", "input": {"command": "rm x"}}\n', encoding="utf-8"
    )
    (fx / "never-truncate" / "fire" / "01.json").write_text(
        '{"tool": "shell", "input": {"command": "ls"}}\n', encoding="utf-8"
    )
    code, out, _err = run(capsys, ["test", "--rules", GATE, "--fixtures", str(fx)])
    assert code == 1
    assert "FAIL never-delete quiet 01.json: expected allow, got block\n" in out
    assert "FAIL never-truncate fire 01.json: expected warn, got allow\n" in out
    assert out.endswith("2 rules, 2 failures\n")


def test_too_few_fixtures(capsys, tmp_path):
    fx = tmp_path / "fx"
    shutil.copytree(FX_OK, fx)
    (fx / "never-truncate" / "quiet" / "02.json").unlink()
    code, out, _err = run(capsys, ["test", "--rules", GATE, "--fixtures", str(fx)])
    assert code == 1
    assert out == (
        "never-delete   fire 2/2  quiet 2/2  ok\n"
        "never-truncate fire 2/2  quiet 1/1  FAIL\n"
        "FAIL never-truncate: 3 fixtures, needs at least 4 (2 fire, 2 quiet)\n"
        "2 rules, 1 failure\n"
    )


def test_missing_fixtures_folder(capsys, tmp_path):
    missing = str(tmp_path / "nope")
    code, out, err = run(capsys, ["test", "--rules", GATE, "--fixtures", missing])
    assert code == 2
    assert out == ""
    assert err == f"toolgate: error: fixtures folder not found: {missing}\n"


def test_wide_id_widens_table(capsys, tmp_path):
    rules = tmp_path / "r.yaml"
    rules.write_text(
        "rules:\n  - id: a-rather-long-rule-name-here\n    match:\n"
        "      command_pattern: 'zzz'\n    action: block\n    message: m\n",
        encoding="utf-8",
    )
    code, out, _err = run(capsys, ["test", "--rules", str(rules), "--fixtures", str(FX_OK)])
    assert code == 1
    assert out.startswith("a-rather-long-rule-name-here fire 0/0  quiet 0/0  FAIL\n")
    assert "FAIL a-rather-long-rule-name-here: 0 fixtures, needs at least 4 (2 fire, 2 quiet)\n" in out
    assert out.endswith("1 rule, 1 failure\n")


def test_test_bad_rules_exit_2(capsys):
    code, out, err = run(capsys, ["test", "--rules", str(DATA / "missing.yaml"), "--fixtures", str(FX_OK)])
    assert code == 2 and out == ""
    assert err == f"toolgate: error: rules file not found: {DATA / 'missing.yaml'}\n"


# --- bench ---------------------------------------------------------------


def test_bench_layout(capsys):
    code, out, err = run(capsys, ["bench", "--calls", "1200", "--rules", GATE])
    assert code == 0
    lines = out.splitlines()
    assert lines[0] == "toolgate bench 0.2.0"
    assert lines[1] == "decision latency over 1,200 calls"
    assert re.fullmatch(r"  p50  \d+\.\d\d ms", lines[2])
    assert re.fullmatch(r"  p95  \d+\.\d\d ms", lines[3])
    assert lines[4] == "slowest input tried, whole pack, one input of 49,999 characters"
    assert re.fullmatch(r"  reading the command  \d+\.\d ms", lines[5])
    assert re.fullmatch(r"  checking the rules   \d+\.\d ms", lines[6])
    parts = [float(lines[i].split()[3]) for i in (5, 6)]
    assert f"{sum(parts):.1f}" == lines[7].split()[1]
    names = "|".join(name for name, _ in cli._worst_case_inputs(49_999))
    assert re.fullmatch(rf"  total {{16}}\d+\.\d ms \(input: (?:{names})\)", lines[7])
    assert re.fullmatch(r"slowest pattern: never-(?:delete|truncate) \d+\.\d ms \(limit 5 ms\)", lines[8])
    assert re.fullmatch(r"machine: .+, Python \d+\.\d+\.\d+", lines[9])
    assert len(lines) == 10
    # The deeply nested input also makes the engine say that it skipped the warn rule.
    assert all(
        line.startswith("toolgate: warning: ") and ("5 ms limit" in line or "nested too deep" in line)
        for line in err.splitlines()
    )


def test_bench_warns_at_limit(capsys, monkeypatch):
    ticks = itertools.count(0, 6_000_000)
    monkeypatch.setattr(cli.time, "perf_counter", lambda: next(ticks) / 1e9)
    code, _out, err = run(capsys, ["bench", "--calls", "5", "--rules", SOLO])
    assert code == 0
    assert err == "toolgate: warning: never-delete is at or over the 5 ms limit\n"


def test_bench_worst_case_inputs():
    inputs = dict(cli._worst_case_inputs(49_999))
    assert list(inputs) == [
        "many short commands", "many pipes", "many backticks", "open parentheses",
        "one long word", "many home paths", "deep nesting", "many here-documents",
        "spaced parentheses", "pipes and backticks",
    ]
    assert {len(text) for text in inputs.values()} == {49_999}
    assert 6_000 <= len(set(inputs["many short commands"].split(";"))) <= 7_000


def test_bench_with_no_rules(capsys, monkeypatch):
    monkeypatch.setattr(cli, "load_rules", lambda path: [])
    code, out, err = run(capsys, ["bench", "--calls", "12"])
    assert (code, err) == (0, "")
    assert "slowest pattern: none (no rules)\n" in out


# --- version, help, usage ------------------------------------------------


def test_version(capsys):
    code, out, _err = run(capsys, ["--version"])
    assert (code, out) == (0, "toolgate 0.2.0\n")


def test_help_for_program_and_each_verb(capsys):
    for argv in (["--help"], ["check", "--help"], ["test", "--help"], ["bench", "--help"]):
        code, out, _err = run(capsys, argv)
        assert code == 0
        assert out.startswith("usage: toolgate")


def test_usage_errors_exit_2(capsys):
    for argv in ([], ["nope"], ["bench", "--calls", "x"], ["test", "--wat"]):
        code, out, err = run(capsys, argv)
        assert code == 2
        assert out == ""
        assert all(line.startswith("toolgate:") for line in err.splitlines())
