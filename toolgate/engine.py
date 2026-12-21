"""Rule loading and linting."""

from __future__ import annotations

import re
from typing import Any

import yaml

try:  # Python 3.11+
    from re import _constants as _sre_c
    from re import _parser as _sre_p
except ImportError:  # Python 3.10
    import sre_constants as _sre_c
    import sre_parse as _sre_p

from .types import Rule, RuleLoadError

MATCH_KEYS = ("command_pattern", "command_pattern_all", "path_pattern", "command_unless")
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


def lint_regex(pattern: str) -> str | None:
    """Return None if the regex compiles and is safe, else a reason string."""
    try:
        re.compile(pattern)
        parsed = _sre_p.parse(pattern)
    except (re.error, RecursionError, OverflowError) as exc:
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


def _check_pattern(file, rule_id, key, value) -> None:
    if not isinstance(value, str):
        raise RuleLoadError(file, rule_id, f"match key {key} must hold a regex string")
    reason = lint_regex(value)
    if reason:
        raise RuleLoadError(file, rule_id, f"match key {key}: {reason}")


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
    if not isinstance(match, dict) or not match:
        raise RuleLoadError(file, rid, "match must be a non-empty mapping")
    for key, value in match.items():
        if key not in MATCH_KEYS:
            raise RuleLoadError(file, rid, f"unknown match key {key!r}")
        if key == "command_pattern_all":
            if not isinstance(value, list) or not value:
                raise RuleLoadError(
                    file, rid, "match key command_pattern_all must be a non-empty list"
                )
            for item in value:
                _check_pattern(file, rid, key, item)
        else:
            _check_pattern(file, rid, key, value)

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
