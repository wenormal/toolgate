from pathlib import Path

import pytest

from toolgate.engine import lint_regex, load_rules
from toolgate.types import RuleLoadError

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize(
    "name, rule_id",
    [
        ("nested_quantifier.yaml", "nested-plus"),
        ("overlap_alternation.yaml", "overlap-alt"),
        ("nested_in_all.yaml", "nested-in-all"),
    ],
)
def test_nested_quantifier_rejected_with_file_rule_and_reason(name, rule_id):
    with pytest.raises(RuleLoadError) as err:
        load_rules(DATA / name)
    assert err.value.file.endswith(name)
    assert err.value.rule_id == rule_id
    assert "quantifier" in err.value.reason or "alternation" in err.value.reason


def test_clean_file_loads():
    assert len(load_rules(DATA / "clean.yaml")) == 3


@pytest.mark.parametrize(
    "pattern",
    [
        r"(a+)+",
        r"(?:a*)*",
        r"(a|a)*",
        r"(a|ab)+",
        r"(?:\w+\s?)+$",
        r"(?:x(?:a|ab))*",
        r"((a+)b)*",
        r"(?i)(a|A)*",
    ],
)
def test_risky_patterns_flagged(pattern):
    assert lint_regex(pattern) is not None


@pytest.mark.parametrize(
    "pattern",
    [
        r"git\s+push\s+.*--force",
        r"(?:~|\$HOME|\$\{HOME\})",
        r"/(?:home|Users)/[^/]+",
        r"(?:rm|mv)\s+-rf",
        r"(?:ab)+",
        r"(a|b)*",
        r"(?:a?b)?",
        r"(?:foo)?bar+",
    ],
)
def test_safe_patterns_pass(pattern):
    assert lint_regex(pattern) is None


def test_uncompilable_pattern_reports_reason():
    assert "compile" in lint_regex("(oops")
