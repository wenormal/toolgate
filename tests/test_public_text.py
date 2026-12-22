"""Every tracked text file keeps to the public-text rules: no talk of how the
code was written, no assistant or model-maker names, no literal home paths,
no long dashes, no emoji. Word lists are built from parts so this file stays
clean too."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# 6a: phrases about how the code was written.
PROCESS_PHRASES = [
    "gener" + "ated",
    "built " + "with",
    "made " + "with",
    "written " + "with",
    "assis" + "ted",
    "co-" + "authored",
]

# 6b: product names of assistants and model makers (whole words).
PRODUCT_WORDS = [
    "cla" + "ude",
    "anthr" + "opic",
    "open" + "ai",
    "chat" + "g" + "pt",
    "g" + "pt",
    "gem" + "ini",
    "co" + "pilot",
    "co" + "dex",
    "lla" + "ma",
    "mis" + "tral",
    "deep" + "seek",
    "son" + "net",
    "ha" + "iku",
    "op" + "us",
    "fa" + "ble",
]

# 6c: literal home paths.
HOME_PATHS = ["/Us" + "ers/", "~" + "/"]

# 6e: long dashes and emoji ranges. Joiners and variation selectors are not
# listed: the evasion tests use them on purpose, and real emoji are caught.
LONG_DASHES = [chr(0x2014), chr(0x2013)]
EMOJI_RANGES = [
    (0x1F000, 0x1FAFF),
    (0x2600, 0x27BF),
    (0x2B00, 0x2BFF),
]

PROCESS_RE = re.compile("|".join(re.escape(p) for p in PROCESS_PHRASES), re.I)
PRODUCT_RE = re.compile(r"\b(?:" + "|".join(PRODUCT_WORDS) + r")\b", re.I)


def tracked_text_files():
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    files = []
    for name in filter(None, out.split("\0")):
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary file
        files.append((name, text))
    return files


def problems(text):
    found = []
    for rule, regex in (("6a", PROCESS_RE), ("6b", PRODUCT_RE)):
        m = regex.search(text)
        if m:
            found.append((rule, m.group(0)))
    for path in HOME_PATHS:
        if path in text:
            found.append(("6c", path))
    for dash in LONG_DASHES:
        if dash in text:
            found.append(("6e", "long dash U+%04X" % ord(dash)))
    for ch in text:
        if any(lo <= ord(ch) <= hi for lo, hi in EMOJI_RANGES):
            found.append(("6e", "emoji U+%04X" % ord(ch)))
            break
    return found


# A command set that is kept byte for byte (a test pins its hash). Its commands
# use the home sign as data, so that one spelling is let through there.
KEPT_AS_WRITTEN = {"tests/corpora/outside.json": [("6c", "~" + "/")]}


FILES = tracked_text_files()


def test_there_are_files_to_check():
    names = [n for n, _ in FILES]
    assert "Makefile" in names and "tests/test_public_text.py" in names


@pytest.mark.parametrize("name, text", FILES, ids=[n for n, _ in FILES])
def test_file_obeys_public_text_rules(name, text):
    assert [p for p in problems(text) if p not in KEPT_AS_WRITTEN.get(name, [])] == []


@pytest.mark.parametrize(
    "sample, rule",
    [
        ("this was " + "gener" + "ated by a tool", "6a"),
        ("Cla" + "ude wrote it", "6b"),
        ("see /Us" + "ers/someone/x", "6c"),
        ("cp a ~" + "/b", "6c"),
        ("a " + chr(0x2014) + " b", "6e"),
        ("a " + chr(0x2013) + " b", "6e"),
        ("done " + chr(0x1F600), "6e"),
    ],
)
def test_checker_catches_each_rule(sample, rule):
    assert rule in {r for r, _ in problems(sample)}


def test_checker_leaves_plain_text_alone():
    assert problems("Move files to trash/ with $HOME/ and " + "/" + "home" + "/user/ paths. 2026-12-21.") == []
