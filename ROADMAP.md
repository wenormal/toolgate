# Roadmap

Phase 1 is v0.1.0. Each line below is sized to fit one issue.

## Next (v0.2.0)

- Add state rules that decide using earlier calls in the same session.
- Add a content pass that checks text a tool returns or writes.
- Add `toolgate scan-text` to run the content pass on a file or on stdin.
- Add the remaining rules of the default pack.
- Read commands nested inside shell strings, including `eval`.
- Resolve symlinks before a path rule decides.
- Measure the false-block rate on a labelled set of everyday calls.
- Measure the catch rate on a labelled set of known-bad calls.

## Later

- Phase 3: let a rule file say which tools it covers, with a per-project override.
- Phase 3: print a short report of every decision made in one session.
- Phase 3: add adapters for common agent frameworks.
- Phase 4: check rule files against the written policy they came from.
- Phase 4: publish the package and a versioned rule pack.
- Phase 4: write a guide for adding a rule from a new incident.
