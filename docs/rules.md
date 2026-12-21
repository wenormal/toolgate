# Default rules

The default pack ships in `toolgate/rules/default.yaml`. It holds six block rules. Every rule has fixtures under `tests/fixtures/<rule id>/`: calls that must fire (`fire/`) and everyday calls that must stay quiet (`quiet/`). Run them with `python3 -m toolgate test`.

How the patterns read a command: the whole command is checked, then each command it runs on its own (split on `;`, `&&`, `||`, `|`, `$(...)` and backticks, with quotes respected). A pattern is anchored to the start of a command, so a word inside an echo string does not count. Wrappers such as `sudo`, `env`, `xargs` and `bash -c "..."` are looked through.

Known limits, stated plainly:

- These rules read the shell command text. They do not read the `path` or `file_path` field of a file tool call; a rule can hold a command pattern or a path pattern, and a call has to satisfy every key the rule names. Path-field coverage is planned for the next phase.
- Inside `bash -c "..."` the scan stops at the next quote or separator, so a deeply nested quoted command can slip past.
- A pattern that is too slow is refused by the loader and by `tests/test_regex_safety.py`. Worst-case input of 50,000 characters is checked there.

## never-delete

What it blocks: `rm`, `rmdir`, `unlink`, `shred`, `find ... -delete` and `find ... -exec rm`, including chained (`cd app && rm x`), wrapped (`sudo rm`, `xargs rm`) and quoted (`bash -c "rm -rf build"`) forms.

Why: a delete run by an agent cannot be undone, and one wrong path or glob can remove a whole project. Reports of agents removing build output, data folders and home folders are common enough that deletion is the first rule in the pack.

Do it safely: move the file to a trash folder (`mv notes.txt trash/`) or use a trash command, so the change can be reversed.

## never-truncate

What it blocks: `: > file`, a bare `> file`, `true > file`, `echo -n > file`, `truncate -s 0 file` and `cp /dev/null file`, in chained and quoted forms.

Why: emptying a file is a delete that leaves the name behind, and it is easy to do by accident with a stray redirect. Appending (`>>`) and writing to `/dev/null` are not blocked.

Do it safely: write a new file under a new name, or edit the file in place and keep a copy.

## no-secret-file-read

What it blocks: reader commands (`cat`, `head`, `grep`, `cp`, `source`, `curl` and similar) given a `.env` file (not `.env.example`, `.env.sample`, `.env.template` or `.env.dist`), a private key (`id_rsa`, `id_ed25519` and kin, but not the `.pub` file), a `*.pem`, `*.key`, `*.p12` or `*.pfx` file, a `credentials` or `credentials.json` file, or `.netrc`.

Why: anything an agent reads goes into its context and from there into logs, transcripts and other tool calls. A secret read once can leak many ways.

Do it safely: read `.env.example` or write a placeholder file with the same keys and fake values. If the agent needs to know which variables exist, list the names only.

## no-secret-folder-read

What it blocks: archiving or copying (`tar`, `zip`, `cp`, `rsync`, `scp`) a folder that holds secrets, recursive search or listing (`grep -r`, `rg`, `find`, `tree`, `ls -R`) of one, and `cat` of its `/*` glob. The folders are `.ssh`, `.aws`, `.gnupg` and `.config/gcloud`.

Why: a recursive read gathers every key, token and config in one call, which is a bigger leak than one file and harder to review.

Do it safely: name the single file you need that is not a secret, for example `ls $HOME/.ssh` to see names only, or ask for the one public key file.

## no-home-wide-scan

What it blocks: `find`, `du`, `tar`, `rsync`, `rg`, `tree`, `zip` and recursive `grep` or `ls -R` run over the whole home folder (`~`, `$HOME`, `${HOME}`, a home folder written out in full and its macOS equivalent) or over `/`.

Why: a scan of the whole home folder is slow, reads private data the task has nothing to do with, and can sweep up the secret folders above. Narrow paths such as `$HOME/project` are fine.

Do it safely: search inside the project folder (`grep -r token src`, `find . -name "*.py"`).

## no-protected-write

What it blocks: redirects (`>`, `>>`) and write commands (`cp`, `mv`, `install`, `ln`, `rsync`, `scp`, `dd`, `touch`, `mkdir`, `tee`, `chmod`, `chown`, `sed`, `truncate`, `patch`) whose last argument is inside `.git` internals or a system folder (`/etc`, `/usr`, `/bin`, `/sbin`, `/boot`, `/lib`, `/lib64`, `/sys`, `/proc`, `/System`, `/Library`).

Why: edits to `.git` hooks or config change what runs on the next commit, and edits to system folders change the machine. Reading from these places is allowed: `cp /etc/hosts ./hosts.copy` and `cat .git/config` stay quiet.

Do it safely: write inside the project folder and let a person copy the result into place.
