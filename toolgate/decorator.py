"""guard: block a Python tool function when a rule says so."""

from __future__ import annotations

import functools
import inspect
import json
import sys

from .engine import FIELDS, _as_text, decide, load_rules
from .types import Blocked


def _is_json(value) -> bool:
    """True if the value can be turned into JSON. A path object counts as its text."""
    try:
        json.dumps(_as_text(value))
    except Exception:
        return False
    return True


def guard(rules):
    """Decorate a tool function so each call is checked against a rules file.

    The rules load when the decorator is applied. A missing or bad file
    raises RuleLoadError right there; it never falls back to allow-all.
    A block raises Blocked. A warn lets the call run and logs to stderr.
    """
    loaded = load_rules(rules)

    def decorate(func):
        signature = inspect.signature(func)
        kinds = {name: p.kind for name, p in signature.parameters.items()}
        # the name of **kwargs, whose entries are fields of the call too
        rest = next((n for n, k in kinds.items() if k is inspect.Parameter.VAR_KEYWORD), None)
        named = (n for n, k in kinds.items() if k is not inspect.Parameter.VAR_POSITIONAL)
        spread = next((n for n, k in kinds.items() if k is inspect.Parameter.VAR_POSITIONAL), None)
        if rest is None and not any(name in FIELDS for name in named):
            print(
                f"toolgate: warning: {func.__name__} has no parameter named "
                f"{', '.join(FIELDS[:-1])} or {FIELDS[-1]}, so no rule can check it",
                file=sys.stderr,
            )
        elif spread is not None:
            print(
                f"toolgate: warning: {func.__name__} takes *{spread}, and values given that way "
                "have no name, so no rule can check them",
                file=sys.stderr,
            )

        # fields whose default cannot be checked, such as a stream
        unchecked = [
            n for n, p in signature.parameters.items()
            if n in FIELDS and n not in (rest, spread)
            and p.default is not p.empty and not _is_json(p.default)
        ]
        for name in unchecked:
            print(
                f"toolgate: warning: {func.__name__}: the default of {name} cannot be turned "
                "into JSON, so it is left out of the check",
                file=sys.stderr,
            )

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                bound = signature.bind(*args, **kwargs)
                unset = [name for name in unchecked if name not in bound.arguments]
                bound.apply_defaults()  # a default value reaches the function too
                tool_input = dict(bound.arguments)
                for name in unset:
                    del tool_input[name]
                if spread in tool_input and not tool_input[spread]:
                    del tool_input[spread]
                if rest in tool_input:
                    extra = tool_input.pop(rest)
                    tool_input = {**extra, **tool_input}
            except TypeError:
                tool_input = dict(kwargs)
            result = decide({"tool": func.__name__, "input": tool_input}, loaded)
            if result.decision == "block":
                raise Blocked(result.rule_id, result.message)
            if result.decision == "warn":
                print(
                    f"toolgate: warning: {result.rule_id}: {result.message}",
                    file=sys.stderr,
                )
            return func(*args, **kwargs)

        return wrapper

    return decorate
