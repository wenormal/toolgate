# toolgate

A rule engine that checks an AI agent's tool calls before they run: allow, warn or block, with the reason.

[![CI](https://github.com/wenormal/toolgate/actions/workflows/ci.yml/badge.svg)](https://github.com/wenormal/toolgate/actions/workflows/ci.yml) MIT licence. Requires Python 3.10 or newer.

Phase 1 of 4. Version v0.1.0. Early release: the parts listed under Works now are tested; the rest is on the roadmap.

## Works now

- `toolgate check` decides one tool call and names the rule that matched.
- `toolgate test` runs every rule's fire and quiet fixtures.
- `toolgate bench` times decisions and the worst-case input for each rule.
- `@guard` wraps a Python tool so a blocked call never runs.
- Six block rules, each taken from a real incident, with fixtures.
- An input cap, a rule-load lint, and Unicode and quoting tricks are handled.

## Results

Measured 2026-12-21 on commit 71e2faf. Intel(R) Xeon(R) W-2150B CPU @ 3.00GHz, macOS 15.8.3, Python 3.12.16.

| Measured | Result | Set |
| --- | --- | --- |
| p50 latency | 0.05 ms | 10,000 decisions |
| p95 latency | 0.08 ms | 10,000 decisions |
| False-block rate | Not yet measured, planned for v0.2.0 | none yet |
| Catch rate | Not yet measured, planned for v0.2.0 | none yet |

The set is 10 sample calls, repeated, against the default pack.

Reproduce:

```bash
# p50 and p95 latency
python3 -m toolgate bench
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
pip install "git+https://github.com/wenormal/toolgate@v0.1.0"
python3 demo/run.py
```

From a clone: `pip install .`

The demo file lives in the repository, so run it from a clone; you see the agent blocked from deleting a file, then moving it to the trash folder instead.

## Coming next

- State rules (planned for v0.2.0)
- A content pass and `toolgate scan-text` (planned for v0.2.0)
- The rest of the default pack (planned for v0.2.0)
- Nested shell strings and symlink checks (planned for v0.2.0)
- Measured false-block and catch rates (planned for v0.2.0)

Later phases: [ROADMAP.md](ROADMAP.md).

## How it works

```text
tool call   tool name and input, as the agent sends them
    |
    v
rules       YAML rules, checked in order, input size capped
    |
    v
decision    allow, warn or block, with rule id and reason
```

## Design choices

- Rules are plain YAML with regular expressions, because anyone can read and review them in a diff.
- Every rule ships with fire and quiet fixtures, because a rule that blocks good work is a bug and the fixtures show it.
- Text is folded and commands are split before matching, because Unicode and quoting tricks would otherwise slip past.
- Inputs over 50,000 characters are blocked and slow patterns are refused at load, because the gate must never hang the agent.
- Only the call and the rules decide the outcome, because that keeps each decision testable and fast.

One-page summary: [docs/QUICKTEACH.md](docs/QUICKTEACH.md).

## Limits

Not in this release:

- `eval` and nested shell strings
- Symlink resolution
- State rules
- Content scanning

Rules read the shell command text, not the path field of a file tool call. Worst case, a 50,000-character input takes 32 to 51 ms per rule on the machine above, over the 5 ms goal. Details: [docs/rules.md](docs/rules.md).

## Tests and proof

```bash
make test
```

The CI badge above runs the same target on Linux and macOS with Python 3.10 and 3.12. Latency numbers come from `python3 -m toolgate bench`; the false-block and catch rates have no source yet.

## Releases

[CHANGELOG.md](CHANGELOG.md), [ROADMAP.md](ROADMAP.md). Latest: v0.1.0.

## Contributing

Issues welcome.

## Licence

MIT. See LICENSE.
