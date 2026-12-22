"""The README shows the real demo output, in the planned section order, and
keeps to the phone-screen rules."""

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")

SECTIONS = [
    "Works now",
    "Results",
    "What you see",
    "Try it",
    "Coming next",
    "How it works",
    "Design choices",
    "Limits",
    "Tests and proof",
    "Releases",
    "Contributing",
    "Licence",
]


def section(heading):
    match = re.search(r"^## " + re.escape(heading) + r"\s*$", README, re.M)
    assert match, "missing section: " + heading
    rest = README[match.end():]
    nxt = re.search(r"^## ", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def code_blocks(text):
    return re.findall(r"^```\w*\n(.*?)^```", text, re.M | re.S)


def bullets(text):
    return [line[2:] for line in text.splitlines() if line.startswith("- ")]


def test_what_you_see_is_the_real_demo_output():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    result = subprocess.run(
        [sys.executable, str(ROOT / "demo" / "run.py")],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
        check=True,
    )
    blocks = code_blocks(section("What you see"))
    assert len(blocks) == 1
    assert blocks[0] == result.stdout


def test_check_line_prints_what_the_readme_shows():
    body = section("Try it")
    (line,) = [b for b in code_blocks(body) if "toolgate check" in b]
    line = line.replace("python3 -m", shlex.quote(sys.executable) + " -m")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    result = subprocess.run(
        ["bash", "-c", line], capture_output=True, text=True, env=env, cwd=ROOT
    )
    decision, exit_line = result.stdout.splitlines()
    shown = re.findall(r"^> `(.+)`\\?$", body, re.M)
    assert shown[:3] == [decision, result.stderr.rstrip("\n"), exit_line]
    assert exit_line == "exit code 2"


def test_h2_sections_in_layout_order():
    assert re.findall(r"^## (.+?)\s*$", README, re.M) == SECTIONS


def test_one_h1_and_no_placeholders():
    prose = re.sub(r"^```.*?^```", "", README, flags=re.M | re.S)
    assert len(re.findall(r"^# ", prose, re.M)) == 1
    assert "{{" not in README and "}}" not in README


def test_code_lines_fit_a_phone():
    for block in code_blocks(README):
        for line in block.splitlines():
            assert len(line) <= 72, line


def test_tables_have_at_most_three_columns():
    for line in README.splitlines():
        if line.startswith("|"):
            assert len(line.strip().strip("|").split("|")) <= 3


def test_works_now_bullets():
    items = bullets(section("Works now"))
    assert 3 <= len(items) <= 6
    assert all(len(item.split()) <= 20 for item in items)


def test_coming_next_bullets():
    body = section("Coming next")
    items = bullets(body)
    assert 3 <= len(items) <= 5
    assert all(item.endswith("(planned for v0.3.0)") for item in items)
    assert "Later phases: [ROADMAP.md](ROADMAP.md)." in body


def test_how_it_works_diagram_width():
    blocks = code_blocks(section("How it works"))
    assert len(blocks) == 1
    assert all(len(line) <= 60 for line in blocks[0].splitlines())


def test_design_choices_match_quickteach():
    quick = (ROOT / "docs" / "QUICKTEACH.md").read_text(encoding="utf-8")
    items = bullets(section("Design choices"))
    assert 4 <= len(items) <= 5
    assert all(", because " in item for item in items)
    for item in items:
        assert "- " + item in quick
    assert "One-page summary: [docs/QUICKTEACH.md](docs/QUICKTEACH.md)." in section("Design choices")


def test_fixed_lines():
    assert "Issues welcome." in section("Contributing")
    assert "MIT. See LICENSE." in section("Licence")
    assert "Latest: v0.2.0." in section("Releases")
