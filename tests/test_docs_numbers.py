"""The README Results table and the one-page summary must agree."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
QUICKTEACH = (ROOT / "docs" / "QUICKTEACH.md").read_text(encoding="utf-8")

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)*")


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


READMEROWS = table_rows(section(README, "Results"))
QUICKROWS = table_rows(section(QUICKTEACH, "3. The numbers"))


def test_results_table_has_header_and_four_rows():
    assert READMEROWS[0] == ["Measured", "Result", "Set"]
    assert [r[0] for r in READMEROWS[1:]] == [
        "p50 latency",
        "p95 latency",
        "False-block rate",
        "Catch rate",
    ]


def test_tables_are_identical():
    assert QUICKROWS == READMEROWS


def test_every_readme_number_is_in_quickteach_row():
    quick = {r[0]: r for r in QUICKROWS}
    for row in READMEROWS[1:]:
        for cell in row[1:]:
            for number in NUMBER.findall(cell):
                assert number in NUMBER.findall(" ".join(quick[row[0]][1:]))


def test_measured_line_matches():
    line = re.search(r"^Measured \d{4}-\d{2}-\d{2} on commit [0-9a-f]{7,}\..*$", section(README, "Results"), re.M)
    assert line, "README has no measured line"
    assert line.group(0) in QUICKTEACH


def test_worst_case_figures_match():
    pattern = r"(\d+) to (\d+) ms per rule"
    assert re.search(pattern, README).groups() == re.search(pattern, QUICKTEACH).groups()


def test_latency_values_are_numbers():
    for row in READMEROWS[1:3]:
        assert re.fullmatch(r"\d+\.\d+ ms", row[1])
    for row in READMEROWS[3:]:
        assert row[1] == "Not yet measured, planned for v0.2.0"
