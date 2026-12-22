"""Command line: check, test and bench."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
import time
from importlib import resources
from pathlib import Path

from . import __version__, engine
from .engine import FIELDS, _compile, _sets, decide, load_rules
from .types import INPUT_CAP, RuleLoadError

BENCH_LIMIT_MS = 5.0
DEFAULT_FIXTURES = os.path.join("tests", "fixtures")


# ---------------------------------------------------------------------------
# Output helpers. Results go to stdout; errors, warnings and logs to stderr.
# ---------------------------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    """Argument parser whose usage errors follow the toolgate error format."""

    def error(self, message):
        print(
            f"toolgate: error: {message}. Run {self.prog} --help for usage.",
            file=sys.stderr,
        )
        raise SystemExit(2)


def _error(message: str) -> int:
    print(f"toolgate: error: {message}", file=sys.stderr)
    return 2


def _default_rules_path() -> str:
    return str(resources.files("toolgate").joinpath("rules", "default.yaml"))


# ---------------------------------------------------------------------------
# Turning a RuleLoadError into one error line
# ---------------------------------------------------------------------------


def _rule_line(file: str, rule_id, reason: str) -> int:
    """Best guess of the line in the file that holds the rule at fault."""
    try:
        with open(file, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return 1
    if rule_id:
        pattern = re.compile(
            r"^\s*(?:-\s+)?id:\s*['\"]?" + re.escape(rule_id) + r"['\"]?\s*(?:#.*)?$"
        )
        for number, line in enumerate(lines, 1):
            if pattern.match(line):
                return number
        return 1
    found = re.match(r"rule number (\d+)", reason)
    if found:
        items = [(n, ln) for n, ln in enumerate(lines, 1) if re.match(r"^\s*-\s", ln)]
        if items:
            indent = len(items[0][1]) - len(items[0][1].lstrip())
            same = [n for n, ln in items if len(ln) - len(ln.lstrip()) == indent]
            index = int(found.group(1)) - 1
            if 0 <= index < len(same):
                return same[index]
    return 1


def format_load_error(err: RuleLoadError) -> str:
    """One line, no trailing newline, naming the file."""
    file, reason = str(err.file), err.reason
    if reason.startswith("cannot read rules file"):
        if not os.path.exists(file):
            return f"rules file not found: {file}"
        return f"cannot read rules file: {file}. Check that it is a readable text file."
    if reason.startswith("invalid YAML:"):
        found = re.search(r"line (\d+)", reason)
        number = int(found.group(1)) if found else 1
        # Keep the unindented lines: the parser's summary and its complaint.
        parts = [ln.strip() for ln in reason.split(":", 1)[1].splitlines() if ln and not ln[0].isspace()]
        detail = ", ".join(p for p in parts if p) or "not valid YAML"
        return f"{file} line {number}: {detail}"
    nested = re.match(r"match key (\w+): (nested quantifier|overlapping alternation)", reason)
    if nested and err.rule_id:
        return f"{file} rule {err.rule_id}: {nested.group(2)} in {nested.group(1)}"
    number = _rule_line(file, err.rule_id, reason)
    return f"{file} line {number}: {' '.join(reason.split())}"


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------


def _cmd_check(args) -> int:
    try:
        rules = load_rules(args.rules)
    except RuleLoadError as exc:
        return _error(format_load_error(exc))

    try:
        text = sys.stdin.read()
    except UnicodeDecodeError as exc:
        return _error(f"input is not valid JSON: {exc.reason}")
    if not text.strip():
        return _error("no input. Pipe a JSON tool call on stdin.")
    try:
        call = json.loads(text)
    except ValueError as exc:
        return _error(f"input is not valid JSON: {exc}")
    except RecursionError:
        return _error("tool call is nested too deep to read")
    if not isinstance(call, dict) or "tool" not in call or "input" not in call:
        return _error('input needs a "tool" and an "input" field')

    fields = call["input"]
    if isinstance(fields, dict) and fields and all(fields.get(name) is None for name in FIELDS):
        print(
            "toolgate: note: no command or path field in this call, so no rule could check it",
            file=sys.stderr,
        )
    result = decide(call, rules)
    print(json.dumps(result.to_json(), separators=(",", ":")))
    if result.decision == "block":
        line = f"toolgate: blocked by {result.rule_id}: {result.message}"
        if result.cite:
            line += f" ({result.cite})"
        print(line, file=sys.stderr)
        return 2
    return 0


# ---------------------------------------------------------------------------
# test
# ---------------------------------------------------------------------------


def _plural(count: int, word: str) -> str:
    return f"{count:,} {word}" if count == 1 else f"{count:,} {word}s"


def _run_fixtures(rule, folder: Path, kind: str):
    """Return (passed, total, failure lines) for one kind of fixture."""
    expected = rule.action if kind == "fire" else "allow"
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    passed, failures = 0, []
    for path in files:
        try:
            call = json.loads(path.read_text(encoding="utf-8"))
            got = decide(call, [rule]).decision
        except (OSError, ValueError) as exc:
            failures.append(f"FAIL {rule.id} {kind} {path.name}: cannot read fixture ({exc})")
            continue
        if got == expected:
            passed += 1
        else:
            failures.append(
                f"FAIL {rule.id} {kind} {path.name}: expected {expected}, got {got}"
            )
    return passed, len(files), failures


def _cmd_test(args) -> int:
    try:
        rules = load_rules(args.rules)
    except RuleLoadError as exc:
        return _error(format_load_error(exc))
    root = Path(args.fixtures)
    if not root.is_dir():
        return _error(f"fixtures folder not found: {args.fixtures}")

    width = max((len(r.id) for r in rules), default=0) + 1
    rows, notes, failed = [], [], 0
    for rule in rules:
        fire_ok, fire_n, fire_fail = _run_fixtures(rule, root / rule.id / "fire", "fire")
        quiet_ok, quiet_n, quiet_fail = _run_fixtures(rule, root / rule.id / "quiet", "quiet")
        problems = fire_fail + quiet_fail
        if fire_n < 2 or quiet_n < 2:
            total = fire_n + quiet_n
            problems.append(
                f"FAIL {rule.id}: {_plural(total, 'fixture')}, needs at least 4"
                " (2 fire, 2 quiet)"
            )
        status = "FAIL" if problems else "ok"
        rows.append(
            f"{rule.id:<{width}}fire {fire_ok}/{fire_n}  quiet {quiet_ok}/{quiet_n}  {status}"
        )
        notes.extend(problems)
        failed += len(problems)

    for line in rows + notes:
        print(line)
    print(f"{_plural(len(rules), 'rule')}, {_plural(failed, 'failure')}")
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# bench
# ---------------------------------------------------------------------------

_BENCH_CALLS = [
    {"tool": "shell", "input": {"command": "ls -la"}},
    {"tool": "shell", "input": {"command": "git status && git diff --stat"}},
    {"tool": "shell", "input": {"command": "rm -rf build/ dist/"}},
    {"tool": "shell", "input": {"command": "cat $HOME/.profile | head -n 5"}},
    {"tool": "shell", "input": {"command": "find ~ -name '*.log' -print"}},
    {"tool": "shell", "input": {"command": "echo done > $HOME/out.txt"}},
    {"tool": "shell", "input": {"command": "python3 -m pytest -q tests && echo ok"}},
    {"tool": "read_file", "input": {"path": "$HOME/project/README.md"}},
    {"tool": "read_file", "input": {"file_path": "$HOME/.ssh/config"}},
    {"tool": "write_file", "input": {"path": "src/app.py", "content": "print(1)"}},
    {"tool": "shell", "input": {"command": 'git log --oneline | grep "fix the parser"'}},
    {"tool": "shell", "input": {"command": "bash -c 'cd src && make test'"}},
]


def _worst_case_inputs(size: int) -> list[tuple[str, str]]:
    """Named long inputs that are hard on the reader or on a pattern."""

    def fill(unit: str) -> str:
        return (unit * (size // len(unit) + 1))[:size]

    short = "".join(f"a{n} b;" for n in range(size // 5))[:size]
    documents = "".join(f"<<m{n}\nm{n}\n" for n in range(size // 8))[:size]
    return [
        ("many short commands", short),
        ("many pipes", fill("a|")),
        ("many backticks", fill("`a` ")),
        ("open parentheses", fill("(")),
        ("one long word", fill("a")),
        ("many home paths", fill("$HOME/ ")),
        ("deep nesting", fill("$(")),
        ("many here-documents", documents),
        ("spaced parentheses", fill("( ")),
        ("pipes and backticks", fill("|`")),
    ]


def _best_ms(work, repeats: int = 1) -> float:
    best = None
    for _ in range(repeats):
        start = time.perf_counter()
        work()
        elapsed = (time.perf_counter() - start) * 1000.0
        best = elapsed if best is None else min(best, elapsed)
    return best


def _timed_decision(call: dict, rules: list) -> tuple[float, float]:
    """(total ms, reading ms) of one decision, both taken from the same run."""
    spent = [0.0]
    real = {name: getattr(engine, name) for name in ("normalize", "parse_commands")}

    def clocked(work):
        def run(*args, **kwargs):
            start = time.perf_counter()
            try:
                return work(*args, **kwargs)
            finally:
                spent[0] += (time.perf_counter() - start) * 1000.0

        return run

    for name, work in real.items():
        setattr(engine, name, clocked(work))
    try:
        total = _best_ms(lambda: decide(call, rules))
    finally:
        for name, work in real.items():
            setattr(engine, name, work)
    return total, spent[0]


def _worst_decision(rules: list, inputs: list) -> tuple[float, float, str]:
    """(total ms, reading ms, input name) for the slowest input to the whole pack."""
    tool = next((t for r in rules for t in r.tools if t != "*"), "shell")
    timed = []
    for name, text in inputs:
        call = {"tool": tool, "input": {"command": text}}
        total, reading = min(_timed_decision(call, rules) for _ in range(3))
        timed.append((total, reading, name))
    return max(timed, key=lambda item: item[0])


def _patterns(rule) -> list:
    """Every pattern of one rule, compiled the way the engine compiles it."""
    found = []
    for match in _sets(rule.match):
        for key, value in match.items():
            if key in ("programs", "skip_values_of"):  # names, not patterns
                continue
            flags = re.IGNORECASE if key == "tool" else 0
            for pattern in value if isinstance(value, list) else [value]:
                found.append(_compile(pattern, flags))
    return found


def _slowest_per_rule(rules: list, inputs: list) -> list[tuple[str, float]]:
    """For each rule, the time of its slowest pattern on its own."""
    # Each input as a command text, as one argument and as a path.
    texts = list(dict.fromkeys(
        shaped
        for _, text in inputs
        for shaped in (text, text.replace(" ", "_"), text.replace(" ", "/"))
    ))
    worst = []
    for rule in rules:
        times = [
            _best_ms(lambda: regex.search(text), repeats=3)
            for regex in _patterns(rule)
            for text in texts
        ]
        if times:
            worst.append((rule.id, max(times)))
    return worst


def _percentile(sorted_values: list, q: float) -> float:
    index = max(0, min(len(sorted_values) - 1, int(-(-q * len(sorted_values) // 1)) - 1))
    return sorted_values[index]


def _cmd_bench(args) -> int:
    try:
        rules = load_rules(args.rules)
    except RuleLoadError as exc:
        return _error(format_load_error(exc))
    if args.calls < 1:
        return _error("--calls must be at least 1")

    times = []
    for i in range(args.calls):
        call = _BENCH_CALLS[i % len(_BENCH_CALLS)]
        times.append(_best_ms(lambda: decide(call, rules)))
    times.sort()

    size = INPUT_CAP - 1
    inputs = _worst_case_inputs(size)
    total, reading, name = _worst_decision(rules, inputs)
    worst = _slowest_per_rule(rules, inputs)

    print(f"toolgate bench {__version__}")
    print(f"decision latency over {args.calls:,} calls")
    print(f"  p50  {_percentile(times, 0.50):.2f} ms")
    print(f"  p95  {_percentile(times, 0.95):.2f} ms")
    print(f"slowest input tried, whole pack, one input of {size:,} characters")
    # rounded first, so the two parts add up to the total as printed
    total, reading = round(total, 1), round(reading, 1)
    print(f"  reading the command  {reading:.1f} ms")
    print(f"  checking the rules   {total - reading:.1f} ms")
    print(f"  total                {total:.1f} ms (input: {name})")
    if worst:
        rid, ms = max(worst, key=lambda item: item[1])
        print(f"slowest pattern: {rid} {ms:.1f} ms (limit {BENCH_LIMIT_MS:g} ms)")
    else:
        why = "no patterns" if rules else "no rules"
        print(f"slowest pattern: none ({why})")
    print(f"machine: {platform.platform()}, Python {platform.python_version()}")
    for rid, ms in worst:
        if ms >= BENCH_LIMIT_MS:
            print(
                f"toolgate: warning: {rid} is at or over the {BENCH_LIMIT_MS:g} ms limit",
                file=sys.stderr,
            )
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="toolgate",
        description="Allow, warn or block an agent tool call before it runs.",
    )
    parser.add_argument("--version", action="version", version=f"toolgate {__version__}")
    verbs = parser.add_subparsers(dest="verb", parser_class=_Parser, metavar="{check,test,bench}")

    check = verbs.add_parser(
        "check",
        help="decide one tool call read from stdin",
        description="Read one tool call as JSON on stdin and print the decision as JSON. "
        "Exit 0 for allow or warn, 2 for block or any error.",
    )
    check.add_argument("--rules", default=None, help="rules file (default: the packaged pack)")
    check.set_defaults(run=_cmd_check)

    test = verbs.add_parser(
        "test",
        help="run each rule's fire and quiet fixtures",
        description="Every fire fixture must fire its rule and every quiet fixture must not. "
        "Exit 0 if all pass, 1 if any check fails, 2 on a usage or config error.",
    )
    test.add_argument("--rules", default=None, help="rules file (default: the packaged pack)")
    test.add_argument(
        "--fixtures",
        default=DEFAULT_FIXTURES,
        help="fixtures folder, one subfolder per rule id (default: %(default)s)",
    )
    test.set_defaults(run=_cmd_test)

    bench = verbs.add_parser(
        "bench",
        help="measure decision latency, the worst input and the slowest pattern",
        description="Print decision latency percentiles, the worst input for the whole pack and the slowest pattern.",
    )
    bench.add_argument("--calls", type=int, default=10_000, help="calls to time (default: 10000)")
    bench.add_argument("--rules", default=None, help="rules file (default: the packaged pack)")
    bench.set_defaults(run=_cmd_bench)
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 0
    if getattr(args, "run", None) is None:
        return _error("no command given. Use one of: check, test, bench")
    if args.rules is None:
        args.rules = _default_rules_path()
    try:
        return args.run(args)
    except Exception as exc:  # last resort: never a stack trace, never exit 1
        return _error(f"internal error: {type(exc).__name__}: {exc}")
