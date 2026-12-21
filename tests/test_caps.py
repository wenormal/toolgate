from pathlib import Path

from toolgate.engine import decide, load_rules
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
