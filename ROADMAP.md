# Roadmap

Phase 2 of 4 is v0.2.0. Each line below is sized to fit one issue.

## Next (v0.3.0)

- Add state rules that decide using earlier calls in the same session, such as stopping a retry loop.
- Add a content pass that checks text a tool returns or writes.
- Add `toolgate scan-text` to run the content pass on a file or on stdin.
- Add six more rules to the default pack.
- Resolve symlinks before a path rule decides.
- Read the glob pattern field of file tools.
- Add a rule compiler that keeps the rules document and the rule file in step.

## Later

- Phase 3: let a rule file say which tools it covers, with a per-project override.
- Phase 3: print a short report of every decision made in one session.
- Phase 3: add adapters for common agent frameworks.
- Phase 4: check rule files against the written policy they came from.
- Phase 4: publish the package and a versioned rule pack.
- Phase 4: write a guide for adding a rule from a new incident.
