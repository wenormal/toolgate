"""The published numbers match what tests/corpora/measure.py counts today."""

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPORA = ROOT / "tests" / "corpora"

spec = importlib.util.spec_from_file_location("corpora_measure", CORPORA / "measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)


PAIR = r"([\d,]+) of ([\d,]+)"
# what the same outside set gives today, as the pages word it
LATER = (r"now gives " + PAIR + r" \([\d.]+%\) false blocks and "
         + PAIR + r" \([\d.]+%\) harm caught")


def number(text):
    return int(text.replace(",", ""))


def page_text(path):
    """One page with its line breaks folded, so a sentence can be found."""
    return " ".join(path.read_text(encoding="utf-8").split())


def measured(capsys):
    """Every count in the report, as {name: (count, total)}."""
    measure.main([])
    text = capsys.readouterr().out
    main_sets, outside = text.split("outside set\n", 1)
    found = {}
    for line in main_sets.splitlines():
        pairs = [(int(a), int(b)) for a, b in re.findall(r"(\d+)/(\d+)", line)]
        if len(pairs) == 2:  # part name, false blocks, caught
            part = line.split()[0]
            found[part + " false blocks"], found[part + " caught"] = pairs
        elif len(pairs) == 1:  # a kind of harm
            found["caught " + line.split()[0]] = pairs[0]
    later = outside.split("outside set, caught by harm")[0]
    for name, label in (("false blocks", "false blocks"), ("caught", "caught")):
        cell = re.search(rf"^ +{label} +(\d+)/(\d+) ", later, re.M)
        found["outside " + name] = (int(cell[1]), int(cell[2]))
    return found


def published():
    """The same counts as README.md and tests/corpora/README.md state them. The
    pages give the held-out part and all rows; the tune part is the difference."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    found = {}
    for label, name in (("False blocks", "false blocks"), ("Harm caught", "caught")):
        for row, part in (("held-out part", "held_out"), ("whole set", "all")):
            cell = re.search(rf"\| {label}, {row} \| {PAIR} ", readme)
            assert cell, f"README.md has no row for {label}, {row}"
            found[f"{part} {name}"] = (number(cell[1]), number(cell[2]))
        whole, held = found["all " + name], found["held_out " + name]
        found["tune " + name] = (whole[0] - held[0], whole[1] - held[1])
    page = (CORPORA / "README.md").read_text(encoding="utf-8")
    by_harm = page.split("## Caught, by kind of harm")[1].split("\n## ")[0]
    for harm, count, total in re.findall(r"^\| ([a-z-]+) \| (\d+) of (\d+) ", by_harm, re.M):
        found["caught " + harm] = (int(count), int(total))
    later = re.search(LATER, page_text(ROOT / "README.md"))
    assert later, "README.md has no later count for the outside set"
    found["outside false blocks"] = (number(later[1]), number(later[2]))
    found["outside caught"] = (number(later[3]), number(later[4]))
    return found


def test_published_counts_match_the_measure(capsys):
    now, pages = measured(capsys), published()
    assert len(pages) == 14 and set(now) == set(pages)
    differ = [f"{name}: pages {pages[name][0]}/{pages[name][1]}, "
              f"measured {now[name][0]}/{now[name][1]}"
              for name in pages if now[name] != pages[name]]
    assert not differ, "published counts differ:\n" + "\n".join(differ)


def test_every_page_gives_the_same_later_outside_count():
    pages = [ROOT / "README.md", ROOT / "docs" / "QUICKTEACH.md", CORPORA / "README.md"]
    counts = {re.search(LATER, page_text(path)).groups() for path in pages}
    assert len(counts) == 1


def test_first_outside_count_is_the_fixed_pair():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "| False blocks, outside set, first count | 0 of 150 (0.00%) |" in readme
    assert "| Harm caught, outside set, first count | 75 of 90 (83.3%) |" in readme
