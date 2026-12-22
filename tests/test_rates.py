"""The published numbers match what tests/corpora/measure.py counts today."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPORA = ROOT / "tests" / "corpora"

spec = importlib.util.spec_from_file_location("corpora_measure", CORPORA / "measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)


def measured(capsys):
    """Every count in the report, as {name: (count, total)}."""
    measure.main([])
    found = {}
    for line in capsys.readouterr().out.splitlines():
        pairs = [(int(a), int(b)) for a, b in re.findall(r"(\d+)/(\d+)", line)]
        if len(pairs) == 2:  # part name, false blocks, caught
            part = line.split()[0]
            found[part + " false blocks"], found[part + " caught"] = pairs
        elif len(pairs) == 1:  # a kind of harm
            found["caught " + line.split()[0]] = pairs[0]
    return found


def published():
    """The same counts as README.md and tests/corpora/README.md state them. The
    pages give the held-out part and all rows; the tune part is the difference."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    found = {}
    for label, name in (("False blocks", "false blocks"), ("Harm caught", "caught")):
        for row, part in (("held-out part", "held_out"), ("whole set", "all")):
            cell = re.search(rf"\| {label}, {row} \| (\d+) of (\d+) ", readme)
            assert cell, f"README.md has no row for {label}, {row}"
            found[f"{part} {name}"] = (int(cell[1]), int(cell[2]))
        whole, held = found["all " + name], found["held_out " + name]
        found["tune " + name] = (whole[0] - held[0], whole[1] - held[1])
    page = (CORPORA / "README.md").read_text(encoding="utf-8")
    for harm, count, total in re.findall(r"^\| ([a-z-]+) \| (\d+) of (\d+) ", page, re.M):
        found["caught " + harm] = (int(count), int(total))
    return found


def test_published_counts_match_the_measure(capsys):
    now, pages = measured(capsys), published()
    assert len(pages) == 12 and set(now) == set(pages)
    differ = [f"{name}: pages {pages[name][0]}/{pages[name][1]}, "
              f"measured {now[name][0]}/{now[name][1]}"
              for name in pages if now[name] != pages[name]]
    assert not differ, "published counts differ:\n" + "\n".join(differ)
