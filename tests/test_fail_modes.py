from pathlib import Path

from toolgate import engine
from toolgate.engine import decide, load_rules

DATA = Path(__file__).parent / "data"
RULES = {r.id: r for r in load_rules(DATA / "order.yaml")}


def bash(command):
    return {"tool": "Bash", "input": {"command": command}}


def _break(monkeypatch, rule_id, exc):
    real = engine._rule_matches

    def fake(rule, *args):
        if rule.id == rule_id:
            raise exc
        return real(rule, *args)

    monkeypatch.setattr(engine, "_rule_matches", fake)


def test_block_rule_fails_closed(monkeypatch, capsys):
    _break(monkeypatch, "block-one", RuntimeError("boom"))
    d = decide(bash("nothing here"), [RULES["block-one"]])
    assert d.decision == "block"
    assert d.rule_id == "block-one"
    assert d.message == "rule failed, blocked to be safe"
    assert capsys.readouterr().err == (
        "toolgate: warning: rule block-one failed (RuntimeError); blocking (fail closed)\n"
    )


def test_warn_rule_fails_open(monkeypatch, capsys):
    _break(monkeypatch, "warn-first", ValueError("boom"))
    d = decide(bash("nothing here"), [RULES["warn-first"]])
    assert d.decision == "allow"
    assert capsys.readouterr().err == (
        "toolgate: warning: rule warn-first failed (ValueError); skipping (fail open)\n"
    )


def test_failed_warn_does_not_hide_a_later_block(monkeypatch, capsys):
    _break(monkeypatch, "warn-first", ValueError("boom"))
    d = decide(bash("danger"), [RULES["warn-first"], RULES["block-one"]])
    assert (d.decision, d.rule_id) == ("block", "block-one")
    assert capsys.readouterr().err.count("warn-first") == 1
