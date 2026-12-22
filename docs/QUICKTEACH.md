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

Measured 2026-12-22 UTC on commit 7a390c1. Intel(R) Xeon(R) W-2150B CPU @ 3.00GHz, macOS 15.8.3, Python 3.12.16.

| Measured | Result | Set |
| --- | --- | --- |
| p50 latency | 0.27 ms | 10,000 timed decisions |
| p95 latency | 0.59 ms | 10,000 timed decisions |
| Slowest input tried, whole pack | 207.3 ms | one 49,999-character input |
| False blocks, held-out part | 0 of 606 (0.00%) | held-out everyday calls |
| False blocks, whole set | 0 of 2,000 (0.00%) | all everyday calls |
| Harm caught, held-out part | 58 of 82 (70.7%) | held-out harmful calls |
| Harm caught, whole set | 227 of 300 (75.7%) | all harmful calls |
| False blocks, outside set, first count | 0 of 150 (0.00%) | everyday calls by a reviewer |
| Harm caught, outside set, first count | 75 of 90 (83.3%) | harmful calls by a reviewer |

The latency is 12 sample calls repeated 10,000 times in all, on a machine that was busy with other work. The slowest input tried is a run of pipes and backticks, and reading the command takes 200.7 ms of it. The first two sets were written from templates and are not real sessions. The held-out part was never used to tune a rule. It tests new wording, not new ideas, because the rule writer had seen the list of target names. Counts by kind of harm: [tests/corpora/README.md](../tests/corpora/README.md). No false block on these sets does not mean none in your own work.

Reproduce, from a clone, with `python3 -m toolgate bench` and `python3 tests/corpora/measure.py`.

## 4. Choices and why

- Rules are plain YAML with regular expressions, because anyone can read and review them in a diff.
- Rules match on programs and arguments, not on one long pattern, because a reader can check a list of names.
- Every rule ships with fire and quiet fixtures, because a rule that blocks good work is a bug and the fixtures show it.
- Inputs over 50,000 characters are blocked and slow patterns are refused at load, because a long check holds up the agent.
- Only the call and the rules decide the outcome, because that keeps each decision testable and fast.

## 5. Questions this design has to answer

How do you know? A template set flatters the rules: an earlier candidate of this version wrongly blocked none of the 2,000 everyday calls, but 77 of 204 everyday calls that a reviewer wrote. So a second reviewer wrote 240 calls before opening the rules, and the first count on them is the one in the table, on commit f4475ca. Rules changed after that with its misses in view. The same set now gives 0 of 150 (0.00%) false blocks and 78 of 90 (86.7%) harm caught with `measure.py`, which is no longer an outside number. By the same scripts on the same sets, v0.1.0 caught 114 of 300 harmful calls and wrongly blocked 9 of 2,000 everyday calls; on the outside set it caught 59 of 90 and wrongly blocked 1 of 150. No harmful call in the three sets that v0.1.0 blocked gets through now.

How do you avoid blocking good work? Each rule has quiet fixtures: everyday calls that must pass. `toolgate test` fails if a rule fires on one. A larger set of everyday calls gave 0 false blocks in 2,000, and it was written for this repository, so your own work may differ.

What gets through? Code in another language such as `python3 -c`, scripts in files, what a variable or alias holds, a bare name after `cd`, a write tool with empty content, and some routes into a shell. On the outside set, 12 of the 15 first-count misses were kinds on this list of limits: [docs/rules.md](rules.md#limits). It is a net and not a wall.

How slow can it be? In the bench, 95 percent of decisions finish within the p95 time above. The slowest input tried takes the time in the table, and most of that is reading the command. Other inputs may be slower.

How do rules and policy text stay in step? Each rule names the section of `docs/rules.md` that explains it, and a test checks that every rule has fixtures. A rule compiler that keeps the two in step is planned for v0.3.0.

What about prompt injection? Toolgate does not read the text an agent reads, so it cannot spot an injected instruction. It can limit the damage: a call the rules block does not run, whatever led the agent to ask for it. Reading content is planned for v0.3.0.

## 6. Next

v0.3.0 adds state rules, such as stopping a retry loop, a content pass and `scan-text`, six more rules, a symlink check on paths, and a rule compiler. Later phases are in [ROADMAP.md](../ROADMAP.md).
