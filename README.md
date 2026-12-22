# toolgate

A rule engine that checks an AI agent's tool calls before they run: allow, warn or block, with the reason.

[![CI](https://github.com/wenormal/toolgate/actions/workflows/ci.yml/badge.svg)](https://github.com/wenormal/toolgate/actions/workflows/ci.yml) MIT licence. Requires Python 3.10 or newer.

Phase 2 of 4. Version v0.2.0. Early release: the parts listed under Works now are tested; the rest is on the roadmap.

## Works now

- `toolgate check` decides one tool call and names the rule that matched.
- Commands are read the way a shell reads them: quotes, pipes, loops, `bash -c`, `eval`, here-documents.
- A file tool that sends only a path is checked too.
- Six block rules, each a short list of programs and patterns, with fixtures.
- `@guard` wraps a Python tool so a blocked call never runs.
- `toolgate test` and `toolgate bench` check the rules and time them.

## Results

| On the same calls | v0.1.0 | v0.2.0 |
| --- | --- | --- |
| Harm caught, 300 calls written from templates | 114 | 227 (75.7%) |
| Harm caught, 90 calls by a reviewer | 59 | 75 at first count, 78 today |
| Everyday calls wrongly blocked, 2,000 from templates | 9 | 0 |
| Everyday calls wrongly blocked, 150 by a reviewer | 1 | 0 |

Measured 2026-12-22 UTC on commit 1c58aee. Intel(R) Xeon(R) W-2150B CPU @ 3.00GHz, macOS 15.8.3, Python 3.12.16.

| Measured | Result | Set |
| --- | --- | --- |
| p50 latency | 0.23 ms | 10,000 timed decisions |
| p95 latency | 0.30 ms | 10,000 timed decisions |
| Slowest input tried, whole pack | 209.5 ms | one 49,999-character input |
| False blocks, held-out part | 0 of 606 (0.00%) | held-out everyday calls |
| Harm caught, held-out part | 58 of 82 (70.7%) | held-out harmful calls |

- Templates flatter the rules: an earlier candidate blocked none of the 2,000, but 77 of 204 everyday calls that a reviewer wrote. So another reviewer wrote 240 calls before opening the rules, and that first count is published as it came out.
- About one harmful call in four still gets through. The known kinds are listed under [Limits](#limits).
- The held-out part was never used to tune a rule. It tests new wording, not new ideas.
- No harmful call in these sets that v0.1.0 blocked gets through now.
- A decision takes longer than in v0.1.0 ([changelog](CHANGELOG.md)). The times here come from 12 sample calls repeated on a busy machine.
- Counts by kind of harm and the history of the sets: [tests/corpora/README.md](tests/corpora/README.md).

Reproduce, from a clone:

```bash
# latency and the slowest input tried
python3 -m toolgate bench
# false blocks and harm caught
python3 tests/corpora/measure.py
```

## What you see

```text
agent wants: delete_file notes/old-draft.txt
toolgate:    BLOCK never-delete
             Deleting files is blocked. Move the file to the trash
             folder instead.
             See docs/rules.md#never-delete
agent wants: move_to_trash notes/old-draft.txt
toolgate:    ALLOW
result:      notes/old-draft.txt is now in trash/old-draft.txt
```

## Try it

```bash
git clone https://github.com/wenormal/toolgate
cd toolgate
pip install .
python3 demo/run.py
```

You see the agent blocked from deleting a file, then moving it to the trash folder instead. The package alone: `pip install "git+https://github.com/wenormal/toolgate@v0.2.0"`.

One call on the command line, and what it prints:

```bash
echo '{"tool":"shell","input":{"command":"rm notes.txt"}}' |
  python3 -m toolgate check
echo "exit code $?"
```

> `{"decision":"block","rule_id":"never-delete","message":"Deleting files is blocked. Move the file to the trash folder instead.","cite":"docs/rules.md#never-delete"}`\
> `toolgate: blocked by never-delete: Deleting files is blocked. Move the file to the trash folder instead. (docs/rules.md#never-delete)`\
> `exit code 2`

The guard on a Python function, from a clone. The body never runs:

```python
from toolgate.decorator import guard
@guard("toolgate/rules/default.yaml")
def shell(command):
    return "ran " + command
shell("rm notes.txt")
```

> `toolgate.types.Blocked: never-delete: Deleting files is blocked. Move the file to the trash folder instead.`

## Coming next

- State rules, such as stopping a retry loop (planned for v0.3.0)
- A content pass and `toolgate scan-text` (planned for v0.3.0)
- Six more rules (planned for v0.3.0)
- A symlink check on paths (planned for v0.3.0)

Later phases: [ROADMAP.md](ROADMAP.md).

## How it works

```text
tool call   tool name and input, as the agent sends them
    |
    v
rules       command first read into programs, arguments
            and redirects; YAML rules checked in order;
            input size capped
    |
    v
decision    allow, warn or block, with rule id and reason
```

## Design choices

- Rules are plain YAML with regular expressions, because anyone can read and review them in a diff.
- Rules match on programs and arguments, not on one long pattern, because a reader can check a list of names.
- Every rule ships with fire and quiet fixtures, because a rule that blocks good work is a bug and the fixtures show it.
- Inputs over 50,000 characters are blocked and slow patterns are refused at load, because a long check holds up the agent.
- Only the call and the rules decide the outcome, because that keeps each decision testable and fast.

One-page summary: [docs/QUICKTEACH.md](docs/QUICKTEACH.md).

## Limits

- Code in `python3 -c "..."` or a script file, as in `sh x.sh`, is not read.
- What a variable or alias holds is not known, nor the folder after `cd`.
- Some routes into a shell are not read, such as `ssh host "..."`, `trap` and `curl ... | sh`.
- A long input can take the time shown for the slowest input tried.
- There are no state rules: each call is judged alone.
- Text that tools return or write is not scanned.
- Symlinks are not resolved, and a write tool with empty content passes.

A gate like this is a net and not a wall: it stops mistakes and common ways, not someone who sets out to get past it. Only named input fields such as `command` and `path` are read; [docs/rules.md](docs/rules.md) names them all, with the full list of limits and the known wrong blocks.

## Tests and proof

```bash
make test
```

The CI badge above runs the same target on Linux with Python 3.10 and 3.12. On a Mac the tests run before each release, with Python 3.12 only. Latency numbers come from `python3 -m toolgate bench`; false blocks and harm caught come from `python3 tests/corpora/measure.py`.

## Releases

[CHANGELOG.md](CHANGELOG.md), [ROADMAP.md](ROADMAP.md). Latest: v0.2.0.

## Contributing

Issues welcome.

## Licence

MIT. See LICENSE.
