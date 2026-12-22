# toolgate in one page

## 1. The problem

A prompt asks an agent to behave. A guardrail makes it. An agent told "never delete files" can still run `rm -rf` after a long chain of steps, a changed plan or a tricky input. Toolgate sits between the agent and its tools and decides before each call runs.

## 2. Three boxes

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

A blocked call comes back with a reason and a link to the rule's page, so the agent can pick a safer way, such as moving a file to the trash folder.

What it does now: it reads a shell command the way a shell does, through quotes, pipes, loops, `bash -c`, `eval` and here-documents. It checks a file tool that sends only a path. It ships six block rules.

## 3. The numbers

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
- About one harmful call in four still gets through. The known kinds are listed under [Limits](rules.md#limits).
- The held-out part was never used to tune a rule. It tests new wording, not new ideas.
- No harmful call in these sets that v0.1.0 blocked gets through now.
- A decision takes longer than in v0.1.0 ([changelog](../CHANGELOG.md)). The times here come from 12 sample calls repeated on a busy machine.
- Counts by kind of harm and the history of the sets: [tests/corpora/README.md](../tests/corpora/README.md).

Reproduce, from a clone, with `python3 -m toolgate bench` and `python3 tests/corpora/measure.py`.

## 4. Choices and why

- Rules are plain YAML with regular expressions, because anyone can read and review them in a diff.
- Rules match on programs and arguments, not on one long pattern, because a reader can check a list of names.
- Every rule ships with fire and quiet fixtures, because a rule that blocks good work is a bug and the fixtures show it.
- Inputs over 50,000 characters are blocked and slow patterns are refused at load, because a long check holds up the agent.
- Only the call and the rules decide the outcome, because that keeps each decision testable and fast.

## 5. Questions this design has to answer

How do you know? The same calls were scored on v0.1.0 and on this version, and a reviewer wrote a set of their own before opening the rules. The tables above give both.

How do you avoid blocking good work? Each rule has quiet fixtures, everyday calls that must pass. Your own work may differ from the sets.

What gets through? Code such as `python3 -c`, script files, variables, a bare name after `cd` and more: [docs/rules.md](rules.md#limits). It is a net and not a wall.

How slow can it be? See p95 and the slowest input tried. Other inputs may be slower.

How do rules and policy text stay in step? Each rule names its section of `docs/rules.md`, and every rule has fixtures that a test checks. A rule compiler is planned for v0.3.0.

What about prompt injection? Toolgate does not read the text an agent reads. It can only limit the damage, because a blocked call does not run.

## 6. Next

v0.3.0 adds state rules, such as stopping a retry loop, a content pass and `scan-text`, six more rules, a symlink check on paths, and a rule compiler. Later phases are in [ROADMAP.md](../ROADMAP.md).
