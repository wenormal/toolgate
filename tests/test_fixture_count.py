"""Every rule in the default pack needs at least 6 fire and 6 quiet fixtures,
and every rule that covers file tools needs 2 fire fixtures with only a path."""

import json
from pathlib import Path

import pytest

from toolgate.engine import load_rules

ROOT = Path(__file__).resolve().parent.parent
RULES = load_rules(ROOT / "toolgate" / "rules" / "default.yaml")
FIXTURES = ROOT / "tests" / "fixtures"


def test_pack_has_six_rules():
    assert len(RULES) == 6


@pytest.mark.parametrize("kind", ["fire", "quiet"])
@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.id)
def test_rule_has_enough_fixtures(rule, kind):
    found = list((FIXTURES / rule.id / kind).glob("*.json"))
    assert len(found) >= 6, f"{rule.id} has {len(found)} {kind} fixtures, needs at least 6"


@pytest.mark.parametrize("rule_id", [r.id for r in RULES if r.id != "never-truncate"])
def test_rule_has_path_only_fire_fixtures(rule_id):
    calls = [json.loads(p.read_text(encoding="utf-8")) for p in (FIXTURES / rule_id / "fire").glob("*.json")]
    paths = [c for c in calls if "command" not in c["input"]]
    assert len(paths) >= 2, f"{rule_id} has {len(paths)} path-only fire fixtures, needs at least 2"


def test_no_fixture_folder_without_a_rule():
    ids = {r.id for r in RULES}
    extra = {p.name for p in FIXTURES.iterdir() if p.is_dir()} - ids
    assert not extra, f"fixture folders with no rule: {sorted(extra)}"


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.id)
def test_rule_names_its_source(rule):
    assert rule.cite == f"docs/rules.md#{rule.id}"
    section = (ROOT / "docs" / "rules.md").read_text(encoding="utf-8")
    assert f"## {rule.id}\n" in section
