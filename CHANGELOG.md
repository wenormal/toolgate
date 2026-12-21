# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
