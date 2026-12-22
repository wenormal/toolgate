# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.2.0] - 2026-12-22

### Added

- A shell reader that lists the commands a line runs, through quotes, pipes, loops, wrappers, `bash -c`, `eval` and here-documents.
- Rule match keys for programs, arguments, redirects, paths and tool names, and `any` to join sets of them.
- Checks on file tool calls that send only a path.
- A block on commands nested more than four levels deep, because they cannot be checked.
- Two command sets, 2000 everyday and 300 harmful calls, and `tests/corpora/measure.py` to score the rules on them.
- More fire and quiet fixtures for every rule.

### Changed

- The rules were rewritten on programs, arguments and redirects.
- `toolgate bench` prints other lines: the worst case for the whole pack, split into reading and checking, and the slowest pattern.
- PyYAML 6.0.5 or newer is required, because 6.0.2 has a known denial-of-service bug (CVE-2026-142207).

### Removed

- The separate demo rule file, `demo/rules.yaml`. The demo now runs on the shipped rules.
- The worst-case time of each rule in the `toolgate bench` output.

### Fixed

- An input nested thousands of levels deep made v0.1.0 run for seconds and end in an internal error (exit 2, so the call was not let through). It is now blocked at once, with a reason.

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
