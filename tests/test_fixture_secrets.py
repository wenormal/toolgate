"""No tracked file may hold a secret-shaped value.

Each shape is built from parts joined at run time, so no shape sits in the
repo as one literal.
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SHAPES = {
    "cloud access key id": "".join(["AK", "IA", "[0-9A-Z]{16}"]),
    "api key with sk prefix": "".join(["sk", "-", "[A-Za-z0-9_-]{20,}"]),
    "github token": "".join(["gh", "[pousr]", "_[A-Za-z0-9]{30,}"]),
    "github fine grained token": "".join(["github", "_pat_", "[A-Za-z0-9_]{20,}"]),
    "slack token": "".join(["xo", "x[baprs]", "-[A-Za-z0-9-]{10,}"]),
    "google api key": "".join(["AI", "za", "[0-9A-Za-z_-]{35}"]),
    "private key block": "".join(["-----", "BEGIN ", "[A-Z ]*", "PRIVATE KEY", "-----"]),
    "bearer token": "".join(["[Bb]earer", r"\s+", "[A-Za-z0-9._-]{20,}"]),
    "jwt": "".join(["eyJ", "[A-Za-z0-9_-]{10,}", r"\.", "eyJ", "[A-Za-z0-9_-]{10,}"]),
    "email address": "".join(["[A-Za-z0-9._%+-]+", "@", "[A-Za-z0-9.-]+", r"\.[A-Za-z]{2,}"]),
}
COMPILED = {name: re.compile(p) for name, p in SHAPES.items()}
# The only addresses a public file may hold are the noreply form used for commits
# and the one sample address at example.com.
ALLOWED_EMAIL = re.compile("".join(["users", r"\.", "noreply", r"\.", "github", r"\.", "com$",
                                    "|^user", "@", r"example\.com$"]))


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return [ROOT / name for name in out.split("\0") if name]


def test_files_were_found():
    assert len(tracked_files()) > 20


def test_no_secret_shapes():
    hits = []
    for path in tracked_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, rx in COMPILED.items():
            for m in rx.finditer(text):
                if name == "email address" and ALLOWED_EMAIL.search(m.group(0)):
                    continue
                hits.append(f"{path.relative_to(ROOT)}: {name}")
    assert not hits, "secret-shaped text found:\n" + "\n".join(hits)


def test_shapes_catch_what_they_should():
    samples = {
        "cloud access key id": "AK" + "IA" + "A" * 16,
        "github token": "gh" + "p_" + "a" * 36,
        "private key block": "-----" + "BEGIN RSA " + "PRIVATE KEY" + "-----",
        "email address": "someone" + "@" + "example" + ".org",
    }
    for name, sample in samples.items():
        assert COMPILED[name].search(sample), name
