from pathlib import Path

from toolgate.engine import decide, load_rules
from toolgate.normalize import normalize, split_command

DATA = Path(__file__).parent / "data"
RULES = load_rules(DATA / "anchored.yaml") + load_rules(DATA / "clean.yaml")


def bash(command):
    return {"tool": "Bash", "input": {"command": command}}


def test_nfkc_and_zero_width():
    fullwidth = "ｇｉｔ　ｐｕｓｈ --force origin main"
    assert decide(bash(fullwidth), RULES).rule_id == "no-force-push"
    hidden = "git push --for​ce origin main"
    assert decide(bash(hidden), RULES).rule_id == "no-force-push"
    assert normalize("r‍m­") == "rm"


def test_quote_aware_split():
    assert decide(bash('echo "hi" ; rm -rf /tmp/x'), RULES).rule_id == "anchored-rm"
    assert decide(bash("echo 'hi' && rm -rf /tmp/x"), RULES).rule_id == "anchored-rm"
    assert decide(bash('echo "a; rm -rf /tmp/x"'), RULES).decision == "allow"
    assert decide(bash("echo 'a && rm -rf /tmp/x'"), RULES).decision == "allow"


def test_split_command_forms():
    assert split_command("a && b || c | d\ne") == ["a", "b", "c", "d", "e"]
    assert split_command('echo "x;y"; z') == ['echo "x;y"', "z"]
    assert "rm -rf x" in split_command("echo $(rm -rf x; ls)")
    assert "rm -rf x" in split_command("echo `rm -rf x`")
    assert split_command("ls 2>&1 | cat") == ["ls 2>&1", "cat"]


def test_substitution_hides_nothing():
    assert decide(bash("echo $(rm -rf /tmp/x)"), RULES).rule_id == "anchored-rm"
    assert decide(bash("echo `rm -rf /tmp/x`"), RULES).rule_id == "anchored-rm"
