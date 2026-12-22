"""List the commands a shell command line would run.

parse_commands() sees through quoting, paths, wrappers, substitutions,
here-documents and strings handed to another shell. It only reads text that has
been through normalize(): it runs nothing and expands nothing, so variables,
globs, aliases and anything built at run time stay as written. Not a full grammar.

What counts as a level of nesting: a substitution ($( ), backticks, <( ), >( ),
also inside a here-document), a string another shell reads (-c, eval, watch, a
here-document, here-string or piped text) and a find -exec. The limit is four.
A substitution that holds only plain commands is still read when it is one past
the limit: only one that holds another shell string or substitution is refused.

A redirect on a whole group or loop, as in "( ... ) > f" or "done < f", is its
own entry with the program name "{}", so its writes and reads are still checked.
The name stays "", as for a bare redirect, when no command in the group prints
anything: each is ":" or "true", or there is none.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from functools import lru_cache
from typing import NamedTuple

from .shell_words import (KEYWORDS, SHELLS, base_name, command_option, find_runs, printed,
                          program_index, shell_input, skip_options, unescape)


class Command(NamedTuple):  # a tuple, which is much quicker to build than a dataclass
    program: str  # base name; "" for a redirect with no command, "{}" for one on a group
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

_COMMENT = re.compile(r"[^\n]*")
# the body of a backtick substitution, and the backslashes it loses before it is read
_TICK_BODY = re.compile(r"[^`\\]*(?:\\[\s\S][^`\\]*)*\\?")
_TICK_ESCAPE, _QUOTED_TICK_ESCAPE = re.compile(r"\\([`$\\])"), re.compile(r'\\([`$\\"])')
_EXPANSION = re.compile(r"\\[\s\S]|\$\(|`")  # in the body of a here-document
_ANSI_BODY = re.compile(r"[^'\\]*(?:\\[\s\S][^'\\]*)*\\?")  # inside $'...'
_QUOTED_MARKER = re.compile(r"""[ \t]*[^ \t\n;&|<>()'"\\]*['"\\]""")
_TEST_END = re.compile(r"\]\](?<=\s\]\])(?=[\s;&|)<>`]|\Z)")
_REDIRECTS = frozenset("> >> >| >& &> &>> < << <<- <<< <> <&".split())
_QUOTED_ESCAPES = frozenset('"\\$`\n')  # what a backslash escapes in double quotes
_CLOSERS = {"}": ("{",), "fi": ("if",), "esac": ("case",),
            "done": ("for", "select", "while", "until")}
_OPENERS = frozenset(opener for openers in _CLOSERS.values() for opener in openers)
_LEADING = KEYWORDS | _OPENERS | {"time"}  # words that can stand before a group
_SILENT = frozenset(("", ":", "true"))  # they print nothing


def parse_commands(text: str, max_depth: int = 4) -> list[Command]:
    """Every command the line runs. Raises NestedTooDeep and nothing else."""
    out: list[Command] = []
    _Reader(text, 0, max_depth, out).read(0)
    return out


class _Reader:
    """Reads one level of command text and appends what it finds to out."""

    def __init__(self, text: str, depth: int, max_depth: int, out: list, closer: str = "",
                 substitution: bool = False):
        if depth > max_depth + substitution:  # one past the limit can be read, not nested in
            raise NestedTooDeep(f"commands nested more than {max_depth} deep")
        self.text, self.depth, self.max_depth, self.out = text, depth, max_depth, out
        self.closer = closer  # ")" when reading inside a substitution
        self.compare = 0  # before this index, inside [[ ]] or (( )), operators are only text
        self.feed, self.sink = [], []  # text piped along, and a mark that a shell reads it
        self.bodies: list = []  # here-documents that start after this line
        self.groups: list = []  # open groups, as (what opened it, loud at that point)
        self.loud = 0  # commands of this level that may print something
        self.held = tuple([] for _ in range(6))  # per command: cleared, not replaced, for speed
        self.words, self.writes, self.overwrites, self.reads, self.markers, self.strings = self.held
        self._reset()

    def _child(self, text: str, closer: str = "", substitution: bool = False) -> _Reader:
        return _Reader(text, self.depth + 1, self.max_depth, self.out, closer, substitution)

    def _reset(self) -> None:
        for held in self.held:
            if held:
                held.clear()
        self.parts, self.redirect, self.start = None, "", -1  # word, pending operator, start
        self.group = ""  # the program name of a redirect that has no command here

    def _close(self, openers: tuple[str, ...]) -> None:
        if self.groups and self.groups[-1][0] in openers:
            self.group = "{}" if self.loud > self.groups.pop()[1] else ""

    def _case_pattern(self, at: int) -> bool:
        """True if the "(" at this index only starts a case pattern."""
        if not self.groups or self.groups[-1][0] != "case":
            return False
        while at and self.text[at - 1] in " \t\r\n":
            at -= 1
        return self.text.endswith(("in", ";;", ";&"), 0, at)

    def _keywords(self) -> None:
        """Note the groups that the leading words of a command open and close."""
        for word in self.words:
            if word in _OPENERS:
                self.groups.append((word, self.loud))
            elif word in _CLOSERS:
                self._close(_CLOSERS[word])
            elif word not in _LEADING:
                break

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
                if plain == "[[" and self._starts_command():
                    ends = _marks(text)[1]
                    after = bisect_right(ends, at)
                    self.compare = ends[after] if after < len(ends) else self.compare
                self._add(plain, at)
            elif op is None:
                break
            elif op == self.closer and not parens and at >= self.compare:
                self._end_command(at)
                return end
            elif op == "'":
                close = text.find("'", end)
                close = len(text) if close < 0 else close
                self._add(text[end:close], at)
                tokens = _SHELL_WORD.finditer(text, close + 1)
            elif op == "$'":
                body = _ANSI_BODY.match(text, end)
                self._add(unescape(body[0]).split("\0", 1)[0], at)  # bash stops at a NUL
                tokens = _SHELL_WORD.finditer(text, body.end() + 1)
            elif op in ('"', '$"'):
                self._add("", at)
                quoted = True
            elif op[0] == "\\":
                if op[1:] not in ("", "\n"):  # backslash-newline joins two lines
                    self._add(op[1:], at)
            elif op == "$(" and (stop := _math_end(text, at + 1)):
                self.compare = max(self.compare, stop + 1)  # $(( )) is arithmetic
                self._add(op, at)
            elif op in ("$(", "`") or (op in ("<(", ">(") and at >= self.compare):
                self._add("", at)
                stop = self._substitution(text, end, op == "`", quoted)
                self.parts.append(text[at:stop])  # the word keeps the source text
                tokens = _SHELL_WORD.finditer(text, stop)
            elif at < self.compare:
                self._add(op, at)
            elif op == "(" and self._starts_command() and (stop := _math_end(text, at)):
                self.compare = stop + 1
                self._add(op, at)
            elif op.endswith("))") or (op == "#" and self.parts is not None):
                self._add(op, at)
            elif op == "#":  # a comment
                self._end_command(at)
                tokens = _SHELL_WORD.finditer(text, _COMMENT.match(text, end).end())
            elif op in _REDIRECTS:
                self._redirect(op, at)
            else:  # a separator
                parens = max(0, parens + (op == "(") - (op == ")"))
                self._end_command(at, op in ("|", "|&"))
                if op == "(" and not self._case_pattern(at):
                    self.groups.append((op, self.loud))
                elif op == ")":
                    self._close(("(",))  # the ")" of a case pattern closes nothing
                if op == "\n" and self.bodies:
                    tokens = _SHELL_WORD.finditer(text, self._skip_bodies(end))
        self._end_command(len(text))
        return len(text)

    def _add(self, piece: str, at: int) -> None:
        if self.parts is None:
            self.parts = []
            self.start = at if self.start < 0 else self.start
        self.parts.append(piece)

    def _starts_command(self) -> bool:
        """True where a shell would take [[ or (( as its own syntax."""
        return self.parts is None and not self.redirect and all(  # from the end: quick to fail
            word in KEYWORDS or word in ("for", "time") for word in reversed(self.words))

    def _substitution(self, text: str, body: int, tick: bool, quoted: bool = False) -> int:
        """Read the commands of the substitution that starts at body. Returns where it ends."""
        if not tick:
            return self._child(text, ")", True).read(body)
        inner = _TICK_BODY.match(text, body)  # one level of backslashes comes off
        escape = _QUOTED_TICK_ESCAPE if quoted else _TICK_ESCAPE
        self._child(escape.sub(r"\1", inner[0]), "", True).read(0)
        return min(inner.end() + 1, len(text))

    def _expand(self, body: str) -> None:
        """Run the $( ) and ` ` of an unquoted here-document. The rest of it is data."""
        pos = 0
        while found := _EXPANSION.search(body, pos):
            pos = found.end()
            if found[0] == "`" or (found[0] == "$(" and not _math_end(body, found.start() + 1)):
                pos = self._substitution(body, pos, found[0] == "`")

    def _redirect(self, op: str, at: int) -> None:
        number = "".join(self.parts or ())
        if number.isdigit() and self.text.endswith(number, 0, at):
            self.parts = None  # the 2 in 2>
        self._end_word()
        self.redirect = op
        if op in ("<<", "<<-"):
            self.quoted_marker = bool(_QUOTED_MARKER.match(self.text, at + len(op)))
        self.start = at if self.start < 0 else self.start

    def _end_word(self) -> None:
        if self.parts is None:
            return
        word = "".join(self.parts)
        op, self.redirect, self.parts = self.redirect, "", None
        if not op:
            self.words.append(word)
        elif op in ("<<", "<<-"):
            tabs = r"\t*" if op == "<<-" else ""  # <<- allows tabs
            self.markers.append((word, tabs, self.quoted_marker))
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

    def _end_command(self, stop: int, piped: bool = False) -> None:
        self._end_word()
        if self.start >= 0:
            if self.words and self.words[0] in _LEADING:
                self._keywords()
            shell = self._emit(self.words, self.text[self.start : stop].rstrip(), piped)
            if self.markers:
                self.bodies += [(*marker, shell, self.sink) for marker in self.markers]
            if not piped and (self.feed or self.sink or self.markers):  # the pipeline ends
                self.feed, self.sink = [], []
        self._reset()

    def _skip_bodies(self, pos: int) -> int:
        """Step over here-document bodies. A body that reaches a shell is parsed as commands."""
        for marker, tabs, quoted, shell, sink in self.bodies:
            closing = re.compile(rf"^{tabs}{re.escape(marker)}\r*$", re.M)
            last = closing.search(self.text, pos)
            body = self.text[pos : last.start() if last else None]
            if not quoted:
                self._expand(body)
            if shell or sink:  # an unquoted body loses one level of backslashes on the way
                self._child(body if quoted else _TICK_ESCAPE.sub(r"\1", body)).read(0)
            pos = last.end() + 1 if last else len(self.text)
        self.bodies = []
        return pos

    def _emit(self, words, text: str, piped: bool = False) -> bool:
        """Append the command and any it starts itself. True if the program is a shell."""
        strings: list[str] = []  # command text handed to another shell
        index = program_index(words, strings)
        if index < len(words) and words[index] not in ("for", "select", "case"):  # data
            program, args = base_name(words[index]), tuple(words[index + 1 :])
        elif self.writes or self.reads:
            program, args = self.group, ()
        else:
            return False
        if program not in _SILENT:
            self.loud += 1
        self.out.append(Command(program, args, tuple(self.writes), tuple(self.overwrites),
                                tuple(self.reads), text, self.depth))
        shell = program in SHELLS
        if shell:
            script, stdin = shell_input(args)
            strings += [*script, *self.strings]  # -c and <<<
            if stdin:  # what was piped in is commands
                strings += self.feed
                self.feed.clear()
                self.sink.append(True)
        elif piped:  # this may be the text a later shell reads
            self.feed += self.strings
            if program in ("echo", "printf"):
                self.feed.append(printed(program, args))
        if program == "eval":
            strings.append(" ".join(args))
        elif program == "watch":  # it joins its words and hands them to sh
            strings.append(" ".join(args[skip_options(args, 0, "watch", []) :]))
        elif program in ("su", "runuser"):
            strings += command_option(args)
        elif program == "find":
            for run in find_runs(args):
                self._child("")._emit(run, " ".join(run))
        for string in strings:
            self._child(string).read(0)
        return shell


@lru_cache(maxsize=8)
def _marks(text: str):
    """Where each "(" closes, and where each "]]" that can end a test starts."""
    opens, closes = [], {}
    for match in re.finditer(r"[()]", text):
        if match[0] == "(":
            opens.append(match.start())
        elif opens:
            closes[opens.pop()] = match.start()
    return closes, [match.start() for match in _TEST_END.finditer(text)]


def _math_end(text: str, at: int) -> int:
    """Index of the last ")" of the "((" at text[at]. 0 if it is not arithmetic."""
    close = _marks(text)[0].get(at + 1) if text.startswith("((", at) else None
    return close + 1 if close is not None and text.startswith(")", close + 1) else 0
