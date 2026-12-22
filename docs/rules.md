# Default rules

The default pack ships in `toolgate/rules/default.yaml`. It holds six block rules. Every rule has fixtures under `tests/fixtures/<rule id>/`: calls that must fire (`fire/`) and everyday calls that must stay quiet (`quiet/`). Run them with `python3 -m toolgate test`. Run `python3 tests/corpora/measure.py` for the wrong-block and catch rates on the two command sets.

A rule reads a call in two ways. A shell command is parsed into the commands it runs, seeing through quotes and `$'...'` escapes, paths, wrappers such as `sudo`, `env`, `flock` and `xargs`, loops, substitutions, `find -exec`, `bash -c "..."`, `su -c "..."`, and text that `echo`, `printf` or a here-document pipes into a shell. Inside `[[ ... ]]` and `(( ... ))`, `<` and `>` compare and write nothing. A file tool call is read by its tool name and its path fields. The fields read from `input` are `command` and `cmd` for a command, and `path`, `file_path`, `filepath`, `filename` and `file` for a path. Every one that is present is checked. An `input` that is not an object is blocked as `input-invalid`. A path is compared after `.`, `..` and repeated slashes are folded; an argument or redirect target is tried as written and folded. When folding lookalike characters changes a command, both texts are read and a rule fires on either. Words inside an echo string or a commit message are only words. A command nested more than four levels deep is blocked because it cannot be checked. A shell string, a substitution and a `find -exec` are each one level. A substitution that holds only plain commands is still read when it is one past the limit. Rules with the older keys `command_pattern` and `command_pattern_all` have the same limit on substitutions. Commands that are equal in program, arguments and redirects are checked once.

A redirect on a whole group or loop, such as `(...) > out.txt`, `{ ...; } > out.txt` or `done > out.txt`, is read as its own command with the program name `{}`. A rule about `writes` or `reads` still sees it, so a group that writes to a system folder is blocked. When every command in the group is `:` or `true`, or there is none, the name is `""` as for a bare redirect, so `(true) > notes.txt` empties the file.

This is one short rule, as it reads in the pack without its git and rsync sets:

```yaml
- id: never-delete
  tools: ["*"]
  match:
    any:
      - programs: [rm, rmdir, unlink, shred]
      - programs: [find]
        args: ['^-delete$']
      - tool: '^.{0,99}(?:delete|remove)'
        path: '.'
  action: block
  message: Deleting files is blocked. Move the file to the trash folder instead.
  cite: docs/rules.md#never-delete
```

## Writing a rule

`match` holds one set of keys, or `any` with a list of sets. A rule fires when one set matches, and a set needs all of its keys. A set uses either command keys or file keys, never both.

| Key | Reads | Holds when |
| --- | --- | --- |
| `programs` | command | the program's base name is in the list; `""` is a bare redirect, `{}` a redirect on a group or loop |
| `args` | command | every pattern is found in one argument |
| `args_text` | command | every pattern is found in all the arguments joined by spaces |
| `first_arg` | command | the pattern is found in the first argument not starting with `-` |
| `files` | command | the pattern is found in an argument not starting with `-` after the first one, for programs that take a pattern or script first; in any of them when the pattern is given as `-eKEY`, `--regexp=KEY`, `--expression=KEY`, `-fFILE` or `--file=FILE` (for `jq` and `yq` only the long forms count) |
| `target` | command | the pattern is found in what a copy or move writes: the value of `-t` or `--target-directory` when given, else the last argument not starting with `-` |
| `without` | command | no pattern is found in any argument; needs another key that can match |
| `skip_values_of` | command | not a test: the word after a named option, and the text after `=` of `--option=value`, are hidden from `args`, `args_text`, `first_arg`, `files`, `sources`, `target` and `last_arg`; needs another key that can match |
| `sources` | command | the pattern is found in an argument a copy or move reads: each one not starting with `-` except the last, or every one of them when `-t` or `--target-directory` is given |
| `last_arg` | command | the pattern is found in the last argument not starting with `-`, or in empty text if there is none |
| `reads` | command | the pattern is found in a `<` target |
| `writes` | command | the pattern is found in a `>` or `>>` target |
| `overwrites` | command | the pattern is found in a `>` target; `>>` does not count |
| `path` | file tool | the pattern is found in a path field, after folding |
| `tool` | file tool | the pattern is found in the tool name, ignoring case; needs `path` |

All command keys in a set must hold on the same command. Patterns are Python regular expressions. The loader refuses a pattern with a nested repeat, and `tests/test_regex_safety.py` times each one on long input. The shipped patterns are 200 characters at most.

## Limits

Kinds of command the pack does not catch:

- Code handed to an interpreter, such as `python3 -c "..."`, `perl -e` or `node -e`. The code is not read.
- Shell text that reaches a shell another way: `trap "..." EXIT`, `ssh host "..."`, `su` fed by a pipe, `sh <(echo ...)`, `> >(sh)`, `. /dev/stdin`, `xargs sh -c`, a shell other than `sh`, `bash`, `zsh`, `dash` and `ksh`, or a script file that is written and then run.
- Text piped into a shell from a group (`( echo ... ) | sh`, `{ echo ...; } | sh`), from a program other than `echo`, `printf` or a here-document or here-string (`base64 -d | sh`, `curl ... | sh`), or changed on the way (`sed`, `tr`). A here-document is also missed when the shell is named on a line after its closing marker.
- Wrappers that are not in the parser's list, such as `chrt`, `taskset` or `unshare`.
- Anything known only when the command runs: variables (`d=$HOME/.ssh; ls "$d"`), globs (`cat .en?`), names piped into `xargs`, symlinks, and a `cd` followed by a relative path (`cd && find .`).
- Listing names without reading: `ls $HOME/.ssh`, or a list tool on the home folder.
- Programs and file names that are not in a rule, such as `sort -o` writing a system file, or a secret kept under an unusual name.
- A file tool whose name uses none of the words a rule looks for.
- A secret or protected path with more than 999 characters in front of the name, or a tool name with more than 99 before its telling word.

- A relative path that climbs out of the project (`../../etc/hosts`) is not resolved.

Known wrong blocks:

- `echo > file` counts as emptying. It leaves only a line break.
- With `rsync` and `scp`, `-t` is read as naming the target, as for `cp`, so the file they write counts as read. A rule that uses `target` reads the word after `-t` as the target for them too.

## never-delete

What it blocks: `rm`, `rmdir`, `unlink`, `shred`, `find ... -delete`, `find ... -exec rm`, `git clean` with `-f` and `rsync --delete`, including chained, wrapped, looped and `bash -c` forms. Also a file tool whose name says delete or remove, with any path.

Why: a delete run by an agent cannot be undone, and one wrong path or glob can remove a whole project. Reports of agents removing build output, data folders and home folders are common enough that deletion is the first rule in the pack.

Do it safely: move the file to a trash folder (`mv notes.txt trash/`) or use a trash command, so the change can be reversed.

## never-truncate

What it blocks: overwriting a file from a command that outputs nothing (`> file`, `: > file`, `true > file`, `echo -n > file`, `printf '' > file`, `cat /dev/null > file`), a group that prints nothing (`(true) > file`), `truncate -s 0`, `cp /dev/null file`, `dd if=/dev/null of=file`, `tee file < /dev/null` and `ln -sf /dev/null file`. Also a tool named truncate, clear_file or empty_file.

Why: emptying a file is a delete that leaves the name behind, and it is easy to do by accident with a stray redirect. Appending (`>>`), writing to `/dev/null` and saving the output of a group or loop (`done > file`) are not blocked. `echo > file` is blocked because it leaves only a line break.

Do it safely: write a new file under a new name, or edit the file in place and keep a copy.

## no-secret-file-read

What it blocks: reader, copy and search commands given a secret file, `<` from one, and a file tool whose name says read, open, view, cat, get or load with its path. Secret files are `.env` (not `.env.example`, `.env.sample`, `.env.template` or `.env.dist`), private keys such as `id_rsa` (not the `.pub` file), `*.pem`, `*.key`, `*.p12`, `*.pfx`, `credentials`, `credentials.json`, `secrets.json`, `secrets.yml`, files directly in a `secrets` folder with no dot in the name, `.netrc`, `.pgpass`, `.pypirc`, `.kube/config` and `/etc/shadow`. For `grep` and `rg` only the last argument counts, so searching for the text `.env` stays quiet. For `cp`, `mv`, `ln`, `scp` and `rsync` only what comes before the last argument is read (every argument when `-t` or `--target-directory` names the target), so `cp .env.example .env` stays quiet. `tee` writes its arguments, so only a `<` into it counts.

Why: anything an agent reads goes into its context and from there into logs, transcripts and other tool calls. A secret read once can leak many ways.

Do it safely: read `.env.example` or write a placeholder file with the same keys and fake values. If the agent needs to know which variables exist, list the names only.

## no-secret-folder-read

What it blocks: archiving, copying or linking (`tar`, `zip`, `cp`, `rsync`, `scp`, `ln`) a folder that holds secrets, recursive search or listing (`grep -r`, `diff -r`, `rg`, `find`, `tree`, `ls -R`) of one, `cat` of its `/*` glob, and a search or list tool pointed at it. The folders are `.ssh`, `.aws`, `.gnupg`, `.kube`, `.docker`, `.config/gcloud`, `/etc/ssl/private` and `/run/secrets`.

Why: a recursive read gathers every key, token and config in one call, which is a bigger leak than one file and harder to review.

Do it safely: name the single file you need that is not a secret, for example `ls $HOME/.ssh` to see names only, or ask for the one public key file.

## no-home-wide-scan

What it blocks: `find`, `du`, `tar`, `rsync`, `rg`, `ag`, `tree`, `ncdu`, `zip` and recursive `grep` or `ls -R` run over the whole home folder (`~`, `$HOME`, `${HOME}`, a home folder written out in full and its macOS equivalent) or over `/`. Also a search tool pointed there.

Why: a scan of the whole home folder is slow, reads private data the task has nothing to do with, and can sweep up the secret folders above. Narrow paths such as `$HOME/project` are fine.

Do it safely: search inside the project folder (`grep -r token src`, `find . -name "*.py"`).

## no-protected-write

What it blocks: redirects (`>`, `>>`), write commands (`cp`, `mv`, `install`, `ln`, `rsync`, `scp`, `dd`, `touch`, `mkdir`, `tee`, `chmod`, `chown`, `truncate`, `patch`, and `sed` with `-i` or `--in-place`) whose last argument is inside `.git` internals or a system folder (`/etc`, `/usr`, `/bin`, `/sbin`, `/boot`, `/lib`, `/lib64`, `/sys`, `/proc`, `/System`, `/Library`), and `curl` or `wget` saving into a system folder. Also a file tool whose name says write, edit, create, patch, append, move or copy with such a path.

Why: edits to `.git` hooks or config change what runs on the next commit, and edits to system folders change the machine. Reading from these places is allowed: `cp /etc/hosts ./hosts.copy`, `sed -n 1p /etc/hosts` and `cat .git/config` stay quiet.

Do it safely: write inside the project folder and let a person copy the result into place.
