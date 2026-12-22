import time
from pathlib import Path

import pytest

from toolgate.engine import load_rules
from toolgate.types import RuleLoadError

ROOT = Path(__file__).resolve().parent.parent
LIMIT_SECONDS = 0.005
SIZE = 49_999


def _adversarial() -> list[str]:
    unit = "a "
    texts = [
        "a" * SIZE,
        " " * SIZE,
        "/" * SIZE,
        "-" * SIZE,
        "\\" * SIZE,
        (unit * SIZE)[:SIZE],
        ("git push " + "-" * SIZE)[:SIZE],
        ("rm " + " " * SIZE)[:SIZE],
        ("rm -rf " + "$HOME " * SIZE)[:SIZE],
        ("$HOME/" * SIZE)[:SIZE],
        ("x=1; " * SIZE)[:SIZE],
        ("curl " * SIZE)[:SIZE],
        "a" * (SIZE - 1) + "!",
    ]
    assert all(len(t) == SIZE for t in texts)
    return texts


def _patterns() -> list[tuple[str, str]]:
    files = sorted((ROOT / "toolgate" / "rules").glob("*.yaml")) if (ROOT / "toolgate" / "rules").is_dir() else []
    files += sorted((ROOT / "tests" / "data").glob("*.yaml"))
    found = []
    for path in files:
        try:
            rules = load_rules(path)
        except RuleLoadError:
            continue
        for rule in rules:
            for number, match in enumerate(rule.match.get("any", [rule.match]), 1):
                for key, value in match.items():
                    if key == "programs":  # names, not patterns
                        continue
                    for pat in value if isinstance(value, list) else [value]:
                        found.append((f"{path.name}:{rule.id}:{number}:{key}", pat))
    return found


def slowest(pattern: str, texts: list[str]) -> float:
    """Slowest search time in seconds over texts; best of three runs each."""
    import re

    compiled = re.compile(pattern)
    worst = 0.0
    for text in texts:
        best = None
        for _ in range(3):
            start = time.perf_counter()
            compiled.search(text)
            took = time.perf_counter() - start
            best = took if best is None else min(best, took)
        worst = max(worst, best)
    return worst


def test_patterns_were_found():
    assert _patterns(), "no loadable rule files to check"


@pytest.mark.parametrize("label,pattern", _patterns())
def test_pattern_finishes_under_5ms(label, pattern):
    took = slowest(pattern, _adversarial())
    assert took < LIMIT_SECONDS, f"{label} took {took * 1000:.2f} ms: {pattern!r}"


def test_slow_pattern_is_caught():
    # A pattern the lint would refuse must still fail this timing check.
    took = slowest(r"(a+)+$", ["a" * 22 + "!"])
    assert took >= LIMIT_SECONDS
