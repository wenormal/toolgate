import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo" / "run.py"

TRANSCRIPT = """\
agent wants: delete_file notes/old-draft.txt
toolgate:    BLOCK never-delete
             Deleting files is blocked. Move the file to the trash
             folder instead.
             See docs/rules.md#never-delete
agent wants: move_to_trash notes/old-draft.txt
toolgate:    ALLOW
result:      notes/old-draft.txt is now in trash/old-draft.txt
"""


def load_demo():
    spec = importlib.util.spec_from_file_location("toolgate_demo_run", DEMO)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_transcript_and_trash(tmp_path, capsys):
    load_demo().run(workdir=tmp_path)
    assert capsys.readouterr().out == TRANSCRIPT
    assert (tmp_path / "trash" / "old-draft.txt").is_file()
    assert not (tmp_path / "notes" / "old-draft.txt").exists()


def test_line_width():
    assert all(len(line) <= 72 for line in TRANSCRIPT.splitlines())


def test_script_output_and_cleanup(tmp_path):
    env = {"TMPDIR": str(tmp_path), "PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT)}
    import os

    env["PYTHONPATH"] = os.pathsep.join([str(ROOT), os.environ.get("PYTHONPATH", "")])
    done = subprocess.run(
        [sys.executable, str(DEMO)], capture_output=True, text=True, env=env, cwd=str(tmp_path)
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == TRANSCRIPT
    assert done.stderr == ""
    assert list(tmp_path.iterdir()) == []  # the demo removed its own temp folder
