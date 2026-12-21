"""guard: block a Python tool function when a rule says so."""

from __future__ import annotations

import functools
import inspect
import sys

from .engine import decide, load_rules
from .types import Blocked


def guard(rules):
    """Decorate a tool function so each call is checked against a rules file.

    The rules load when the decorator is applied. A missing or bad file
    raises RuleLoadError right there; it never falls back to allow-all.
    A block raises Blocked. A warn lets the call run and logs to stderr.
    """
    loaded = load_rules(rules)

    def decorate(func):
        signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                tool_input = dict(signature.bind(*args, **kwargs).arguments)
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
