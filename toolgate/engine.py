"""Rule loading, linting and the allow, warn or block decision."""

from __future__ import annotations

import functools
import os
import re
import sys
from typing import Any

import yaml

try:  # Python 3.11+
    from re import _constants as _sre_c
    from re import _parser as _sre_p
except ImportError:  # Python 3.10
    import sre_constants as _sre_c
    import sre_parse as _sre_p

from .normalize import normalize, split_command
from .shell import Command, NestedTooDeep, parse_commands
from .types import INPUT_CAP, OVER_CAP_REASON, Decision, Rule, RuleLoadError

# The keys of a match set. A set takes keys from one of these three groups only.
COMMAND_KEYS = ("programs", "args", "sources", "last_arg", "reads", "writes", "overwrites")
FILE_KEYS = ("path", "tool")
OLD_KEYS = ("command_pattern", "command_pattern_all", "path_pattern", "command_unless")
MATCH_KEYS = COMMAND_KEYS + FILE_KEYS + OLD_KEYS
ACTIONS = ("block", "warn")
_RULE_KEYS = ("id", "tools", "match", "action", "message", "cite")

# ---------------------------------------------------------------------------
# Regex lint: reject nested quantifiers.
#
# A repeat that can run more than once (max > 1) must not hold, anywhere
# inside its body, another repeat that can run more than once. The same goes
# for an alternation whose branches can start with the same character. Both
# shapes can backtrack exponentially on crafted input.
# ---------------------------------------------------------------------------

_ALPHABET = range(256)
_REPEATS = {_sre_c.MAX_REPEAT, _sre_c.MIN_REPEAT}
if hasattr(_sre_c, "POSSESSIVE_REPEAT"):
    _REPEATS.add(_sre_c.POSSESSIVE_REPEAT)
_MANY = _sre_c.MAXREPEAT


def _category_set(cat) -> set[int]:
    name = str(cat)
    base = {
        "CATEGORY_DIGIT": lambda c: chr(c) in "0123456789",
        "CATEGORY_SPACE": lambda c: chr(c) in " \t\n\r\f\v",
        "CATEGORY_WORD": lambda c: chr(c).isascii() and (chr(c).isalnum() or chr(c) == "_"),
    }
    key = name.replace("CATEGORY_NOT_", "CATEGORY_")
    pred = base.get(key)
    if pred is None:
        return set(_ALPHABET)
    members = {c for c in _ALPHABET if pred(c)}
    return set(_ALPHABET) - members if "NOT_" in name else members


def _fold(chars: set[int], ignorecase: bool) -> set[int]:
    if not ignorecase:
        return chars
    out = set(chars)
    for c in chars:
        out.add(ord(chr(c).lower()) if ord(chr(c).lower()) < 256 else c)
        out.add(ord(chr(c).upper()) if ord(chr(c).upper()) < 256 else c)
    return out


def _first(seq, ic: bool) -> tuple[set[int], bool]:
    """Return (characters a match of seq can start with, seq can be empty)."""
    acc: set[int] = set()
    for op, av in seq:
        chars, nullable = _first_op(op, av, ic)
        acc |= chars
        if not nullable:
            return acc, False
    return acc, True


def _first_op(op, av, ic: bool) -> tuple[set[int], bool]:
    if op == _sre_c.LITERAL:
        return _fold({av} if av < 256 else set(), ic), False
    if op == _sre_c.NOT_LITERAL:
        return set(_ALPHABET) - _fold({av}, ic), False
    if op == _sre_c.ANY:
        return set(_ALPHABET), False
    if op == _sre_c.IN:
        chars: set[int] = set()
        negate = False
        for iop, iav in av:
            if iop == _sre_c.NEGATE:
                negate = True
            elif iop == _sre_c.LITERAL:
                chars.add(iav)
            elif iop == _sre_c.RANGE:
                chars |= set(range(iav[0], min(iav[1], 255) + 1))
            elif iop == _sre_c.CATEGORY:
                chars |= _category_set(iav)
        chars = _fold(chars, ic)
        return (set(_ALPHABET) - chars if negate else chars), False
    if op == _sre_c.SUBPATTERN:
        return _first(av[-1], ic)
    if op == _sre_c.BRANCH:
        acc: set[int] = set()
        nullable = False
        for branch in av[1]:
            chars, n = _first(branch, ic)
            acc |= chars
            nullable = nullable or n
        return acc, nullable
    if op in _REPEATS:
        lo, _hi, body = av
        chars, n = _first(body, ic)
        return chars, (lo == 0 or n)
    if op == _sre_c.GROUPREF:
        return set(_ALPHABET), True
    # Anchors, lookarounds and other zero-width items.
    return set(), True


def _repeats_inside(seq) -> bool:
    """True if seq holds a repeat that can run more than once."""
    for op, av in seq:
        if op in _REPEATS:
            if av[1] > 1 or _repeats_inside(av[2]):
                return True
        elif op == _sre_c.SUBPATTERN:
            if _repeats_inside(av[-1]):
                return True
        elif op == _sre_c.BRANCH:
            if any(_repeats_inside(b) for b in av[1]):
                return True
        elif op in (_sre_c.ASSERT, _sre_c.ASSERT_NOT):
            if _repeats_inside(av[1]):
                return True
    return False


_GROUP_PREFIX = re.compile(r"\?(?:P<[^>]*>|<[=!]|[:=!>]|[a-zA-Z\-]+:)")
_FLAG_GROUP = re.compile(r"\?[a-zA-Z]+\)")
_BRACES = re.compile(r"\{(\d*)(,?)(\d*)\}")


def _scan_groups(pattern: str):
    """Yield (body, pipe_offsets, repeats) for every group in the source.

    Reading the source, not the parsed tree, keeps alternations the parser
    would merge, such as (a|a) or (a|ab). repeats is True when the group is
    followed by a quantifier that allows more than one pass.
    """
    stack: list[list] = []  # [body_start, [pipe indices]]
    i, n = 0, len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "[":
            i += 1
            if i < n and pattern[i] == "^":
                i += 1
            if i < n and pattern[i] == "]":
                i += 1
            while i < n and pattern[i] != "]":
                i += 2 if pattern[i] == "\\" else 1
            i += 1
            continue
        if ch == "(":
            body = i + 1
            m = _FLAG_GROUP.match(pattern, body)
            if m:
                i = m.end()
                continue
            m = _GROUP_PREFIX.match(pattern, body)
            if m:
                body = m.end()
            stack.append([body, []])
            i = body
            continue
        if ch == "|" and stack:
            stack[-1][1].append(i)
        elif ch == ")" and stack:
            body, pipes = stack.pop()
            rest = pattern[i + 1 :]
            repeats = rest[:1] in ("*", "+")
            if rest[:1] == "{":
                m = _BRACES.match(rest)
                if m:
                    lo, comma, hi = m.groups()
                    repeats = (not hi) if comma else int(lo or 0) > 1
                    if comma and hi:
                        repeats = int(hi) > 1
            yield pattern[body:i], [p - body for p in pipes], repeats
        i += 1


def _overlapping_branches(pattern: str, ic: bool) -> bool:
    """True if a quantified group holds an alternation whose branches can
    start with the same character."""
    groups = list(_scan_groups(pattern))
    flags = re.IGNORECASE if ic else 0
    for body, pipes, repeats in groups:
        if not repeats:
            continue
        # Every group inside a repeated group is itself repeated.
        for inner, ipipes, _ in groups:
            if inner not in body or not ipipes:
                continue
            cuts = [-1] + ipipes + [len(inner)]
            seen: set[int] = set()
            for lo, hi in zip(cuts, cuts[1:]):
                try:
                    chars, _n = _first(_sre_p.parse(inner[lo + 1 : hi], flags), ic)
                except Exception:
                    continue
                if seen & chars:
                    return True
                seen |= chars
    return False


def _find_nested(seq, ic: bool) -> str | None:
    """Return a reason string if seq holds a risky nested quantifier."""
    for op, av in seq:
        if op in _REPEATS:
            lo, hi, body = av
            if hi > 1:
                if _repeats_inside(body):
                    return "nested quantifier (a quantified group holds a quantifier)"
            reason = _find_nested(body, ic)
            if reason:
                return reason
        elif op == _sre_c.SUBPATTERN:
            reason = _find_nested(av[-1], ic)
            if reason:
                return reason
        elif op == _sre_c.BRANCH:
            for branch in av[1]:
                reason = _find_nested(branch, ic)
                if reason:
                    return reason
        elif op in (_sre_c.ASSERT, _sre_c.ASSERT_NOT):
            reason = _find_nested(av[1], ic)
            if reason:
                return reason
    return None


def lint_regex(pattern: str, ignorecase: bool = False) -> str | None:
    """Return None if the regex compiles and is safe, else a reason string.

    Set ignorecase for a regex that will be matched with case ignored.
    """
    flags = re.IGNORECASE if ignorecase else 0
    try:
        re.compile(pattern, flags)
        parsed = _sre_p.parse(pattern, flags)
    except (re.error, ValueError, RecursionError, OverflowError) as exc:
        return f"regex does not compile: {exc}"
    ic = bool(parsed.state.flags & re.IGNORECASE)
    reason = _find_nested(parsed, ic)
    if reason is None and _overlapping_branches(pattern, ic):
        reason = "overlapping alternation under a quantifier"
    if reason:
        return f"{reason}: {pattern!r}"
    return None


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------


# Each pattern is compiled once, when its rule loads, and reused after that.
_compile = functools.lru_cache(maxsize=None)(re.compile)


def _check_pattern(file, rule_id, label, value, ignorecase: bool = False) -> None:
    if not isinstance(value, str):
        raise RuleLoadError(file, rule_id, f"{label} must hold a regex string")
    reason = lint_regex(value, ignorecase)
    if reason:
        raise RuleLoadError(file, rule_id, f"{label}: {reason}")
    if ignorecase:
        _compile(value, re.IGNORECASE)
    else:
        _compile(value)


def _check_list(file, rule_id, label, value) -> None:
    if not isinstance(value, list) or not value:
        raise RuleLoadError(file, rule_id, f"{label} must be a non-empty list")


def _check_set(file, rule_id, match: dict, number: int | None = None) -> None:
    """Check one match set. number is its place inside any, counted from 1."""
    where = "" if number is None else f"match set {number} of any: "
    prefix = "match key" if number is None else f"match set {number} of any, key"
    for key in match:
        if key == "any":
            raise RuleLoadError(file, rule_id, f"{prefix} any: cannot sit inside another any")
        if key not in MATCH_KEYS:
            raise RuleLoadError(file, rule_id, f"{where}unknown match key {key!r}")

    groups = (COMMAND_KEYS, FILE_KEYS, OLD_KEYS)
    if sum(any(key in group for key in match) for group in groups) > 1:
        raise RuleLoadError(
            file, rule_id, f"{where}match keys {', '.join(match)} mix different kinds of set"
        )
    if "tool" in match and "path" not in match:
        raise RuleLoadError(file, rule_id, f"{prefix} tool needs the key path beside it")

    for key, value in match.items():
        label = f"{prefix} {key}"
        if key == "programs":
            _check_list(file, rule_id, label, value)
            if not all(isinstance(item, str) for item in value):
                raise RuleLoadError(file, rule_id, f"{label} must hold program names as strings")
        elif key in ("args", "command_pattern_all"):
            _check_list(file, rule_id, label, value)
            for item in value:
                _check_pattern(file, rule_id, label, item)
        else:
            _check_pattern(file, rule_id, label, value, ignorecase=key == "tool")


def _check_match(file, rule_id, match: Any) -> None:
    if not isinstance(match, dict) or not match:
        raise RuleLoadError(file, rule_id, "match must be a non-empty mapping")
    if "any" not in match:
        _check_set(file, rule_id, match)
        return
    if len(match) > 1:
        raise RuleLoadError(file, rule_id, "match key any must be the only key in match")
    _check_list(file, rule_id, "match key any", match["any"])
    for number, item in enumerate(match["any"], 1):
        if not isinstance(item, dict) or not item:
            raise RuleLoadError(
                file, rule_id, f"match set {number} of any, key any: needs a non-empty mapping"
            )
        _check_set(file, rule_id, item, number)


def _build_rule(file, raw: Any, index: int) -> Rule:
    if not isinstance(raw, dict):
        raise RuleLoadError(file, None, f"rule number {index + 1} is not a mapping")
    rid = raw.get("id")
    if not isinstance(rid, str) or not rid.strip():
        raise RuleLoadError(file, None, f"rule number {index + 1} is missing an id")

    unknown = sorted(str(k) for k in raw if k not in _RULE_KEYS)
    if unknown:
        raise RuleLoadError(file, rid, f"unknown rule field: {', '.join(unknown)}")

    action = raw.get("action")
    if action not in ACTIONS:
        raise RuleLoadError(
            file, rid, f"unknown action {action!r}, expected one of: {', '.join(ACTIONS)}"
        )

    tools = raw.get("tools", ["*"])
    if isinstance(tools, str):
        tools = [tools]
    if (
        not isinstance(tools, (list, tuple))
        or not tools
        or not all(isinstance(t, str) and t for t in tools)
    ):
        raise RuleLoadError(file, rid, "tools must be a non-empty list of tool names")

    match = raw.get("match")
    _check_match(file, rid, match)

    message = raw.get("message", "")
    cite = raw.get("cite")
    if not isinstance(message, str):
        raise RuleLoadError(file, rid, "message must be a string")
    if cite is not None and not isinstance(cite, str):
        raise RuleLoadError(file, rid, "cite must be a string")

    return Rule(
        id=rid,
        tools=tuple(tools),
        match=dict(match),
        action=action,
        message=message,
        cite=cite,
    )


def load_rules(path) -> list[Rule]:
    """Load and check a rules file. Raises RuleLoadError; never returns part of a set."""
    file = str(path)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise RuleLoadError(file, None, f"cannot read rules file: {exc}") from exc

    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RuleLoadError(file, None, f"invalid YAML: {exc}") from exc

    if isinstance(doc, dict) and set(doc) == {"rules"}:
        doc = doc["rules"]
    if not isinstance(doc, list):
        raise RuleLoadError(file, None, "expected a list of rules under a top-level 'rules' key")

    rules: list[Rule] = []
    seen: set[str] = set()
    for index, raw in enumerate(doc):
        rule = _build_rule(file, raw, index)
        if rule.id in seen:
            raise RuleLoadError(file, rule.id, "duplicate rule id")
        seen.add(rule.id)
        rules.append(rule)
    return rules


# ---------------------------------------------------------------------------
# Decision
# ---------------------------------------------------------------------------

PATH_FIELDS = ("path", "file_path")


def _log(line: str) -> None:
    print(line, file=sys.stderr)


def _text_fields(call: dict) -> tuple[Any, dict]:
    """Return (command, {field: path}) from a tool call, raw and unchecked."""
    inp = call.get("input")
    if not isinstance(inp, dict):
        inp = {}
    paths = {k: inp[k] for k in PATH_FIELDS if inp.get(k) is not None}
    return inp.get("command"), paths


def _sets(match: dict) -> list[dict]:
    """The sets of a match: those under any, or else the match itself."""
    return match["any"] if "any" in match else [match]


def _is_command_set(match: dict) -> bool:
    return any(key in match for key in COMMAND_KEYS)


def _has_key(rule: Rule, keys: tuple[str, ...]) -> bool:
    try:
        return any(key in m for m in _sets(rule.match) for key in keys)
    except Exception:  # a broken rule raises again when matched, and is handled there
        return False


def _needs_commands(rule: Rule) -> bool:
    return _has_key(rule, COMMAND_KEYS)


def _needs_segments(rule: Rule) -> bool:
    return _has_key(rule, ("command_pattern", "command_pattern_all"))


def _needs_command_text(rule: Rule) -> bool:
    return _needs_commands(rule) or _needs_segments(rule)


def _needs_paths(rule: Rule) -> bool:
    return _has_key(rule, ("path", "path_pattern"))


def _by_program(commands: list[Command]) -> dict[str, list[Command]]:
    """Each distinct command once, under its program. No key reads the text or the depth."""
    distinct = {(c.program, c.args, c.writes, c.overwrites, c.reads): c for c in commands}
    grouped: dict[str, list[Command]] = {}
    for command in distinct.values():
        grouped.setdefault(command.program, []).append(command)
    return grouped


def _found(pattern: str, texts) -> bool:
    regex = _compile(pattern)
    return any(regex.search(text) for text in texts)


# -t, alone or in a cluster such as -vt, or --target-directory, with or without its value.
_TARGET_FIRST = re.compile(r"-[a-zA-Z]*t|--target-directory(?:=|$)")


def _sources(args: tuple[str, ...]) -> list[str]:
    """What a copy or move reads: the plain arguments before the last one, or all
    of them when the target folder is named by an option."""
    plain = [a for a in args if not a.startswith("-")]
    return plain if any(map(_TARGET_FIRST.match, args)) else plain[:-1]


def _command_holds(m: dict, command: Command) -> bool:
    """True if this one command satisfies every key of a command set."""
    if "programs" in m and command.program not in m["programs"]:
        return False
    if "args" in m:
        joined = " ".join(command.args)
        for pattern in m["args"]:
            if not (_found(pattern, command.args) or _found(pattern, (joined,))):
                return False
    if "sources" in m and not _found(m["sources"], _sources(command.args)):
        return False
    if "last_arg" in m:
        plain = [a for a in command.args if not a.startswith("-")]
        # A command with no plain argument has an empty last argument.
        if not _found(m["last_arg"], plain[-1:] or [""]):
            return False
    for key in ("reads", "writes", "overwrites"):
        if key in m and not _found(m[key], getattr(command, key)):
            return False
    return True


def _old_set_matches(m: dict, command: str | None, segments: list[str], paths: list[str]) -> bool:
    positive = False

    if "command_pattern" in m or "command_pattern_all" in m:
        positive = True
        if command is None:
            return False
        pattern = m.get("command_pattern")
        needed = [_compile(p) for p in m.get("command_pattern_all", ())]
        first = None if pattern is None else _compile(pattern)
        # The whole string first, then each segment on its own.
        for candidate in [command] + segments:
            if first is not None and not first.search(candidate):
                continue
            if all(p.search(candidate) for p in needed):
                break
        else:
            return False

    if "path_pattern" in m:
        positive = True
        if not _found(m["path_pattern"], paths):
            return False

    if not positive:
        return False
    if "command_unless" in m and command is not None:
        if _compile(m["command_unless"]).search(command):
            return False
    return True


def _rule_matches(
    rule: Rule,
    tool: str,
    command: str | None,
    segments: list[str],
    paths: list[str],
    commands: dict[str, list[Command]] | None,
) -> bool:
    """True if the rule fires. One matching set is enough; a set needs all its keys."""
    for m in _sets(rule.match):
        if _is_command_set(m):
            # No command field means no match. A command that was not parsed
            # is None here and raises, so it never passes as a quiet rule.
            if command is None:
                continue
            if "programs" in m:  # look only at the programs the set names
                groups = [commands.get(name, ()) for name in m["programs"]]
            else:
                groups = commands.values()
            if any(_command_holds(m, c) for group in groups for c in group):
                return True
        elif any(key in m for key in FILE_KEYS):
            named = "tool" not in m or _compile(m["tool"], re.IGNORECASE).search(tool)
            if _found(m["path"], paths) and named:
                return True
        elif _old_set_matches(m, command, segments, paths):
            return True
    return False


def decide(call: dict, rules: list[Rule], state: Any = None) -> Decision:
    """Decide allow, warn or block for one tool call. Never raises on a bad call or a bad rule."""
    tool = call.get("tool") if isinstance(call, dict) else None
    command, raw_paths = _text_fields(call) if isinstance(call, dict) else (None, {})

    values = ([command] if command is not None else []) + list(raw_paths.values())
    if not isinstance(tool, str) or not all(isinstance(v, str) for v in values):
        return Decision("block", "input-invalid", "tool call is malformed, blocked to be safe", None)

    if any(len(v) > INPUT_CAP for v in values):
        return _over_cap(rules)

    # What could not be prepared, as (which rules needed it, what went wrong).
    failed: list[tuple] = []
    norm_command: str | None = None
    norm_paths: list[str] = []
    try:
        norm_command = normalize(command) if command is not None else None
    except Exception as exc:
        failed.append((_needs_command_text, exc))
    try:
        norm_paths = [os.path.normpath(normalize(v)) for v in raw_paths.values() if v]
    except Exception as exc:
        failed.append((_needs_paths, exc))
    # NFKC can expand text, so the cap is checked again after folding.
    if (norm_command is not None and len(norm_command) > INPUT_CAP) or any(
        len(p) > INPUT_CAP for p in norm_paths
    ):
        return _over_cap(rules)

    active = [r for r in rules if "*" in r.tools or tool in r.tools]

    segments: list[str] = []
    commands: dict[str, list[Command]] | None = None
    too_deep = []  # tests for the rules whose text is nested too deep to prepare
    if norm_command is not None and any(_needs_segments(r) for r in active):
        try:
            segments = split_command(norm_command)
        except NestedTooDeep:
            too_deep.append(_needs_segments)
        except Exception as exc:  # charged below to each rule that needed the segments
            failed.append((_needs_segments, exc))
    if norm_command is not None and any(_needs_commands(r) for r in active):
        try:
            commands = _by_program(parse_commands(norm_command))
        except NestedTooDeep:
            too_deep.append(_needs_commands)
        except Exception as exc:  # charged below to each rule that needed the commands
            failed.append((_needs_commands, exc))

    if too_deep:
        unchecked = [r for r in active if any(needs(r) for needs in too_deep)]
        skipped = sum(1 for r in unchecked if r.action == "warn")
        if skipped:
            _log(f"toolgate: warning: input nested too deep; skipped {skipped} warn rule(s)")
        if any(r.action == "block" for r in unchecked):
            return Decision("block", "input-nesting", "nested too deep to check", None)
        active = [r for r in active if not any(needs(r) for needs in too_deep)]

    first_warn: Decision | None = None
    for rule in active:
        try:
            for needs, error in failed:
                if needs(rule):
                    raise error
            fired = _rule_matches(rule, tool, norm_command, segments, norm_paths, commands)
        except Exception as exc:  # a broken rule must not read as allow
            kind = type(exc).__name__
            if rule.action == "block":
                _log(f"toolgate: warning: rule {rule.id} failed ({kind}); blocking (fail closed)")
                return Decision("block", rule.id, "rule failed, blocked to be safe", rule.cite)
            _log(f"toolgate: warning: rule {rule.id} failed ({kind}); skipping (fail open)")
            continue
        if not fired:
            continue
        if rule.action == "block":
            return Decision("block", rule.id, rule.message, rule.cite)
        if first_warn is None:
            first_warn = Decision("warn", rule.id, rule.message, rule.cite)

    if first_warn is not None:
        return first_warn
    return Decision("allow", None, "no rule matched", None)


def _over_cap(rules: list[Rule]) -> Decision:
    skipped = sum(1 for r in rules if r.action == "warn")
    if skipped:
        _log(f"toolgate: warning: input over cap; skipped {skipped} warn rule(s)")
    return Decision("block", "input-cap", OVER_CAP_REASON, None)
