import time
from pathlib import Path

import pytest

from toolgate import engine
from toolgate.engine import decide, load_rules
from toolgate.normalize import split_command
from toolgate.shell import NestedTooDeep
from toolgate.types import INPUT_CAP, OVER_CAP_REASON, Decision

DATA = Path(__file__).parent / "data"
RULES = load_rules(DATA / "clean.yaml")


def test_over_cap_blocks(capsys):
    call = {"tool": "Bash", "input": {"command": "a" * (INPUT_CAP + 1)}}
    d = decide(call, [r for r in RULES if r.action == "block"])
    assert d == Decision("block", "input-cap", OVER_CAP_REASON, None)
    assert capsys.readouterr().err == ""


def test_at_cap_is_evaluated():
    call = {"tool": "Bash", "input": {"command": "a" * INPUT_CAP}}
    assert decide(call, RULES).decision == "allow"


def test_over_cap_path_field_blocks():
    call = {"tool": "Write", "input": {"file_path": "/" + "a" * INPUT_CAP}}
    assert decide(call, RULES).rule_id == "input-cap"


def test_warn_rule_skips_with_one_log_line(capsys):
    assert [r.action for r in RULES].count("warn") == 1
    call = {"tool": "Bash", "input": {"command": "a" * (INPUT_CAP + 1)}}
    d = decide(call, RULES)
    assert d.rule_id == "input-cap"
    lines = capsys.readouterr().err.splitlines()
    assert lines == ["toolgate: warning: input over cap; skipped 1 warn rule(s)"]


def test_expansion_after_folding_is_capped():
    # U+FDFA folds to 18 characters under NFKC.
    call = {"tool": "Bash", "input": {"command": "ﷺ" * 3000}}
    assert decide(call, RULES).rule_id == "input-cap"


@pytest.mark.parametrize(
    "command",
    ["$(" * 24999 + "x", '"$(' * 16000, "$(`" * 16000, "$($($($($($(ls))))))"],
    ids=["openers", "quoted", "ticks", "six-levels"],
)
def test_old_rules_block_deep_nesting_quickly(command):
    start = time.process_time()
    d = decide({"tool": "Bash", "input": {"command": command}}, RULES)
    assert time.process_time() - start < 1
    assert (d.decision, d.rule_id) == ("block", "input-nesting")


def test_old_splitter_reads_as_deep_as_the_parser():
    assert "rm x" in split_command("$($($($($(rm x)))))")
    with pytest.raises(NestedTooDeep):
        split_command("$($($($($($(rm x))))))")


def test_splitter_runs_only_for_the_old_command_keys(monkeypatch):
    monkeypatch.setattr(engine, "split_command", lambda text: pytest.fail("split"))
    pack = load_rules(Path(__file__).parent.parent / "toolgate" / "rules" / "default.yaml")
    assert decide({"tool": "Bash", "input": {"command": "ls; pwd"}}, pack).decision == "allow"


@pytest.mark.parametrize("broken", ["normalize", "split_command", "parse_commands"])
def test_a_failure_while_preparing_is_charged_to_the_rules(monkeypatch, broken):
    def fail(*args):
        raise RecursionError("boom")

    monkeypatch.setattr(engine, broken, fail)
    rules = RULES + load_rules(Path(__file__).parent.parent / "toolgate" / "rules" / "default.yaml")
    assert decide({"tool": "Bash", "input": {"command": "ls"}}, rules).decision == "block"
