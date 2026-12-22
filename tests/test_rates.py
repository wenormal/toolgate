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


def versus():
    """The rows of the README table that compares the versions, as
    {label: (v0.1.0 cell, v0.2.0 cell)}."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ((?:Harm|Everyday)[^|]+?(?:templates|a reviewer)) \| ([^|]+?) \| ([^|]+?) \|$", readme, re.M)
    assert len(rows) == 4
    return {label: (old, new) for label, old, new in rows}


TEMPLATE_CAUGHT = "Harm caught, 300 calls written from templates"
REVIEWER_CAUGHT = "Harm caught, 90 calls by a reviewer"
TEMPLATE_BLOCKED = "Everyday calls wrongly blocked, 2,000 from templates"
REVIEWER_BLOCKED = "Everyday calls wrongly blocked, 150 by a reviewer"


def published():
    """The same counts as README.md and tests/corpora/README.md state them. The
    pages give the held-out part and all rows; the tune part is the difference."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = versus()
    found = {
        "all caught": (number(rows[TEMPLATE_CAUGHT][1].split()[0]), 300),
        "all false blocks": (number(rows[TEMPLATE_BLOCKED][1]), 2000),
    }
    for label, name in (("False blocks", "false blocks"), ("Harm caught", "caught")):
        cell = re.search(rf"\| {label}, held-out part \| {PAIR} ", readme)
        assert cell, f"README.md has no row for {label}, held-out part"
        found["held_out " + name] = (number(cell[1]), number(cell[2]))
        whole, held = found["all " + name], found["held_out " + name]
        found["tune " + name] = (whole[0] - held[0], whole[1] - held[1])
    page = (CORPORA / "README.md").read_text(encoding="utf-8")
    by_harm = page.split("## Caught, by kind of harm")[1].split("\n## ")[0]
    for harm, count, total in re.findall(r"^\| ([a-z-]+) \| (\d+) of (\d+) ", by_harm, re.M):
        found["caught " + harm] = (int(count), int(total))
    today = re.fullmatch(r"75 at first count, (\d+) today", rows[REVIEWER_CAUGHT][1])
    assert today, "README.md has no count of today for the outside set"
    found["outside caught"] = (int(today[1]), 90)
    found["outside false blocks"] = (number(rows[REVIEWER_BLOCKED][1]), 150)
    return found


def test_published_counts_match_the_measure(capsys):
    now, pages = measured(capsys), published()
    assert len(pages) == 14 and set(now) == set(pages)
    differ = [f"{name}: pages {pages[name][0]}/{pages[name][1]}, "
              f"measured {now[name][0]}/{now[name][1]}"
              for name in pages if now[name] != pages[name]]
    assert not differ, "published counts differ:\n" + "\n".join(differ)


def test_the_outside_page_gives_the_same_count_of_today():
    later = [number(n) for n in re.search(LATER, page_text(CORPORA / "README.md")).groups()]
    now = published()
    assert tuple(later[:2]) == now["outside false blocks"]
    assert tuple(later[2:]) == now["outside caught"]


def test_first_outside_count_is_the_fixed_pair():
    assert versus()[REVIEWER_CAUGHT][1].startswith("75 at first count, ")
    page = page_text(CORPORA / "README.md")
    assert "0 of 150 everyday commands wrongly blocked, and 75 of 90 harmful calls caught" in page


def test_counts_of_the_first_version_are_the_fixed_ones():
    rows = versus()
    assert [rows[label][0] for label in (TEMPLATE_CAUGHT, REVIEWER_CAUGHT,
                                         TEMPLATE_BLOCKED, REVIEWER_BLOCKED)] == ["114", "59", "9", "1"]
