"""Tricks the command parser is not fooled by, one per line."""

import time

import pytest

from toolgate.normalize import normalize
from toolgate.shell import NestedTooDeep, parse_commands

# (command line, every command found, as "program arg arg", in the order found)
CASES = [
    # chains, pipes and newlines
    ("cd a && rm b || ls; pwd", ["cd a", "rm b", "ls", "pwd"]),
    ("cat x | grep y |& wc -l & rm z", ["cat x", "grep y", "wc -l", "rm z"]),
    ("ls\nrm x", ["ls", "rm x"]),
    ('echo "a; rm x" \'b && c\'', ["echo a; rm x b && c"]),
    # the program name behind paths, quotes and backslashes
    ("/bin/rm x", ["rm x"]),
    ('"rm" x', ["rm x"]),
    ("r\\m x", ["rm x"]),
    ("'r'm x", ["rm x"]),
    ("r\\\nm x", ["rm x"]),
    ('rm "$HOME/a b" ${HOME} \'c d\'', ["rm $HOME/a b ${HOME} c d"]),
    # assignments, keywords and grouping
    ("A=1 B='two words' rm x", ["rm x"]),
    ('for f in *; do rm "$f"; done', ["rm $f"]),
    ("if true; then rm x; fi", ["true", "rm x"]),
    ("if a; then b; elif c; then d; else e; fi", ["a", "b", "c", "d", "e"]),
    ("while x; do y; done; until z; do w; done", ["x", "y", "z", "w"]),
    ("! { rm x; }", ["rm x"]),
    ("(cd a; rm x)", ["cd a", "rm x"]),
    ("time -p rm x", ["rm x"]),
    ("case $x in a) rm y;; esac", ["rm y"]),
    # wrappers, their options and option values
    ("sudo -u deploy rm x", ["rm x"]),
    ("sudo -Eu deploy -- rm x", ["rm x"]),
    ("sudo --user=deploy --group ops rm x", ["rm x"]),
    ("/usr/bin/sudo env nice -n 5 rm x", ["rm x"]),
    ("doas -u deploy rm x", ["rm x"]),
    ("command rm x", ["rm x"]),
    ("command -v rm", ["command -v rm"]),
    ("exec -a name rm x", ["rm x"]),
    ("nohup rm x &", ["rm x"]),
    ("env A=1 rm x", ["rm x"]),
    ("env -i -u A rm x", ["rm x"]),
    ("env -S 'rm x'", ["env -S rm x", "rm x"]),
    ("builtin eval ls", ["eval ls", "ls"]),
    ("ionice -c 3 rm x", ["rm x"]),
    ("timeout 5 rm x", ["rm x"]),
    ("timeout -s KILL -k 1 5 rm x", ["rm x"]),
    ("stdbuf -oL rm x", ["rm x"]),
    ("xargs -0 -n1 rm", ["rm"]),
    ("ls | xargs -I {} rm {}", ["ls", "rm {}"]),
    ("sudo -l", ["sudo -l"]),
    # substitutions
    ("$(rm x)", ["rm x", "$(rm x)"]),
    ('echo "$(rm x)"', ["rm x", "echo $(rm x)"]),
    ("echo '$(rm x)'", ["echo $(rm x)"]),
    ('echo "\\$(rm x)"', ["echo $(rm x)"]),
    ("echo `rm x`", ["rm x", "echo `rm x`"]),
    ("diff <(sort a) >(rm b)", ["sort a", "rm b", "diff <(sort a) >(rm b)"]),
    ('a "$(b "$(c)")"', ["c", "b $(c)", 'a $(b "$(c)")']),
    ("x=$(rm y)", ["rm y"]),
    ("echo $((1 + 2))", ["echo $((1 + 2))"]),
    ('echo "((" ; rm x; echo "))"', ["echo ((", "rm x", "echo ))"]),
    # strings handed to another shell
    ('echo "rm x"', ["echo rm x"]),
    ('bash -c "cd a && rm b"', ["bash -c cd a && rm b", "cd a", "rm b"]),
    ("bash -lc 'rm b'", ["bash -lc rm b", "rm b"]),
    ("zsh -o errexit -xc 'rm b'", ["zsh -o errexit -xc rm b", "rm b"]),
    ("/bin/dash -c 'rm b'", ["dash -c rm b", "rm b"]),
    ("ksh script.sh -c 'rm b'", ["ksh script.sh -c rm b"]),
    ('eval "rm b"', ["eval rm b", "rm b"]),
    ("eval rm b", ["eval rm b", "rm b"]),
    ("sh -c \"bash -c 'rm b'\"", ["sh -c bash -c 'rm b'", "bash -c rm b", "rm b"]),
    ("find . -name x -exec rm {} \\;", ["find . -name x -exec rm {} ;", "rm {}"]),
    ("find . -execdir sudo rm {} +", ["find . -execdir sudo rm {} +", "rm {}"]),
    ("find . -ok rm ';' -okdir mv ';'", ["find . -ok rm ; -okdir mv ;", "rm", "mv"]),
    # here-documents and here-strings
    ("cat > notes.txt <<EOF\nrm x\nEOF\nls", ["cat", "ls"]),
    ("cat <<'EOF'\nrm x\nEOF", ["cat"]),
    ('cat <<"E F" | wc\nrm x\nE F', ["cat", "wc"]),
    ("cat <<-EOF\n\trm x\n\tEOF\nls", ["cat", "ls"]),
    ("cat <<A <<B\nrm x\nA\nrm y\nB\nls", ["cat", "ls"]),
    ("bash <<EOF\nrm x\nEOF\nls", ["bash", "rm x", "ls"]),
    ("sudo sh <<-'EOF'\n\trm x\n\tEOF", ["sh", "rm x"]),
    ('git commit -m "$(cat <<EOF\nrm x\nEOF\n)"', ["cat", "git commit -m $(cat <<EOF\nrm x\nEOF\n)"]),
    ("cat <<< 'rm x'", ["cat"]),
    ("bash <<< 'rm x'", ["bash", "rm x"]),
    # comments
    ("ls # rm x", ["ls"]),
    ("ls # it's\nrm x", ["ls", "rm x"]),
    ("echo a#b $# ${#x}", ["echo a#b $# ${#x}"]),
    ("echo `ls #`; rm x", ["ls", "echo `ls #`", "rm x"]),
    ('echo "a\\\nb" "\\d"', ["echo ab \\d"]),
    ('git commit -m "rm old files"', ["git commit -m rm old files"]),
    # unclosed and empty
    ('echo "rm x', ["echo rm x"]),
    ("echo 'a; rm x", ["echo a; rm x"]),
    ("echo $(rm x", ["rm x", "echo $(rm x"]),
    ("cat <<EOF\nrm x", ["cat"]),
    ("", []),
    ("  \t ; ;; \n", []),
]


def found(line):
    return [" ".join((c.program, *c.args)) for c in parse_commands(line)]


@pytest.mark.parametrize("line, expected", CASES, ids=[repr(c[0]) for c in CASES])
def test_commands_found(line, expected):
    assert found(line) == expected


# (command line, program, args, writes, overwrites, reads)
REDIRECTS = [
    ("echo x > a.txt 2>&1", "echo", ("x",), ("a.txt",), ("a.txt",), ()),
    ("echo x >> a.txt", "echo", ("x",), ("a.txt",), (), ()),
    (": > a.txt", ":", (), ("a.txt",), ("a.txt",), ()),
    ("> a.txt", "", (), ("a.txt",), ("a.txt",), ()),
    ("cat < a.txt", "cat", (), (), (), ("a.txt",)),
    ("x 2> e >| f &> g &>> h", "x", (), ("e", "f", "g", "h"), ("e", "f", "g"), ()),
    ("x >& log >&2 2>&- <&0", "x", (), ("log",), ("log",), ()),
    ('echo "2">"a b"', "echo", ("2",), ("a b",), ("a b",), ()),
    ("sudo >out rm x", "rm", ("x",), ("out",), ("out",), ()),
]


@pytest.mark.parametrize("line, program, args, writes, overwrites, reads", REDIRECTS)
def test_redirects(line, program, args, writes, overwrites, reads):
    (c,) = parse_commands(line)
    assert (c.program, c.args) == (program, args)
    assert (c.writes, c.overwrites, c.reads) == (writes, overwrites, reads)


def test_text_and_depth():
    commands = parse_commands("ls; sudo bash -c 'rm b' # note")
    assert [(c.text, c.depth) for c in commands] == [
        ("ls", 0),
        ("sudo bash -c 'rm b'", 0),
        ("rm b", 1),
    ]
    assert [c.depth for c in parse_commands("a $(b $(c))")] == [2, 1, 0]


@pytest.mark.parametrize(
    "line",
    [
        "eval eval eval eval eval rm x",
        "$($($($($($(rm x))))))",
        "find -exec find -exec eval eval eval rm x \\;",
        "$(" * 20000,
    ],
    ids=["eval", "substitution", "find", "many"],
)
def test_five_levels_is_too_deep(line):
    with pytest.raises(NestedTooDeep):
        parse_commands(line)


def test_four_levels_is_allowed_and_the_limit_can_change():
    assert parse_commands("eval eval eval eval rm x")[-1].depth == 4
    with pytest.raises(NestedTooDeep):
        parse_commands("eval rm x", max_depth=0)


@pytest.mark.parametrize("piece", list("'\"`\\$#()<>|&;{}= \n") + ["<<a\n", "`#`", "((", "-c "])
def test_odd_input_does_not_raise(piece):
    for line in (piece, piece * 500, "bash " + piece * 50, "sudo -u" + piece):
        try:
            parse_commands(line)
        except NestedTooDeep:
            pass


def test_plain_ascii_is_returned_as_is():
    line = "rm -rf build"
    assert normalize(line) is line


def test_a_long_line_is_quick():
    line = ("rm -rf " * 49999)[:49999]
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        parse_commands(line)
        best = min(best, time.perf_counter() - start)
    assert best < 0.1
