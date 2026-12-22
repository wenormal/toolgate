"""A toy agent loop. The agent wants to delete a file; toolgate says no;
the agent moves the file to the trash instead.

Run: python demo/run.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from toolgate.decorator import guard  # noqa: E402
from toolgate.engine import load_rules  # noqa: E402
from toolgate.types import Blocked  # noqa: E402

RULES = HERE.parent / "toolgate" / "rules" / "default.yaml"  # the shipped pack
LABEL = 13  # width of "agent wants: "
WRAP = 72 - LABEL


def make_tools(root: Path) -> dict:
    """Three tools that work inside root, each guarded by the rules."""

    @guard(rules=RULES)
    def list_files(path):
        return sorted(p.name for p in (root / path).iterdir())

    @guard(rules=RULES)
    def delete_file(path):
        (root / path).unlink()
        return f"{path} is deleted"

    @guard(rules=RULES)
    def move_to_trash(path):
        target = root / "trash" / Path(path).name
        target.parent.mkdir(exist_ok=True)
        shutil.move(str(root / path), str(target))
        return f"{path} is now in trash/{target.name}"

    return {f.__name__: f for f in (list_files, delete_file, move_to_trash)}


def _say(out, label: str, text: str = "") -> None:
    print(f"{label:<{LABEL}}{text}".rstrip(), file=out)


def run(workdir=None, out=None) -> Path:
    """Play the scene. Returns the folder used.

    With no workdir the demo makes its own temp folder and removes it at the
    end. A workdir passed in is left for the caller to clean up.
    """
    out = out or sys.stdout
    own = workdir is None
    root = Path(tempfile.mkdtemp(prefix="toolgate-demo-")) if own else Path(workdir)
    try:
        (root / "notes").mkdir(exist_ok=True)
        (root / "notes" / "old-draft.txt").write_text("an old draft\n", encoding="utf-8")
        tools = make_tools(root)
        cites = {r.id: r.cite for r in load_rules(RULES)}

        target = "notes/old-draft.txt"
        if Path(target).name not in tools["list_files"](path="notes"):
            raise SystemExit("demo file is missing")

        action = "delete_file"
        while True:
            _say(out, "agent wants:", f"{action} {target}")
            try:
                result = tools[action](path=target)
            except Blocked as blocked:
                _say(out, "toolgate:", f"BLOCK {blocked.rule_id}")
                for line in textwrap.wrap(blocked.message, WRAP):
                    _say(out, "", line)
                if cites.get(blocked.rule_id):
                    _say(out, "", f"See {cites[blocked.rule_id]}")
                if action == "move_to_trash":
                    raise SystemExit("the agent has no way left to remove the file")
                # The message names the way out: use the trash tool.
                action = "move_to_trash"
                continue
            _say(out, "toolgate:", "ALLOW")
            _say(out, "result:", result)
            return root
    finally:
        if own:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    run()
