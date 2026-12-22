"""List the commands a shell command line would run.

parse_commands() sees through quoting, paths, wrappers, substitutions,
here-documents and strings handed to another shell. It only reads text that has
been through normalize(): it runs nothing and expands nothing, so variables,
globs, aliases and anything built at run time stay as written. Not a full grammar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Command:
    program: str  # base name, "" for a redirect with no command
    args: tuple[str, ...]
    writes: tuple[str, ...]  # targets of output redirects
    overwrites: tuple[str, ...]  # the writes that do not append
    reads: tuple[str, ...]  # targets of input redirects
    text: str  # the command as it was written
    depth: int  # 0 for the line itself, one more for each level of nesting


class NestedTooDeep(Exception):
    """Commands are nested deeper than max_depth."""


_PLAIN = r"""[^ \t\r\n'"\\$`;&|()<>#]"""
_DOLLAR = r"""\$(?!['"(])"""  # a dollar sign that opens nothing
_SHELL_WORD = re.compile(
    r"([ \t]*)"  # group 1: blanks, which end the word in progress
    rf"(?:((?:{_PLAIN}+|{_DOLLAR}{_PLAIN}*)(?:{_DOLLAR}{_PLAIN}*)*)"  # group 2: word text
    r"""|(\$?\(\([^()`$'";&|\n]*\)\)"""  # group 3: arithmetic, or else an operator
    r"""|\$\(|[<>]\(|\$?['"]|\\[\s\S]?"""
    r"|&&|\|\||\|&|;;|&>>|&>|>>|>\||>&|<<<|<<-|<<|<>|<&"
    r"|[\s\S]))?"
)

_COMMENT, _TICK_COMMENT = re.compile(r"[^\n]*"), re.compile(r"[^\n`]*")
_REDIRECTS = frozenset("> >> >| >& &> &>> < << <<- <<< <> <&".split())
_KEYWORDS = frozenset("if then else elif fi do done while until esac ! { }".split())
_SHELLS = frozenset(("sh", "bash", "zsh", "dash", "ksh"))
_QUOTED_ESCAPES = frozenset('"\\$`\n')  # what a backslash escapes in double quotes
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")

# wrapper: (short options that take a value, long options that take a value)
_WRAPPERS = {
    "sudo": ("CDghpRrTtUu", "chdir chroot close-from command-timeout group host "
                            "other-user prompt role type user"),
    "doas": ("aCu", ""), "command": ("", ""), "builtin": ("", ""), "nohup": ("", ""),
    "exec": ("a", ""), "time": ("fo", "format output"), "nice": ("n", "adjustment"),
    "env": ("CSu", "chdir split-string unset"), "timeout": ("ks", "kill-after signal"),
    "ionice": ("cnPpu", "class classdata pgid pid uid"), "stdbuf": ("eio", "error input output"),
    "xargs": ("adEILnPs", "arg-file delimiter max-args max-chars max-procs"),
}


def parse_commands(text: str, max_depth: int = 4) -> list[Command]:
    """Every command the line runs. Raises NestedTooDeep and nothing else."""
    out: list[Command] = []
    _Reader(text, 0, max_depth, out).read(0)
    return out


class _Reader:
    """Reads one level of command text and appends what it finds to out."""

    def __init__(self, text: str, depth: int, max_depth: int, out: list, closer: str = ""):
        if depth > max_depth:
            raise NestedTooDeep(f"commands nested more than {max_depth} deep")
        self.text, self.depth, self.max_depth, self.out = text, depth, max_depth, out
        self.closer = closer  # ")" or "`" when reading inside a substitution
        self.bodies: list = []  # here-documents that start after this line
        self.held = tuple([] for _ in range(6))  # per command: cleared, not replaced, for speed
        self.words, self.writes, self.overwrites, self.reads, self.markers, self.strings = self.held
        self._reset()

    def _child(self, text: str, closer: str = "") -> _Reader:
        return _Reader(text, self.depth + 1, self.max_depth, self.out, closer)

    def _reset(self) -> None:
        for held in self.held:
            held.clear()
        self.parts, self.redirect, self.start = None, "", -1  # word, pending operator, start

    def read(self, pos: int) -> int:
        """Read from pos to the closer or the end. Returns where reading stopped."""
        text = self.text
        tokens = _SHELL_WORD.finditer(text, pos)
        quoted, parens = False, 0  # inside double quotes, open parentheses
        while (match := next(tokens, None)) is not None:
            blanks, plain, op = match.groups()
            at, end = match.end(1), match.end()
            if quoted:
                self.parts.append(blanks)
                if op == self.closer or op not in ("$(", "`"):  # plain text, or the end
                    quoted = op != '"'
                    piece = plain or op or ""
                    if piece[:1] == "\\" and piece[1:] in _QUOTED_ESCAPES:  # drop the backslash
                        piece = piece[1:].strip("\n")
                    self.parts.append(piece if quoted else "")
                    continue
            elif blanks and self.parts is not None:
                self._end_word()
            if plain:
                self._add(plain, at)
            elif op is None:
                break
            elif op == self.closer and not parens:
                self._end_command(at)
                return end
            elif op in ("'", "$'"):
                close = text.find("'", end)
                close = len(text) if close < 0 else close
                self._add(text[end:close], at)
                tokens = _SHELL_WORD.finditer(text, close + 1)
            elif op in ('"', '$"'):
                self._add("", at)
                quoted = True
            elif op[0] == "\\":
                if op[1:] not in ("", "\n"):  # backslash-newline joins two lines
                    self._add(op[1:], at)
            elif op in ("$(", "<(", ">(", "`"):
                tokens = _SHELL_WORD.finditer(text, self._substitution(op, at, end))
            elif op.endswith("))") or (op == "#" and self.parts is not None):
                self._add(op, at)
            elif op == "#":  # a comment, which also ends at a closing backtick
                self._end_command(at)
                rest = _TICK_COMMENT if self.closer == "`" else _COMMENT
                tokens = _SHELL_WORD.finditer(text, rest.match(text, end).end())
            elif op in _REDIRECTS:
                self._redirect(op, at)
            else:  # a separator
                parens = max(0, parens + (op == "(") - (op == ")"))
                self._end_command(at)
                if op == "\n" and self.bodies:
                    tokens = _SHELL_WORD.finditer(text, self._skip_bodies(end))
        self._end_command(len(text))
        return len(text)

    def _add(self, piece: str, at: int) -> None:
        if self.parts is None:
            self.parts = []
            self.start = at if self.start < 0 else self.start
        self.parts.append(piece)

    def _substitution(self, op: str, at: int, body: int) -> int:
        """Read the commands inside $( ), ` `, <( ) or >( ). The word keeps the source text."""
        self._add("", at)
        end = self._child(self.text, "`" if op == "`" else ")").read(body)
        self.parts.append(self.text[at:end])
        return end

    def _redirect(self, op: str, at: int) -> None:
        number = "".join(self.parts or ())
        if number.isdigit() and self.text.endswith(number, 0, at):
            self.parts = None  # the 2 in 2>
        self._end_word()
        self.redirect = op
        self.start = at if self.start < 0 else self.start

    def _end_word(self) -> None:
        if self.parts is None:
            return
        word = "".join(self.parts)
        op, self.redirect, self.parts = self.redirect, "", None
        if not op:
            self.words.append(word)
        elif op in ("<<", "<<-"):
            self.markers.append((word, r"\t*" if op == "<<-" else ""))  # <<- allows tabs
        elif op == "<<<":
            self.strings.append(word)
        elif not (word.startswith(("<(", ">(")) or op == "<&"  # not files
                  or (op == ">&" and (word == "-" or word.isdigit()))):
            if op in ("<", "<>"):
                self.reads.append(word)
            if op != "<":
                self.writes.append(word)
                if op not in (">>", "&>>", "<>"):
                    self.overwrites.append(word)

    def _end_command(self, stop: int) -> None:
        self._end_word()
        if self.start >= 0:
            shell = self._emit(self.words, self.text[self.start : stop].rstrip())
            self.bodies += [(marker, tabs, shell) for marker, tabs in self.markers]
        self._reset()

    def _skip_bodies(self, pos: int) -> int:
        """Step over here-document bodies. A body read by a shell is parsed as commands."""
        for marker, tabs, shell in self.bodies:
            closing = re.compile(rf"^{tabs}{re.escape(marker)}\r*$", re.M)
            last = closing.search(self.text, pos)
            if shell:
                self._child(self.text[pos : last.start() if last else None]).read(0)
            pos = last.end() + 1 if last else len(self.text)
        self.bodies = []
        return pos

    def _emit(self, words, text: str) -> bool:
        """Append the command and any it starts itself. True if the program is a shell."""
        strings: list[str] = []  # command text handed to another shell
        index = _program_index(words, strings)
        if index < len(words) and words[index] not in ("for", "select", "case"):  # data
            program, args = _base_name(words[index]), tuple(words[index + 1 :])
        elif self.writes or self.reads:
            program, args = "", ()
        else:
            return False
        self.out.append(Command(program, args, tuple(self.writes), tuple(self.overwrites),
                                tuple(self.reads), text, self.depth))
        if program in _SHELLS:
            strings += [*_script_after_c(args), *self.strings]  # -c and <<<
        elif program == "eval":
            strings.append(" ".join(args))
        elif program == "find":
            for run in _find_runs(args):
                self._child("")._emit(run, " ".join(run))
        for string in strings:
            self._child(string).read(0)
        return program in _SHELLS


def _base_name(word: str) -> str:
    unknown = word.startswith(("$(", "`"))  # the name is only known at run time
    return word if unknown else word.replace("\\", "").rstrip("/").rsplit("/", 1)[-1]


def _program_index(words, strings: list[str]) -> int:
    """Step over assignments, keywords and wrappers to the program that runs."""
    index, count = 0, len(words)
    while index < count:
        word = words[index]
        if word in _KEYWORDS or ("=" in word and _ASSIGNMENT.match(word)):
            index += 1
            continue
        name = _base_name(word)
        if name not in _WRAPPERS:
            break
        after = _skip_options(words, index + 1, name, strings)
        looks_up = name == "command" and {"-v", "-V"} & set(words[index + 1 : after])
        if after >= count or looks_up:  # nothing is wrapped, as in "sudo -l"
            break
        index = after
    return index


def _skip_options(words, index: int, wrapper: str, strings: list[str]) -> int:
    (short, long), count = _WRAPPERS[wrapper], len(words)
    while index < count and words[index].startswith("-"):
        word = words[index]
        index += 1
        if word == "--":
            break
        if word.startswith("--"):
            option, joined, value = word[2:].partition("=")
            takes = option in long.split()
        else:
            at = next((i for i in range(1, len(word)) if word[i] in short), len(word))
            option, value = word[at : at + 1], word[at + 1 :]
            takes, joined = bool(option), value
        if takes and not joined:  # the value is the next word
            value = words[index] if index < count else ""
            index += 1
        if wrapper == "env" and option in ("S", "split-string"):
            strings.append(value)
    return index + 1 if wrapper == "timeout" else index  # timeout takes a duration first


def _script_after_c(args):
    """The command string of "sh -c", "bash -lc" and the like, as a list of none or one."""
    wants, index = False, 0
    while index < len(args) and args[index][:1] in ("-", "+"):
        word = args[index]
        index += 1
        if word in ("-", "--"):
            break
        if word in ("--rcfile", "--init-file"):
            index += 1
        elif not word.startswith("--"):
            wants = wants or "c" in word[1:]
            index += word[-1] in "oO"  # -o and -O take a name
    return args[index : index + 1] if wants else ()


def _find_runs(args):
    """The word lists that find runs through -exec and the like."""
    run = None
    for word in (*args, ";"):  # the added ";" closes a run left open
        if run is None:
            run = [] if word in ("-exec", "-execdir", "-ok", "-okdir") else None
        elif word == ";" or (word == "+" and run[-1:] == ["{}"]):
            yield run
            run = None
        else:
            run.append(word)
