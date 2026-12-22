"""What the words of one command mean to shell.py: wrappers, options, escapes.

Everything here takes words or text and returns words or text. It runs nothing.
"""

from __future__ import annotations

import re

KEYWORDS = frozenset("if then else elif fi do done while until esac ! { }".split())
SHELLS = frozenset(("sh", "bash", "zsh", "dash", "ksh"))
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")
_ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{1,2})|([0-7]{1,3})|u([0-9a-fA-F]{1,4})"
                     r"|U([0-9a-fA-F]{1,8})|([\s\S]))")
_LETTERS = dict(zip("abeEfnrtv\\'\"?", "\a\b\x1b\x1b\f\n\r\t\v\\'\"?"))
_C_OPTION = re.compile(r"(?:--command=|--command$|-[abd-zA-Z]*c)([\s\S]*)")  # su, runuser
_PRINT_FLAG, _SLOT = re.compile(r"-[neE]+|--"), re.compile(r"%[-+ #0-9.]*[sbqd]")

# wrapper: (short options that take a value, long options that take a value)
_WRAPPERS = {
    "sudo": ("CDghpRrTtUu", "chdir chroot close-from command-timeout group host "
                            "other-user prompt role type user"),
    "doas": ("aCu", ""), "command": ("", ""), "builtin": ("", ""), "nohup": ("", ""),
    "exec": ("a", ""), "time": ("fo", "format output"), "nice": ("n", "adjustment"),
    "env": ("CSu", "chdir split-string unset"), "timeout": ("ks", "kill-after signal"),
    "ionice": ("cnPpu", "class classdata pgid pid uid"), "stdbuf": ("eio", "error input output"),
    "xargs": ("adEILnPs", "arg-file delimiter max-args max-chars max-procs"),
    "flock": ("wE", "timeout wait conflict-exit-code"), "chroot": ("", ""),
    "setsid": ("", ""), "coproc": ("", ""), "watch": ("nq", "interval equexit"),
    "pkexec": ("u", "user"), "run0": ("ug", "user group"), "runuser": ("ugGsw", "user group"),
    "gosu": ("", ""), "su-exec": ("", ""),
}
# words a wrapper takes before the command: a duration, file, folder or user
_OPERANDS = dict.fromkeys(("timeout", "flock", "chroot", "gosu", "su-exec"), 1)


def unescape(text: str) -> str:
    """Decode the backslash escapes of $'...', echo and printf."""
    def one(match):
        hexed, octal, short, long, letter = match.groups()
        if letter:
            return _LETTERS.get(letter, match[0])
        code = int(octal, 8) if octal else int(hexed or short or long, 16)
        return chr(code) if code < 0xD800 or 0xDFFF < code <= 0x10FFFF else match[0]

    return _ESCAPE.sub(one, text) if "\\" in text else text


def printed(program: str, args) -> str:
    """The text echo or printf writes, near enough to read it as commands."""
    skip = 0
    while skip < len(args) and _PRINT_FLAG.fullmatch(args[skip]):
        skip += 1
    args = args[skip:]
    if program == "echo" or not args:
        return unescape(" ".join(args))
    values = iter(args[1:])
    filled = _SLOT.sub(lambda _: next(values, ""), args[0])  # the format is used once
    newline = "\n" in args[0] or "\\n" in args[0]
    return unescape(("\n" if newline else " ").join((filled, *values)))


def base_name(word: str) -> str:
    if "/" not in word and "\\" not in word:  # nearly every word
        return word
    unknown = word.startswith(("$(", "`"))  # the name is only known at run time
    return word if unknown else word.replace("\\", "").rstrip("/").rsplit("/", 1)[-1]


def program_index(words, strings: list[str]) -> int:
    """Step over assignments, keywords and wrappers to the program that runs."""
    index, count = 0, len(words)
    as_user = "-u" in words  # looked up once: a line can repeat "runuser"
    while index < count:
        word = words[index]
        if word in KEYWORDS or ("=" in word and ASSIGNMENT.match(word)):
            index += 1
            continue
        if word == "function" and index + 1 < count:  # the next word is the new name
            index += 2
            continue
        name = base_name(word)
        if name not in _WRAPPERS:
            break
        if name == "watch" or (name == "runuser" and not as_user):
            break  # these hand a string to a shell
        after = skip_options(words, index + 1, name, strings)
        if name == "coproc" and words[after + 1 : after + 2] == ["{"]:
            after += 1  # coproc NAME { ...; }
        looks_up = name == "command" and {"-v", "-V"} & set(words[index + 1 : after])
        if after >= count or looks_up:  # nothing is wrapped, as in "sudo -l"
            break
        index = after
    return index


def skip_options(words, index: int, wrapper: str, strings: list[str]) -> int:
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
    if wrapper == "flock" and words[index + 1 : index + 2] in (["-c"], ["--command"]):
        strings.extend(words[index + 2 : index + 3])
        return count  # the string is read by a shell, so flock stays the program
    return index + _OPERANDS.get(wrapper, 0)


def shell_input(args):
    """For a shell: the -c string, as a list of none or one, and whether stdin is commands."""
    wants, stdin, index = False, False, 0
    while index < len(args) and args[index][:1] in ("-", "+"):
        word = args[index]
        index += 1
        if word in ("-", "--"):
            break
        if word in ("--rcfile", "--init-file"):
            index += 1
        elif not word.startswith("--"):
            wants = wants or "c" in word[1:]
            stdin = stdin or "s" in word[1:]
            index += word[-1] in "oO"  # -o and -O take a name
    if wants:
        return args[index : index + 1], False
    return (), stdin or args[index : index + 1] in ((), ("/dev/stdin",))


def command_option(args):
    """The string after -c or --command, as a list of none or one."""
    for index, word in enumerate(args):
        if found := _C_OPTION.fullmatch(word):
            return [found[1]] if found[1] else args[index + 1 : index + 2]
    return []


def find_runs(args):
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
