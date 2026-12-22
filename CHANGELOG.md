# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed

- The tests on GitHub run on Linux. On a Mac they run before each release.
- The tests use the current versions of GitHub's checkout and Python steps.

## [0.2.0] - 2026-12-22

### Added

- A shell reader that lists the commands a line runs, through quotes, pipes, loops, wrappers, `bash -c`, `eval` and here-documents.
- Rule match keys for programs, arguments, redirects, paths and tool names, and `any` to join sets of them.
- Checks on file tool calls that send only a path.
- A block on commands nested more than four levels deep, because they cannot be checked.
- Two command sets, 2,000 everyday and 300 harmful calls, and `tests/corpora/measure.py` to score the rules on them.
- An outside set of 150 everyday and 90 harmful calls written by a reviewer, with its first count.
- `@guard` checks the default values of named fields, and warns when a function takes `*args`, whose values have no name.
- More fire and quiet fixtures for every rule.

### Changed

- The rules were rewritten on programs, arguments and redirects.
- New match keys by name: `args`, `args_text`, `first_arg`, `files`, `sources`, `target`, `without`, `skip_values_of` and the others that [docs/rules.md](docs/rules.md) lists.
- A typical decision takes longer than in v0.1.0, because commands are read first: 0.25 ms against 0.06 ms at p50 and 0.33 ms against 0.22 ms at p95, timed the same way on the same machine (CPU time, 12 sample calls, five rounds each in turn, commit 1c58aee).
- By CPU time, the slowest input tried takes 0.21 s. In v0.1.0 deep nesting took 8 s and ended in an error, and its next slowest took 0.12 s.
- On the command sets, measured 2026-12-22 UTC on commit 1c58aee, harm caught went from 114 of 300 to 227 of 300 and false blocks from 9 of 2,000 to 0 of 2,000.
- On the outside set, v0.1.0 caught 59 of 90 and wrongly blocked 1 of 150. The first count for this version, on commit f4475ca, was 75 of 90 and 0 of 150; after more rule changes it is 78 of 90 and 0 of 150. No harmful call in the three sets that v0.1.0 blocked gets through now.
- `toolgate bench` prints other lines: the slowest input tried for the whole pack, split into reading and checking, and the slowest pattern.
- PyYAML 6.0.5 or newer is required, because 6.0.2 has a known denial-of-service bug (CVE-2026-142207).

### Removed

- The separate demo rule file, `demo/rules.yaml`. The demo now runs on the shipped rules.
- The time of each rule on its hardest input in the `toolgate bench` output.

### Fixed

- An input nested thousands of levels deep made v0.1.0 run for seconds and end in an internal error (exit 2, so the call was not let through). It is now blocked at once, with a reason.
- A write to a path such as `//etc/hosts` or `/tmp/../etc/hosts` was allowed.
- `@guard` did not check `**kwargs` or default values.
- A call whose input was not an object, such as a plain string or a list, was allowed with no word about it.

## [0.1.0] - 2026-12-21

### Added

- `toolgate check` reads one tool call and prints the decision and the rule that matched.
- `toolgate test` runs every rule's fire and quiet fixtures and reports failures.
- `toolgate bench` times decisions and the worst-case input for each rule.
- `@guard` decorator that stops a blocked Python tool call before it runs.
- Default pack of six block rules: delete, truncate, secret file read, secret folder read, home-wide scan and protected write.
- Three fire and three quiet fixtures for every rule, and a guide at `docs/rules.md`.
- Input cap of 50,000 characters, and a rule-load lint that refuses slow patterns.
- Handling of Unicode lookalikes and quoting tricks before rules are matched.
- A demo, `demo/run.py`, where an agent is stopped from deleting a file and moves it to the trash folder.
- CI on Linux and macOS with Python 3.10 and 3.12, with read-only permissions and pinned actions.
