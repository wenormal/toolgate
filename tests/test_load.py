from pathlib import Path

import pytest

from toolgate.engine import load_rules
from toolgate.types import Rule, RuleLoadError

DATA = Path(__file__).parent / "data"


def test_clean_file_loads_as_rules():
    rules = load_rules(DATA / "clean.yaml")
    assert [r.id for r in rules] == ["no-force-push", "warn-env-write", "rm-home"]
    assert all(isinstance(r, Rule) for r in rules)
    assert rules[0].tools == ("Bash",)
    assert rules[0].action == "block"
    assert rules[1].cite is None
    assert rules[2].match["command_pattern_all"][0] == r"\brm\b"


def test_missing_file_raises():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "does_not_exist.yaml")
    assert "does_not_exist.yaml" in err.value.file


def test_bad_yaml_raises():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "bad_yaml.yaml")
    assert err.value.file.endswith("bad_yaml.yaml")
    assert "YAML" in err.value.reason


def test_missing_id_raises():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "missing_id.yaml")
    assert "id" in err.value.reason


def test_unknown_action_names_rule():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "unknown_action.yaml")
    assert err.value.rule_id == "bad-action"
    assert "action" in err.value.reason


def test_unknown_match_key_names_rule():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "unknown_match_key.yaml")
    assert err.value.rule_id == "bad-key"
    assert "command_regex" in err.value.reason


def test_uncompilable_regex_names_rule():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "bad_regex.yaml")
    assert err.value.rule_id == "bad-regex"
    assert "compile" in err.value.reason


def test_no_partial_rule_set():
    # The first rule is fine, the second is bad: nothing is returned.
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "partial.yaml")
    assert err.value.rule_id == "bad-second"


def test_duplicate_id_raises():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "duplicate_id.yaml")
    assert err.value.rule_id == "dup"


def test_error_text_names_file_and_rule():
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / "unknown_action.yaml")
    text = str(err.value)
    assert "unknown_action.yaml" in text
    assert "bad-action" in text
