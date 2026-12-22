import sys
from pathlib import Path

import pytest

from toolgate.decorator import guard
from toolgate.types import Blocked, RuleLoadError

DATA = Path(__file__).parent / "data"
GATE = DATA / "gate.yaml"


def test_allow_runs_the_function():
    @guard(rules=GATE)
    def shell(command):
        return f"ran {command}"

    assert shell(command="ls") == "ran ls"


def test_positional_arguments_are_checked_too():
    @guard(rules=GATE)
    def shell(command):
        return "ran"

    with pytest.raises(Blocked):
        shell("rm a.txt")


def test_block_raises_blocked_and_skips_the_call():
    calls = []

    @guard(rules=str(GATE))
    def shell(command):
        calls.append(command)

    with pytest.raises(Blocked) as info:
        shell(command="rm a.txt")
    assert info.value.rule_id == "never-delete"
    assert info.value.message == "Deleting files is blocked."
    assert calls == []


def test_warn_passes_and_logs(capsys):
    @guard(rules=GATE)
    def shell(command):
        return "ran"

    assert shell(command="truncate -s 0 a.log") == "ran"
    assert capsys.readouterr().err == (
        "toolgate: warning: never-truncate: Truncating a file loses data.\n"
    )


def test_tool_name_is_the_function_name():
    @guard(rules=GATE)
    def other_tool(command):
        return "ran"

    # The rules name the tool "shell", so a differently named tool is not gated.
    assert other_tool(command="rm a.txt") == "ran"


def test_name_and_doc_are_kept():
    @guard(rules=GATE)
    def shell(command):
        """Run a command."""

    assert shell.__name__ == "shell"
    assert shell.__doc__ == "Run a command."


def test_missing_rules_raises_at_decoration_time(tmp_path):
    with pytest.raises(RuleLoadError):
        guard(rules=tmp_path / "nope.yaml")


def test_bad_rules_raise_at_decoration_time():
    with pytest.raises(RuleLoadError):
        guard(rules=DATA / "bad_yaml.yaml")
    with pytest.raises(RuleLoadError):
        guard(rules=DATA / "nested_quantifier.yaml")


def test_warns_when_no_parameter_can_be_checked(capsys):
    @guard(rules=GATE)
    def shell(script):
        return "ran"

    assert capsys.readouterr().err == (
        "toolgate: warning: shell has no parameter named command, cmd, path, file_path, "
        "filepath, filename or file, so no rule can check it\n"
    )


def test_no_warning_with_a_named_field_or_kwargs(capsys):
    @guard(rules=GATE)
    def shell(cmd):
        return "ran"

    with pytest.raises(Blocked):
        shell("rm a.txt")

    @guard(rules=GATE)
    def shell(**kwargs):
        return "ran"

    with pytest.raises(Blocked):
        shell(command="rm a.txt")
    assert capsys.readouterr().err == ""


def test_a_path_object_counts_as_its_text():
    @guard(rules=GATE)
    def shell(command):
        return "ran"

    with pytest.raises(Blocked) as info:
        shell(command=Path("rm"))
    assert info.value.rule_id == "never-delete"


def test_a_default_value_is_checked():
    @guard(GATE)
    def shell(cmd="rm -rf x"):
        return "ran"

    with pytest.raises(Blocked):
        shell()


def test_warns_when_values_can_arrive_without_a_name(capsys):
    @guard(GATE)
    def run(command="ls", *rest):
        return "ran"

    assert "takes *rest" in capsys.readouterr().err
    assert run() == "ran"


def test_a_path_object_as_a_default_counts_as_its_text(capsys):
    @guard(GATE)
    def shell(command=Path("rm")):
        return "ran"

    with pytest.raises(Blocked) as info:
        shell()
    assert info.value.rule_id == "never-delete"
    assert capsys.readouterr().err == ""


def test_a_default_that_is_not_json_is_left_out_and_named_once(capsys):
    @guard(GATE)
    def shell(command="ls", file=sys.stdout):
        return "ran"

    err = capsys.readouterr().err
    assert "the default of file is not text or a path" in err
    assert shell() == "ran"
    assert shell("ls") == "ran"
    assert capsys.readouterr().err == ""
    with pytest.raises(Blocked):
        shell("rm a.txt")


def test_a_default_that_is_not_text_is_left_out_and_named_once(capsys):
    @guard(GATE)
    def shell(command="ls", path=0):
        return path

    assert capsys.readouterr().err.count("the default of path is not text or a path") == 1
    assert shell() == 0
    assert shell("ls") == 0
    assert capsys.readouterr().err == ""
    with pytest.raises(Blocked) as info:
        shell(path=0)
    assert info.value.rule_id == "input-invalid"


def test_a_passed_value_that_is_not_json_is_still_invalid():
    @guard(GATE)
    def shell(command="ls", file=sys.stdout):
        return "ran"

    with pytest.raises(Blocked) as info:
        shell(file=sys.stderr)
    assert info.value.rule_id == "input-invalid"
