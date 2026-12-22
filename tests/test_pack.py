"""Run the packaged rules against their fixtures through the command line."""

import os
import subprocess
import sys
from pathlib import Path

from toolgate.engine import load_rules

ROOT = Path(__file__).resolve().parent.parent


def run_pack():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "toolgate", "test"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
    )


def test_pack_passes_all_fixtures():
    result = run_pack()
    lines = result.stdout.strip().splitlines()
    assert lines[-1] == "6 rules, 0 failures", result.stdout + result.stderr
    assert result.returncode == 0


def test_no_pattern_is_longer_than_200_characters():
    long = []
    for rule in load_rules(ROOT / "toolgate" / "rules" / "default.yaml"):
        for match in rule.match.get("any", [rule.match]):
            for key, value in match.items():
                for pattern in value if isinstance(value, list) else [value]:
                    if len(pattern) > 200:
                        long.append((rule.id, key, len(pattern)))
    assert long == []


def test_every_rule_is_listed_ok():
    lines = run_pack().stdout.strip().splitlines()[:-1]
    assert len(lines) == 6
    assert all(line.rstrip().endswith("ok") for line in lines), lines
