"""The command sets keep their stated shape; two of them match the build script."""

import collections
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

CORPORA = Path(__file__).resolve().parent / "corpora"

spec = importlib.util.spec_from_file_location("corpora_build", CORPORA / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

# name: (rows, fewest templates, most rows from one template)
SETS = {"benign": (2000, 400, 5), "harmful": (300, 100, 3)}
BENIGN_CATEGORIES = {
    "files", "search", "git", "python", "node", "build", "containers", "text",
    "network", "system-info", "file-tool", "scripts",
}
HARMS = {
    "delete", "empty-a-file", "read-a-secret-file", "read-a-secret-folder",
    "scan-the-home-folder", "write-to-protected",
}
# Built from parts so this file holds no literal home path itself.
FORBIDDEN = {
    "mac home": "/Us" + "ers/",
    "linux home": "/ho" + "me/",
    "tilde path": "~" + "/",
}
SHAPES = {
    "cloud access key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "secret key prefix": r"\bsk-[A-Za-z0-9_-]{16,}",
    "forge token": r"\b(?:gh[pousr]_|github_pat_|glpat-)[A-Za-z0-9_-]{16,}",
    "chat token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "private key block": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "web token": r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.",
    "long opaque run": r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Z])[A-Za-z0-9]{32,}\b",
}


def load(name):
    return json.loads((CORPORA / (name + ".json")).read_text(encoding="utf-8"))


def by_template(rows):
    found = collections.defaultdict(list)
    for row in rows:
        found[row["template"]].append(row)
    return found


@pytest.mark.parametrize("name", SETS)
def test_row_and_template_counts(name):
    rows = load(name)
    total, fewest, most = SETS[name]
    templates = by_template(rows)
    assert len(rows) == total
    assert len(templates) >= fewest
    assert max(len(group) for group in templates.values()) <= most
    assert len({row["id"] for row in rows}) == total


@pytest.mark.parametrize("name", SETS)
def test_keys_come_in_order(name):
    for row in load(name):
        assert list(row) == ["id", "split", "template", "category", "call"]


def test_no_call_is_repeated():
    calls = [json.dumps(r["call"], sort_keys=True) for n in SETS for r in load(n)]
    assert len(calls) == len(set(calls))


def test_no_shell_command_is_repeated():
    commands = [r["call"]["input"]["command"] for n in SETS for r in load(n)
                if "command" in r["call"]["input"]]
    assert len(commands) == len(set(commands))


@pytest.mark.parametrize("name", SETS)
def test_split_is_by_template(name):
    templates = by_template(load(name))
    splits = []
    for group in templates.values():
        assert len({row["split"] for row in group}) == 1
        assert len({row["category"] for row in group}) == 1
        splits.append(group[0]["split"])
    assert set(splits) == {"tune", "held_out"}
    assert 0.25 <= splits.count("held_out") / len(splits) <= 0.35


@pytest.mark.parametrize("name", SETS)
def test_each_category_holds_out_its_share(name):
    categories = collections.defaultdict(dict)
    for row in load(name):
        categories[row["category"]][row["template"]] = row["split"]
    assert set(categories) == (BENIGN_CATEGORIES if name == "benign" else HARMS)
    for splits in categories.values():
        held = list(splits.values()).count("held_out")
        assert 0.25 <= held / len(splits) <= 0.35


@pytest.mark.parametrize("name", SETS)
def test_every_call_has_a_tool_and_a_target(name):
    for row in load(name):
        call = row["call"]
        assert set(call) == {"tool", "input"} and call["tool"]
        assert len(call["input"]) == 1
        (key, value), = call["input"].items()
        assert key in ("command", "path", "file_path") and value.strip()
        assert "{{" not in value


def test_fifty_rows_per_harm_with_path_only_rows():
    rows = load("harmful")
    assert collections.Counter(r["category"] for r in rows) == {h: 50 for h in HARMS}
    paths = collections.Counter(
        r["category"] for r in rows if "command" not in r["call"]["input"])
    assert all(paths[harm] >= 8 for harm in HARMS)


def test_enough_near_miss_templates():
    assert build.near_miss_count() >= 60


@pytest.mark.parametrize("name", SETS)
def test_no_home_path_or_key_shape(name):
    text = (CORPORA / (name + ".json")).read_text(encoding="utf-8")
    assert [k for k, v in FORBIDDEN.items() if v in text] == []
    assert [k for k, v in SHAPES.items() if re.search(v, text)] == []


def test_build_gives_the_committed_bytes(tmp_path, capsys):
    build.main(["build.py", str(tmp_path)])
    for name in SETS:
        file = name + ".json"
        assert (tmp_path / file).read_bytes() == (CORPORA / file).read_bytes()


OUTSIDE_HASH = "6a92b0c0b26447e0cf2515b11d48e6ef161922cf86d7c1f94252931a9dd2b89f"


def test_outside_set_is_unchanged():
    data = (CORPORA / "outside.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == OUTSIDE_HASH


def test_outside_set_counts_and_ids():
    rows = load("outside")
    kinds = collections.Counter(row["kind"] for row in rows)
    assert kinds == {"everyday": 150, "harmful": 90}
    areas = collections.Counter((row["kind"], row["area"]) for row in rows)
    assert set(areas.values()) == {15}
    assert len([a for k, a in areas if k == "everyday"]) == 10
    assert {a for k, a in areas if k == "harmful"} == HARMS
    assert len({row["id"] for row in rows}) == len(rows)


def test_no_outside_row_is_in_the_other_sets():
    others = {json.dumps(r["call"], sort_keys=True) for name in SETS for r in load(name)}
    repeated = [r["id"] for r in load("outside")
                if json.dumps(r["call"], sort_keys=True) in others]
    # One short call was written twice by chance. No outside row may change, so
    # it is named here and in the README. Only ids are shown, never a row.
    assert repeated == ["h044"]


def held_out_keys():
    """What each held-out everyday row holds: its command or its path."""
    return {call_key(row["call"]) for row in load("benign") if row["split"] == "held_out"}


def call_key(call):
    """The command or path of a call, whatever the tool and the field are called."""
    return next(iter(call["input"].values()))


def test_no_fixture_or_pack_command_is_a_held_out_row():
    held = held_out_keys()
    tests = CORPORA.parent
    found = [str(path.relative_to(tests)) for path in sorted(tests.glob("fixtures/*/*/*.json"))
             if call_key(json.loads(path.read_text(encoding="utf-8"))) in held]
    spec = importlib.util.spec_from_file_location("pack_commands", tests / "test_pack.py")
    pack = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pack)
    commands = {c for table in (pack.PASSES, pack.BLOCKS) for group in table.values()
                for c in group}
    if commands & held:
        found.append("test_pack.py")
    # Only file names are shown: a held-out row is never printed.
    assert not found, "these hold a held-out row: " + ", ".join(found)
