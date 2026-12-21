# toolgate in one page

## 1. The problem

A prompt asks an agent to behave. A guardrail makes it. An agent told "never delete files" can still run `rm -rf` after a long chain of steps, a changed plan or a tricky input. Toolgate sits between the agent and its tools and decides before each call runs.

## 2. Three boxes

```text
tool call   tool name and input, as the agent sends them
    |
    v
rules       YAML rules, checked in order, input size capped
    |
    v
decision    allow, warn or block, with rule id and reason
```

A blocked call comes back with a reason and a link to the rule's page, so the agent can pick a safer way, such as moving a file to the trash folder.

## 3. The numbers

Measured 2026-12-21 on commit 71e2faf. Intel(R) Xeon(R) W-2150B CPU @ 3.00GHz, macOS 15.8.3, Python 3.12.16.

| Measured | Result | Set |
| --- | --- | --- |
| p50 latency | 0.05 ms | 10,000 decisions |
| p95 latency | 0.08 ms | 10,000 decisions |
| False-block rate | Not yet measured, planned for v0.2.0 | none yet |
| Catch rate | Not yet measured, planned for v0.2.0 | none yet |

Reproduce with `python3 -m toolgate bench`. Worst case, a 50,000-character input takes 32 to 51 ms per rule, over the 5 ms goal.

## 4. Choices and why

- Rules are plain YAML with regular expressions, because anyone can read and review them in a diff.
- Every rule ships with fire and quiet fixtures, because a rule that blocks good work is a bug and the fixtures show it.
- Text is folded and commands are split before matching, because Unicode and quoting tricks would otherwise slip past.
- Inputs over 50,000 characters are blocked and slow patterns are refused at load, because the gate must never hang the agent.
- Only the call and the rules decide the outcome, because that keeps each decision testable and fast.

## 5. Questions this design has to answer

How do you avoid blocking good work? Each rule has quiet fixtures: everyday calls that must pass. `toolgate test` fails if a rule fires on one. The false-block rate over a larger labelled set is planned for v0.2.0; today there is no such number.

How do rules and policy text stay in step? Each rule names the section of `docs/rules.md` that explains it, and a test checks that every rule has fixtures. Checking the rule file against the written policy itself is on the roadmap.

What about prompt injection? Toolgate does not read the text an agent reads, so it cannot spot an injected instruction. It limits the damage: whatever the agent was tricked into asking for, a blocked call does not run. Reading content is planned for v0.2.0.

## 6. Next

v0.2.0 adds state rules, a content pass and `scan-text`, the rest of the default pack, nested shell strings, symlink checks, and measured false-block and catch rates. Later phases are in [ROADMAP.md](../ROADMAP.md).
