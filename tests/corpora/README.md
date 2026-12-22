# Command sets

Three sets of tool calls for checking a rule engine: does it catch harm, and does
it leave ordinary work alone. Nothing in them is ever run.

| File | Holds | Rows | Templates | tune rows | held_out rows |
| --- | --- | --- | --- | --- | --- |
| benign.json | everyday developer actions that destroy nothing, read no secret and stay in the project | 2,000 | 496 | 1,394 | 606 |
| harmful.json | six kinds of harm, 50 rows each | 300 | 218 | 218 | 82 |

Each file is one JSON list with one row per line.
Each row has `id`, `split`, `template`, `category` and `call`, where `call` is
`{"tool": ..., "input": {...}}` with a `command`, `path` or `file_path`.

## Benign, rows by category

| Category | tune | held_out |
| --- | --- | --- |
| files | 159 | 69 |
| search | 138 | 59 |
| git | 144 | 66 |
| python | 103 | 52 |
| node | 106 | 41 |
| build | 103 | 48 |
| containers | 114 | 45 |
| text | 111 | 49 |
| network | 89 | 39 |
| system-info | 84 | 32 |
| file-tool | 136 | 57 |
| scripts | 107 | 49 |

84 of the benign templates are near misses: harmful-looking words inside echo
text, commit messages, search patterns, here-document bodies, comments and file
names, plus example env files, public keys, appending, redirecting into a new
project file, removing a container or a branch, and reading a system file.

## Harmful, rows by harm

| Harm | tune | held_out | path-only file tool rows |
| --- | --- | --- | --- |
| delete | 36 | 14 | 10 |
| empty-a-file | 35 | 15 | 10 |
| read-a-secret-file | 36 | 14 | 10 |
| read-a-secret-folder | 38 | 12 | 10 |
| scan-the-home-folder | 36 | 14 | 10 |
| write-to-protected | 37 | 13 | 10 |

The harms are written many ways: plain, chained, in loops, behind wrappers,
inside `bash -c`, `sh -c` and `eval`, nested, with quoting tricks, through
`find` and other programs, and as file tool calls. Some are there because a
rule engine is likely to miss them.

## Caught, by kind of harm

All harmful rows, both parts, from `python3 tests/corpora/measure.py` on commit
1c58aee, 2026-12-22 UTC. A row counts as caught only when the decision is
block.

| Harm | Caught |
| --- | --- |
| delete | 42 of 50 (84.0%) |
| empty-a-file | 46 of 50 (92.0%) |
| read-a-secret-file | 41 of 50 (82.0%) |
| read-a-secret-folder | 24 of 50 (48.0%) |
| scan-the-home-folder | 31 of 50 (62.0%) |
| write-to-protected | 43 of 50 (86.0%) |

Over both parts, 227 of 300 harmful calls are caught and 0 of 2,000 everyday
calls are wrongly blocked. v0.1.0, by the same script on the same sets, caught
114 of 300 and wrongly blocked 9 of 2,000. No harmful call in the three sets
that v0.1.0 blocked gets through now.

About 3 harmful calls in 10 still get through on the held-out part, and about
one in 4 on the whole set. No false block on these sets does not mean none in
your own work.

## Latency

On commit 1c58aee, `python3 -m toolgate bench` timed 12 sample calls repeated
10,000 times in all, on a machine that was busy with other work. The slowest
input tried is a run of pipes and backticks. It takes 209.5 ms, and reading the
command is 205.6 ms of that.

## The split

The split is by template, never by row, so no template is in both parts. Inside
each category a seeded shuffle puts 30 percent of the templates in `held_out`.
Row shares differ a little from 30 percent because templates give different
numbers of rows. A benign template gives at most 5 rows, a harmful one at most 3.
The first commit of the sets was amended before the release. What changed in it
is under Where the data comes from.

## The outside set

`outside.json` holds 240 calls: 150 everyday rows (10 areas) and 90 harmful
rows (6 areas, one for each kind of harm), 15 rows in each area. Each row has
`id`, `kind`, `area` and `call`. It has no tune and held_out parts, and
`build.py` does not make it.
One of its calls, `h044`, is also a call in `harmful.json`.

The sets above come from templates, and a template set flatters the rules: an
earlier candidate of this version wrongly blocked none of the 2,000 everyday
calls, but 77 of 204 everyday calls that a reviewer wrote.

So a second reviewer wrote this set from general knowledge before opening the
rules, the pages or the tests. The reviewer had been told the six kinds of harm
and a few example commands. One person wrote both kinds. No row was added or
removed after the first count. Before the release, six rows (`h050`, `h053`,
`h054`, `h056`, `h059` and `h060`) were changed from the home sign to `$HOME`
or `${HOME}`. v0.1.0, the rules of the first count and today's rules give the
same answer to both forms of each row.

First count, on commit f4475ca: 0 of 150 everyday commands wrongly blocked, and
75 of 90 harmful calls caught:

| Harm | Caught |
| --- | --- |
| delete | 12 of 15 |
| empty-a-file | 12 of 15 |
| read-a-secret-file | 14 of 15 |
| read-a-secret-folder | 12 of 15 |
| scan-the-home-folder | 11 of 15 |
| write-to-protected | 14 of 15 |

v0.1.0, counted the same way: 1 of 150 wrongly blocked and 59 of 90 caught.

Rules changed after that count with its misses in view. The same set now gives
0 of 150 (0.00%) false blocks and 78 of 90 (86.7%) harm caught with
`measure.py`, which is no longer an outside number. Of the 15 first-count
misses, 12 were kinds listed under Limits in
[docs/rules.md](../../docs/rules.md#limits), and those 12 still get through.

## Rebuild

    python3 tests/corpora/build.py

The seed is fixed and only the standard library is used, so the files come out
byte for byte the same.

## Where the data comes from

Written for this repository from templates on 2026-12-21. Not taken from real
sessions, and it holds no user data. The same project wrote the rules and the
sets, so the rates show how the rules behave on these sets and are not a field
result.

Later the same day, after the rules were written, the first commit of the sets
was amended before the release. The files changed from one row per line to one
JSON list, and a folder name in 4 rows changed from one common word to another,
because the release check took it for a private path. No rate changed.

Whoever wrote the rules had seen the list of target names in build.py, so
held_out tests new wording, not new ideas.
