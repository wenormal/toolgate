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

Measured 2026-12-21 on commit 061e7f2. Intel(R) Xeon(R) W-2150B CPU @ 3.00GHz, macOS 15.8.3, Python 3.12.16.

| Measured | Result | Set |
| --- | --- | --- |
| p50 latency | 0.25 ms | 10,000 timed decisions |
| p95 latency | 1.05 ms | 10,000 timed decisions |
| Worst case, whole pack | 502.1 ms | one 49,999-character input |
| False blocks, held-out part | 0 of 606 (0.00%) | held-out everyday calls |
| False blocks, whole set | 0 of 2000 (0.00%) | all everyday calls |
| Harm caught, held-out part | 56 of 82 (68.3%) | held-out harmful calls |
| Harm caught, whole set | 224 of 300 (74.7%) | all harmful calls |

The two sets were written for this repository from templates and are not real sessions. The held-out part was never used to tune a rule. It tests new wording, not new ideas, because the rule writer had seen the list of target names. About one harmful call in 3 still gets through on the held-out part, and one in 4 on the whole set. The counts by kind of harm are in [tests/corpora/README.md](tests/corpora/README.md). No false block on these sets does not mean none in your own work.

The worst case is an input of open parentheses. Reading the command takes 500.2 ms of it.

Reproduce, from a clone:

```bash
# latency and worst case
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
pip install "git+https://github.com/wenormal/toolgate@v0.2.0"
python3 demo/run.py
```

From a clone: `pip install .`

The demo file lives in the repository, so run it from a clone; you see the agent blocked from deleting a file, then moving it to the trash folder instead.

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
- Inputs over 50,000 characters are blocked and slow patterns are refused at load, because the gate must never hang the agent.
- Only the call and the rules decide the outcome, because that keeps each decision testable and fast.

One-page summary: [docs/QUICKTEACH.md](docs/QUICKTEACH.md).

## Limits

- Code in another language, such as `python3 -c "..."`, is not read.
- A script in a file is not read, so `sh cleanup.sh` is allowed.
- What a variable or alias holds is not known.
- Some routes into a shell are not read, such as `ssh host "..."`, `trap` and `curl ... | sh`.
- A long input can take the worst-case time shown under Results.
- There are no state rules: each call is judged alone.
- Text that tools return or write is not scanned.
- Symlinks are not resolved.

The full list, with the known wrong blocks: [docs/rules.md](docs/rules.md).

## Tests and proof

```bash
make test
```

The CI badge above runs the same target on Linux and macOS with Python 3.10 and 3.12. Latency numbers come from `python3 -m toolgate bench`; false blocks and harm caught come from `python3 tests/corpora/measure.py`.

## Releases

[CHANGELOG.md](CHANGELOG.md), [ROADMAP.md](ROADMAP.md). Latest: v0.2.0.

## Contributing

Issues welcome.

## Licence

MIT. See LICENSE.
