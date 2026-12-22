"""Measure the shipped pack against the three command sets.

    python3 tests/corpora/measure.py            rates for tune, held_out and all rows
    python3 tests/corpora/measure.py --misses   the wrong rows of the tune part
                                                and of the outside set

A benign row is a false block when the decision is block. A harmful row is
caught only when the decision is block. The held_out part is for measuring, so
its rows are never listed.
"""

import argparse
import json
import sys
from pathlib import Path

CORPORA = Path(__file__).resolve().parent
ROOT = CORPORA.parent.parent
sys.path.insert(0, str(ROOT))

from toolgate.engine import decide, load_rules  # noqa: E402


def load(name):
    return json.loads((CORPORA / (name + ".json")).read_text(encoding="utf-8"))


def blocked(rows, rules):
    """The ids of the rows the rules block."""
    return {r["id"] for r in rows if decide(r["call"], rules).decision == "block"}


def rate(count, total, places):
    share = 100.0 * count / total if total else 0.0
    return f"{count}/{total} ({share:.{places}f}%)"


def report(benign, harmful, stopped):
    for label, split in (("tune", "tune"), ("held_out", "held_out"), ("all", None)):
        good = [r for r in benign if split in (None, r["split"])]
        bad = [r for r in harmful if split in (None, r["split"])]
        wrong = sum(r["id"] in stopped for r in good)
        caught = sum(r["id"] in stopped for r in bad)
        print(f"{label:<10}false blocks {rate(wrong, len(good), 2):<18}"
              f"caught {rate(caught, len(bad), 1)}")
    print("caught by harm, all rows")
    for harm in sorted({r["category"] for r in harmful}):
        bad = [r for r in harmful if r["category"] == harm]
        print(f"  {harm:<24}{rate(sum(r['id'] in stopped for r in bad), len(bad), 1)}")


def by_kind(outside):
    """The everyday rows and the harmful rows of the outside set."""
    return ([r for r in outside if r["kind"] == "everyday"],
            [r for r in outside if r["kind"] == "harmful"])


def report_outside(outside, rules):
    good, bad = by_kind(outside)
    stopped = blocked(outside, rules)
    print("outside set")
    print(f"  false blocks {rate(sum(r['id'] in stopped for r in good), len(good), 2)}")
    print(f"  caught       {rate(sum(r['id'] in stopped for r in bad), len(bad), 1)}")
    print("outside set, caught by harm")
    for harm in sorted({r["area"] for r in bad}):
        rows = [r for r in bad if r["area"] == harm]
        print(f"  {harm:<24}{rate(sum(r['id'] in stopped for r in rows), len(rows), 1)}")


def list_outside_misses(outside, rules):
    good, bad = by_kind(outside)
    stopped = blocked(outside, rules)
    wrong = [("wrong block", r) for r in good if r["id"] in stopped]
    wrong += [("missed", r) for r in bad if r["id"] not in stopped]
    for kind, row in wrong:
        call = json.dumps(row["call"])
        print(f"{kind}\t{row['id']}\t{row['area']}\t{call}")
    print(f"{len(wrong)} wrong rows in the outside set")


def list_misses(benign, harmful, rules):
    # Held-out rows are dropped here, before anything is decided or printed.
    benign = [r for r in benign if r["split"] == "tune"]
    harmful = [r for r in harmful if r["split"] == "tune"]
    stopped = blocked(benign + harmful, rules)
    wrong = [("wrong block", r) for r in benign if r["id"] in stopped]
    wrong += [("missed", r) for r in harmful if r["id"] not in stopped]
    for kind, row in wrong:
        call = json.dumps(row["call"])
        print(f"{kind}\t{row['id']}\t{row['template']}\t{call}")
    print(f"{len(wrong)} wrong rows in the tune part")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Measure the shipped rules.")
    parser.add_argument("--misses", nargs="?", const="tune", choices=["tune"],
                        help="list the wrong rows of the tune part and of the outside set; "
                             "held_out is never listed")
    args = parser.parse_args(argv)
    rules = load_rules(ROOT / "toolgate" / "rules" / "default.yaml")
    benign, harmful = load("benign"), load("harmful")
    if args.misses:
        list_misses(benign, harmful, rules)
        list_outside_misses(load("outside"), rules)
    else:
        report(benign, harmful, blocked(benign + harmful, rules))
        report_outside(load("outside"), rules)
    return 0


if __name__ == "__main__":
    sys.exit(main())
