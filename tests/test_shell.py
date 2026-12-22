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
    # inside [[ ]] and (( )) the signs < and > compare
    ("[[ $a > $b ]] && echo yes", ["[[ $a > $b ]]", "echo yes"]),
    ("if [[ $a < $b && $c > d ]]; then rm x; fi", ["[[ $a < $b && $c > d ]]", "rm x"]),
    ("[[ $x =~ ^(rm|mv)$ ]]", ["[[ $x =~ ^(rm|mv)$ ]]"]),
    ("echo [[ ; rm x ]]", ["echo [[", "rm x ]]"]),
    ("A=1 [[ ; rm x ]]", ["[[", "rm x ]]"]),
    ("(( a > b ))", ["(( a > b ))"]),
    ("(( $a > b )) && rm x", ["(( $a > b ))", "rm x"]),
    ("(( $a > $(rm x) ))", ["rm x", "(( $a > $(rm x) ))"]),
    ("for ((i=0; i<n; i++)); do ls; done", ["ls"]),
    ('echo "$(( $a > 1 ))"', ["echo $(( $a > 1 ))"]),
    ("((rm x); ls)", ["rm x", "ls"]),
    ("time [[ $a > $b ]]", ["[[ $a > $b ]]"]),
    ("(( x = 1 << $n ))\nrm x", ["(( x = 1 << $n ))", "rm x"]),
    ("[ a \\> b ]", ["[ a > b ]"]),
    # text piped into a shell
    ("cat <<EOF | sh\nrm x\nEOF", ["cat", "sh", "rm x"]),
    ("cat <<'EOF' | tee log | sudo bash\nrm x\nEOF", ["cat", "tee log", "bash", "rm x"]),
    ('cat <<< "rm x" | sh', ["cat", "sh", "rm x"]),
    ('echo "rm x" | sh', ["echo rm x", "sh", "rm x"]),
    ('echo -e "ls\\nrm x" | bash -s', ["echo -e ls\\nrm x", "bash -s", "ls", "rm x"]),
    ('printf "rm x\\n" | bash', ["printf rm x\\n", "bash", "rm x"]),
    ("printf '%s\\n' 'rm a' 'mv b' | sh", ["printf %s\\n rm a mv b", "sh", "rm a", "mv b"]),
    ('echo "rm x" | cat', ["echo rm x", "cat"]),
    ('echo "rm x" | sh run.sh', ["echo rm x", "sh run.sh"]),
    ('echo "rm x" || sh', ["echo rm x", "sh"]),
    ('echo "rm x"; sh', ["echo rm x", "sh"]),
    # what an unquoted here-document runs
    ("cat <<EOF\n$(rm x)\nEOF", ["cat", "rm x"]),
    ("cat <<EOF\nsay `rm x` now\nEOF", ["cat", "rm x"]),
    ("cat <<'EOF'\n$(rm x)\nEOF", ["cat"]),
    ("bash <<EOF\n\\$(rm x)\nEOF", ["bash", "rm x", "$(rm x)"]),
    ("cat <<E\\OF\n`rm x`\nEOF", ["cat"]),
    ("cat <<EOF\n\\$(rm x) $((1 > 0)) a > b\nEOF", ["cat"]),
    # su and more wrappers
    ('su -c "rm x"', ["su -c rm x", "rm x"]),
    ("su - deploy -lc 'rm x'", ["su - deploy -lc rm x", "rm x"]),
    ("su deploy", ["su deploy"]),
    ("flock /tmp/lock rm x", ["rm x"]),
    ("flock -w 5 /tmp/lock -c 'rm x'", ["flock -w 5 /tmp/lock -c rm x", "rm x"]),
    ("flock /tmp/lock", ["flock /tmp/lock"]),
    ("coproc rm x", ["rm x"]),
    ("coproc NAME { rm x; }", ["rm x"]),
    ("setsid -f rm x", ["rm x"]),
    ("chroot /mnt rm x", ["rm x"]),
    ("chroot /mnt", ["chroot /mnt"]),
    ("watch -n 1 rm x", ["watch -n 1 rm x", "rm x"]),
    ("watch 'ls; rm x'", ["watch ls; rm x", "ls", "rm x"]),
    ("pkexec --user deploy rm x", ["rm x"]),
    ("runuser -u deploy -- rm x", ["rm x"]),
    ("gosu deploy rm x", ["rm x"]),
    # $'...' escapes
    ("$'\\x72m' notes.txt", ["rm notes.txt"]),
    ("$'\\162\\155' x", ["rm x"]),
    ("$'r\\u006d' x", ["rm x"]),
    ("$'rm\\0zz' x", ["rm x"]),
    ("echo $'a\\'b'; rm x", ["echo a'b", "rm x"]),
    ("echo '\\x72m'", ["echo \\x72m"]),
    # nested backticks
    ("echo `echo \\`rm x\\``", ["rm x", "echo `rm x`", "echo `echo \\`rm x\\``"]),
    ('echo "`echo \\"rm x\\"`"', ["echo rm x", 'echo `echo \\"rm x\\"`']),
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
    ("[[ -n $a ]] > f", "[[", ("-n", "$a", "]]"), ("f",), ("f",), ()),
    ("(( a > b )) > f", "(( a > b ))", (), ("f",), ("f",), ()),
]


@pytest.mark.parametrize("line, program, args, writes, overwrites, reads", REDIRECTS)
def test_redirects(line, program, args, writes, overwrites, reads):
    (c,) = parse_commands(line)
    assert (c.program, c.args) == (program, args)
    assert (c.writes, c.overwrites, c.reads) == (writes, overwrites, reads)


@pytest.mark.parametrize(
    "line, program",
    [
        ("for x in a b; do echo $x; done > out.txt", "{}"),
        ("{ echo a; echo b; } > out.txt", "{}"),
        ("(echo a) > out.txt", "{}"),
        ("while read l; do echo $l; done < in.txt > out.txt", "{}"),
        ("if true; then echo a; fi > out.txt", "{}"),
        ("case $x in a) echo b;; esac > out.txt", "{}"),
        ("( (echo a) ) > out.txt", "{}"),
        ("(true) > out.txt", ""),
        ("{ :; } > out.txt", ""),
        ("() > out.txt", ""),
        ("(x=$(date)) > out.txt", ""),
        ("(echo a); > out.txt", ""),
        ("if a; then b; fi\n> out.txt", ""),
        ("case x in a) > out.txt;; esac", ""),
        ("case x in (a) > out.txt;; esac", ""),
    ],
)
def test_a_redirect_on_a_group(line, program):
    (c,) = [c for c in parse_commands(line) if c.writes]
    assert (c.program, c.overwrites) == (program, ("out.txt",))


@pytest.mark.parametrize("piece", ["! ", "runuser "])
def test_long_runs_of_keywords_and_wrappers_stay_quick(piece):
    start = time.process_time()
    parse_commands(piece * 3000 + "[[ " * 8000 + "-u")
    assert time.process_time() - start < 2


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
        "[[ $a > $b ]] && echo yes",
        "(( a > b ))",
        "(( $a > $b || $c < 2 ))",
        "echo $(( $a > 1 ))",
        "[ a \\> b ]",
    ],
)
def test_comparing_writes_and_reads_no_file(line):
    assert all(not c.writes and not c.reads for c in parse_commands(line))


@pytest.mark.parametrize(
    "line",
    [
        "eval eval eval eval echo $(date)",
        "eval eval eval eval echo `date`",
        "$($($($($(rm x)))))",
    ],
)
def test_a_plain_substitution_one_past_the_limit_is_read(line):
    assert max(c.depth for c in parse_commands(line)) == 5


@pytest.mark.parametrize(
    "line",
    [
        "eval eval eval eval echo $(echo $(date))",
        "eval eval eval eval echo `echo $(date)`",
        "eval eval eval eval echo $(eval ls)",
        "eval eval eval eval eval rm x",
        "$($($($($($(rm x))))))",
        "find -exec find -exec eval eval eval rm x \\;",
        "$(" * 20000,
    ],
    ids=["leaf-holds-sub", "leaf-tick-holds-sub", "leaf-holds-eval", "eval", "substitution", "find", "many"],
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


@pytest.mark.parametrize("piece", ["((", "[[;", "[[ a ]];", "`", "$'", "<<a;", "echo a|"])
def test_repeated_openers_stay_quick(piece):
    start = time.process_time()
    parse_commands((piece * 49999)[:49999])
    assert time.process_time() - start < 2


def test_a_long_line_is_quick():
    line = ("rm -rf " * 49999)[:49999]
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        parse_commands(line)
        best = min(best, time.perf_counter() - start)
    assert best < 0.1


@pytest.mark.parametrize(
    "line",
    [
        "function f { rm x; }; f",
        "function f() { rm x; }; f",
        "echo $[1<<2]\nrm x",
        "echo ${x:1<<2}\nrm x",
        'echo "${x:-"<<a"}"\nrm x',
        "a[1<<2]=3\nrm x",
        "echo $(case a in a) rm -rf y;; esac)",
        "echo ${x:- #}; rm x",
        "echo $${ ; rm x; echo }",
        "echo ${x:-$(rm y)}",
        "echo ${x:-`rm y`}",
        'echo "$(case a in (a) ls;; b) rm y;; esac)"',
        "echo $(case a in esac); rm x",
    ],
)
def test_forms_that_hid_a_command(line):
    assert "rm" in [command.program for command in parse_commands(line)]


@pytest.mark.parametrize(
    "text",
    [
        "".join(f"<<m{n}\nm{n}\n" for n in range(7_000))[:49_998],
        "${" * 24_000,
        '"' + "${" * 24_000,
        "a[()" * 6_000 + "]" * 6_000,
    ],
    ids=["here-documents", "open braces", "quoted braces", "subscripts"],
)
def test_long_input_is_read_in_time(text):
    start = time.perf_counter()
    parse_commands(text)
    assert time.perf_counter() - start < 1.0


@pytest.mark.parametrize(
    "line",
    [
        'for f do rm "$f"; done',
        "for ((i=0;i<3;i++)) do rm x; done",
        "for ((i=0;i<3;i++)) { rm x; }",
        "for ((;;)){ rm x; }",
        "select f do rm $f; done",
        "if [[ -f x ]] then rm x; fi",
        "while ((1)) do rm x; done",
        "while ((1))do rm x; done",
        "echo a\r# ; rm x",
        "ls \r#; rm -rf src",
        "echo ${ rm x; }",
        "echo ${| rm x; }",
        'echo "${ rm x; }"',
        "echo ${x:-${ rm x; }}",
        "cat <<E\n${ rm x; }\nE",
    ],
)
def test_a_command_after_a_head_a_cr_or_in_braces_is_found(line):
    assert "rm" in [command.program for command in parse_commands(line)]


@pytest.mark.parametrize(
    "line",
    ["echo do then rm", "echo for x do rm", "for x in do rm; do :; done", "echo ]] then rm"],
)
def test_do_and_then_as_plain_words_start_no_command(line):
    assert "rm" not in [command.program for command in parse_commands(line)]


def test_a_cr_before_a_new_line_is_not_part_of_a_word():
    assert [c.args for c in parse_commands("echo a\r\nls b\r")] == [("a",), ("b",)]
