"""The README Results table, the one-page summary and the counts by kind of
harm must agree."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
QUICKTEACH = (ROOT / "docs" / "QUICKTEACH.md").read_text(encoding="utf-8")

HARMS = (ROOT / "tests" / "corpora" / "README.md").read_text(encoding="utf-8")

RATE = re.compile(r"([\d,]+) of ([\d,]+) \((\d+\.\d+)%\)")


def section(text, heading):
    """Body of a level-2 section, up to the next level-2 heading."""
    match = re.search(r"^## " + re.escape(heading) + r"\s*$", text, re.M)
    assert match, "missing section: " + heading
    rest = text[match.end():]
    nxt = re.search(r"^## ", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def table_rows(body):
    rows = []
    for line in body.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(set(c) <= set("-: ") for c in cells):
                rows.append(cells)
    return rows


def tables(body):
    """The rows of each table in a section, in order."""
    return [table_rows(block) for block in re.findall(r"(?:^\|.*\n)+", body, re.M)]


READMETABLES = tables(section(README, "Results"))
QUICKTABLES = tables(section(QUICKTEACH, "3. The numbers"))
VERSUS, MEASURED = READMETABLES


def rate(cell):
    """(count, total) of a cell such as "3 of 4 (75.0%)", with the percent checked."""
    match = RATE.fullmatch(cell)
    assert match, cell
    count, total = (int(match[i].replace(",", "")) for i in (1, 2))
    assert (match[1], match[2]) == (f"{count:,}", f"{total:,}"), cell
    percent = match[3]
    places = len(percent.split(".")[1])
    assert places == 1 or (count == 0 and places == 2), cell
    assert percent == f"{100.0 * count / total:.{places}f}", cell
    return count, total


def test_results_tables_have_their_headers_and_rows():
    assert VERSUS[0] == ["On the same calls", "v0.1.0", "v0.2.0"]
    assert [r[0] for r in VERSUS[1:]] == [
        "Harm caught, 300 calls written from templates",
        "Harm caught, 90 calls by a reviewer",
        "Everyday calls wrongly blocked, 2,000 from templates",
        "Everyday calls wrongly blocked, 150 by a reviewer",
    ]
    assert MEASURED[0] == ["Measured", "Result", "Set"]
    assert [r[0] for r in MEASURED[1:]] == [
        "p50 latency",
        "p95 latency",
        "Slowest input tried, whole pack",
        "False blocks, held-out part",
        "Harm caught, held-out part",
    ]


def test_tables_are_identical():
    assert QUICKTABLES == READMETABLES


def test_measured_line_matches():
    line = re.search(r"^Measured 2026-12-22 UTC on commit [0-9a-f]{7,}\..*$", section(README, "Results"), re.M)
    assert line, "README has no measured line"
    assert line.group(0) in QUICKTEACH


def test_latency_values_are_numbers():
    for row in MEASURED[1:4]:
        assert re.fullmatch(r"\d+\.\d+ ms", row[1])


def test_each_percent_equals_its_count():
    for row in MEASURED[4:]:
        rate(row[1])
    count, percent = re.fullmatch(r"(\d+) \((\d+\.\d)%\)", VERSUS[1][2]).groups()
    assert percent == f"{100.0 * int(count) / 300:.1f}"


def test_counts_by_harm_add_up_to_the_whole_set():
    rows = table_rows(section(HARMS, "Caught, by kind of harm"))
    assert rows[0] == ["Harm", "Caught"]
    assert len(rows) == 7
    counts = [rate(row[1]) for row in rows[1:]]
    assert sum(c for c, _ in counts) == int(VERSUS[1][2].split()[0])
    assert sum(n for _, n in counts) == 300
