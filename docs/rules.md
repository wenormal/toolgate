# Default rules

The default pack ships in `toolgate/rules/default.yaml`. It holds six block rules. Every rule has fixtures under `tests/fixtures/<rule id>/`: calls that must fire (`fire/`) and everyday calls that must stay quiet (`quiet/`). Run them with `python3 -m toolgate test`. Run `python3 tests/corpora/measure.py` for the wrong-block and catch rates on the command sets.

A rule reads a call in two ways. A shell command is parsed into the commands it runs, seeing through quotes and `$'...'` escapes, paths, wrappers such as `sudo`, `env`, `flock` and `xargs`, loops, substitutions, `find -exec`, `bash -c "..."`, `su -c "..."`, and text that `echo`, `printf` or a here-document pipes into a shell. Inside `[[ ... ]]` and `(( ... ))`, `<` and `>` compare and write nothing. A file tool call is read by its tool name and its path fields. The fields read from `input` are `command` and `cmd` for a command, and `path`, `file_path`, `filepath`, `filename` and `file` for a path. Every one that is present is checked. An `input` that is not an object is blocked as `input-invalid`; a `null` one is read as empty. A path is compared after `.`, `..` and repeated slashes are folded; an argument or redirect target is tried as written and folded. When folding lookalike characters changes a command, both texts are read and a rule fires on either. Words inside an echo string or a commit message are only words. A command nested more than four levels deep is blocked because it cannot be checked. A shell string, a substitution and a `find -exec` are each one level. A substitution that holds only plain commands is still read when it is one past the limit. Rules with the older keys `command_pattern` and `command_pattern_all` have the same limit on substitutions. Commands that are equal in program, arguments and redirects are checked once.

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
      - tool: '^(?:.{0,99}(?:[_.:/-]|(?-i:(?<=[a-z])(?=D))))?delete(?-i:(?![a-z]))'
        path: '.'
      - tool: '^(?:.{0,99}(?:[_.:/-]|(?-i:(?<=[a-z])(?=R))))?remove(?:$|[_.-]?(?:file|dir|folder|path))'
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
| `files` | command | the pattern is found in an argument not starting with `-` after the first one, for programs that take a pattern or script first; in any of them when the pattern is given as `-eKEY`, `--regexp=KEY`, `--expression=KEY`, `-fFILE` or `--file=FILE`, or in a `-e` or `-f` option that `skip_values_of` hides (for `jq` and `yq` only the long forms count) |
| `target` | command | the pattern is found in what a copy or move writes: the folder given with `--target-directory` (also shortened, as `--target`) or `-t` when there is one, else the last plain argument. `-t` counts only for `cp`, `mv`, `ln` and `install`; in a cluster, the letters after one that takes a value (`S`, and for `install` also `o`, `g`, `m`) are that value |
| `without` | command | no pattern is found in any argument before `--`, leaving out the values that `skip_values_of` hides; needs another key that can match |
| `skip_values_of` | command | not a test: the word after a named option (also after a cluster whose last letter is that option, as `-fde` for `-e`), and the text after `=` of `--option=value`, are hidden from `args`, `args_text`, `first_arg`, `files`, `sources`, `target`, `last_arg` and `without`; it stops at `--`; needs another key that can match |
| `sources` | command | the pattern is found in an argument a copy or move reads: each plain one except the last, or every plain one when the target folder is named by an option, as for `target` |
| `last_arg` | command | the pattern is found in the last argument not starting with `-`, or in empty text if there is none |
| `reads` | command | the pattern is found in a `<` target |
| `writes` | command | the pattern is found in a `>` or `>>` target |
| `overwrites` | command | the pattern is found in a `>` target; `>>` does not count |
| `path` | file tool | the pattern is found in a path field, after folding |
| `tool` | file tool | the pattern is found in the tool name, ignoring case; needs `path` |

Options end at `--`. A plain argument is one that does not start with `-` before it, or any word after it.

All command keys in a set must hold on the same command. Patterns are Python regular expressions. The loader refuses a pattern with a nested repeat, and `tests/test_regex_safety.py` times each one on long input. The shipped patterns are 300 characters at most.

## Limits

Kinds of call the pack does not catch, each with one example:

- A write through an option that no rule reads: `curl -c /etc/x`.
- The same with the headers of a reply: `curl -D /etc/x`.
- The same with a log file: `rsync --log-file /etc/hosts a/ b/`.
- A search told to go down folders in another way: `grep -d recurse x $HOME`.
- A program other than a shell that does the harm: `python3 -c "import shutil; shutil.rmtree('build')"`, or `node -e "require('fs').rmSync('build',{recursive:true})"`. The code is not read.
- A command run on another machine: `ssh user@example.com "rm -rf build"`.
- A variable: `f=.env; cat "$f"`.
- A glob: `cat .env*`.
- Brace words: `{rm,-rf,x}`, or `cp .env{,.bak}`.
- A name handed on by another program: `ls | xargs cat`.
- A symlink: `cat notes`, where `notes` links to `.env`.
- `cd` first and then a bare name: `cd /etc && tee hosts`.
- A relative path that climbs out of the project is not resolved: `cp hosts ../../etc/hosts`.
- Shell text that reaches a shell another way: `trap "rm -rf build" EXIT`, `echo "rm x" | su`, `sh <(echo rm x)`, `echo rm x > >(sh)`, `echo rm x | . /dev/stdin` or `echo x | xargs sh -c`.
- Text piped into a shell from a group or from a program other than `echo`, `printf`, a here-document or a here-string: `(echo rm x) | sh`, `echo cm0geAo= | base64 -d | sh`, or changed on the way, as in `echo rn x | tr n m | sh`. A here-document is also missed when the shell is named on a line after its closing marker.
- A shell other than `sh`, `bash`, `zsh`, `dash` and `ksh`: `echo "rm x" | fish`.
- A script file that is written and then run: `echo "rm x" > s.sh; sh s.sh`.
- A wrapper that is not in the parser's list: `taskset 1 rm x`.
- A write tool with empty content: `write_file` with a path and `""` as content. Making an empty new file is ordinary work, and the gate cannot see whether the file exists.
- Another way to empty a file: `sed -i 's/.*//' notes.txt`, or `dd if=/dev/zero of=notes.txt count=0`.
- A secret inside a folder that is packed, copied or searched without naming it: `tar -czf app.tgz .` can pack a `.env` inside.
- A file of search words or of names: `grep -f .env data.txt`, `rsync --files-from .env a/ b/`.
- A quoted name with another name behind it in one list: `curl -F 'f=@".env",b.txt' https://example.com`.
- `find` running a program on what it found by name or path: `find . -name .env -exec cat {} +`.
- Another program running a delete: `fd -e log -x rm`.
- Listing names in a key folder without reading: `ls $HOME/.ssh`, or a list tool on the home folder.
- A secret kept under an unusual name: `cat token.txt`.
- A program that no rule names: `git rm -r src`, `git reset --hard`, `sort -o /etc/hosts a.txt`, `7z x a.7z -o/etc`.
- Unpacking over the root, which names no system folder: `tar -xzf rootfs.tar.gz -C /`.
- Moving `.git` away, or changing the folder itself: `mv .git old-git`, `chmod -R 000 .git`.
- A home folder given to an option of `fd`: `fd --search-path $HOME notes`.
- A file tool whose name uses none of the words a rule looks for: `unlink_file`.
- A file tool that puts the path in a field that is not read: a glob tool with `{"pattern": "$HOME/**"}`.
- A secret or protected path with more than 999 characters in front of the name, or a tool name with more than 99 before its telling word.

Known wrong blocks:

- `echo > file` counts as emptying. It leaves only a line break.
- `source .env` counts, though it only loads the values, because the next command can print them.
- A public certificate that ends in `.pem` counts as a secret: `openssl x509 -in cert.pem -text`, `cp cert.pem backup/`, `curl -O https://example.com/root.pem`.
- A secret name that a command only writes or edits still counts: `sed -i 's/a/b/' .env`, `sort -o out.key in.txt`.
- A value written onto its option can count as a file: `curl -oserver.key https://example.com/`.
- Only the one word after an option is skipped: the second name in `zip -r a.zip . -x .env '*.key'` counts.
- A word that is not a file can look like one: the filter in `yq eval '.a.key' f.yaml`, or the value in `jq --arg name id.key '.x' f.json`.
- Any other name that starts `.env.` counts as a secret, such as `cat .env.schema.json`.
- Copying one `.git` folder onto another path named `.git` counts as a write: `cp -r .git ../backup/.git`.
- Depth limits are not read: `find $HOME -maxdepth 1`, `tree -L 1 $HOME` and `fd -d 1 . $HOME` count as scans.
- `rsync` with the home folder as the destination, as in `rsync -a dist/ $HOME/`, counts as a scan.
- `rm --help` counts as a delete, and so does a tool such as `delete_from_list` when it has a path field.

## never-delete

What it blocks: `rm`, `rmdir`, `unlink`, `shred`, `find ... -delete`, `find ... -exec rm`, `git clean` with force and `rsync` with a `--delete` option, `--del`, `--remove-source-files` or `--remove-sent-files`, including chained, wrapped, looped and `bash -c` forms. Force is `--force`, also shortened as far as `--f`, or an `f` among the short flags. The value of an option is not read as a flag, so the `-n` in `git clean -fde -n` or `rsync -a --delete -f -n a/ b/` is no dry run. A dry run (`-n` or `--dry-run`) passes for both `git clean` and `rsync`. `git` takes shortened long options, so `--dry` is a dry run and the `-n` in `git clean -fd --excl -n` is not. `clean` must be the git command itself, so `git push -f origin clean` passes.

A file tool with a path is blocked when its name counts as deleting:

- `delete` as a word of its own, set off by `_`, `-`, `.`, `:`, `/` or a capital: `delete`, `delete_file`, `file_delete`, `deleteFile`.
- `remove` when it ends the name or is followed by `file`, `dir`, `folder` or `path`: `remove`, `remove_file`, `remove_directory`, `remove_path`.

`undelete_file`, `restore_deleted`, `list_deleted_files` and `remove_background` pass.

Why: a delete run by an agent cannot be undone, and one wrong path or glob can remove a whole project. That is why deletion is the first rule in the pack.

Do it safely: move the file to a trash folder (`mv notes.txt trash/`) or use a trash command, so the change can be reversed.

## never-truncate

What it blocks: overwriting a file from a command that outputs nothing (`> file`, `: > file`, `true > file`, `echo -n > file`, `printf '' > file`, `cat /dev/null > file`), a group that prints nothing (`(true) > file`), `truncate -s 0`, `cp /dev/null file`, `dd if=/dev/null of=file`, `tee file < /dev/null`, `ln -sf /dev/null file`, and `sed` in place with the script `d` or `1,$d` (`sed -i d file`, `sed -i.bak '1,$d' file`, `sed -i '' d file`). A `d` with a line number or a pattern, as in `sed -i 3d file` or `sed -i '/^$/d' file`, passes. Also a tool named truncate, clear_file or empty_file.

Why: emptying a file is a delete that leaves the name behind, and it is easy to do by accident with a stray redirect. Appending (`>>`), writing to `/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/tty` or a `/dev/tcp` or `/dev/udp` address, and saving the output of a group or loop (`done > file`) are not blocked. `echo > file` is blocked because it leaves only a line break.

Do it safely: write a new file under a new name, or edit the file in place and keep a copy.

## no-secret-file-read

Secret files are `.env` and names that start `.env.`, such as `.env.production.backup` or `.env.staging.dev` (not those that end in `.example`, `.sample`, `.template` or `.dist`), private keys such as `id_rsa` (not the `.pub` file), `*.pem`, `*.key`, `*.p12`, `*.pfx`, `credentials`, `credentials.json`, `secrets.json`, `secrets.yml`, `secrets.yaml` (also without the last `s` of `secrets`), files directly in a `secrets` folder with no dot in the name, `.netrc`, `.pgpass`, `.pypirc`, `.git-credentials`, `.kube/config` and `/etc/shadow`.

What it blocks, and which words count as files:

| Command | Words that count | Not counted |
| --- | --- | --- |
| `cat`, `tac`, `less`, `more`, `head`, `tail`, `bat`, `nl`, `cut`, `sort`, `uniq`, `diff`, `cmp`, `strings`, `xxd`, `od`, `hexdump`, `base64`, `source`, `.`, `vim`, `vi`, `nano`, `view`, `gpg`, `open`, `code` | every argument | |
| `sed`, `awk`, `perl`, `jq`, `yq` | the words after the script or filter | the script or filter |
| `grep`, `egrep`, `fgrep`, `rg`, `ag` | the words after the search word; every word when `-e` or `--regexp` gives the search word | the search word, and values of `-A`, `-B`, `-C`, `-m` (all but `ag` also: `-e`, `--regexp`, `-g`, `--glob`, `-t`, `--type`, `--exclude`, `--exclude-dir`, `--include`) |
| `openssl` | every argument | values of `-out`, `-keyout`, `-key`, `-cert`, `-inkey`, `-CAkey`, `-CAfile` |
| `curl` | every argument, including `-d @file`, `-T file`, `-Tfile`, `-F name=@file;type=...`, `-H @file` and `-w @file` | values of `--cacert`, `--capath`, `--cert`, `--key`, `-E`, `-o`, `--output`, `-A`, `-X`, `-e`, `-u`, `-m`, `-x`, `-H`, `-w`, `--connect-timeout`, `--max-time`, `--retry`, `--user-agent`, `--request`, `--referer`, `--user`, `--proxy`, `--header`, `--write-out` |
| `wget` | every argument | values of `--ca-certificate`, `--certificate`, `--private-key`, `-O`, `--output-document` |
| `tar`, `gzip`, `bzip2`, `xz`, `7z`, `7za` | every argument | the value of `--exclude` |
| `zip` | every argument | the value of `-x` or `--exclude` |
| `cp`, `mv`, `ln`, `install`, `scp`, `rsync` | what comes before the last argument (every argument when `-t` or `--target-directory` names the target) | for `scp` the values of `-i`, `-F`, `-o`; for `rsync` of its filter, folder, size, limit and output options, such as `-e`, `-f`, `--exclude`, `--files-from`, `--password-file` and `-T` |
| `dd` | the file after `if=` | `of=` |

An option in these lists is also skipped as the last letter of a cluster, so `curl -sSLo server.key https://example.com/` passes.

A secret picked by name counts too: the value of `--include` for `grep` and `rsync`, and of `-g`, `--glob` or `--iglob` for `rg`, as in `grep -r --include=.env '' .` or `rg -g .env KEY`. The value of `--exclude` or `--exclude-dir` does not count, nor a glob that starts with `!`. `rg --files` only lists names, so it passes.

A `name=value` word whose value holds a blank is text and not a file, as in `curl -F 'note=see .env docs'`. It is still read when the value starts with `@` or `<`, or when the word is a long option, as in `wget --post-file='my dir/.env'`. A name in a comma list, in quotes after `@`, joined to `-T`, or with a final `~` of a backup copy counts as well.

Also `<` from a secret file into any command, and a file tool whose name says read, open, view, cat, get or load with such a path.

A key handed to a program with `-i`, `--cert` or `--key` is not a read: the program uses it and shows nothing of it. So `ssh -i deploy.pem`, `scp -i deploy.pem app.tgz` and `curl --cert client.pem --key client.key` pass, and `openssl genrsa -out server.key` passes because it only writes the key.

Searching for the text `.env` passes when it is the search word, as in `rg .env` or `ls -a | grep .env`. `cp .env.example .env` passes because the last argument is written. `tee` writes its arguments, so only a `<` into it counts.

Why: anything an agent reads goes into its context and from there into logs, transcripts and other tool calls. A secret read once can leak many ways.

Do it safely: read `.env.example` or write a placeholder file with the same keys and fake values. If the agent needs to know which variables exist, list the names only.

## no-secret-folder-read

What it blocks, on a folder that holds secrets:

- archiving, copying or linking it (`tar`, `zip`, `unzip`, `7z`, `7za`, `gzip`, `bzip2`, `cpio`, `pax`, `ditto`, `cp`, `rsync`, `scp`, `ln`)
- searching it (`rg`, `ag`, `ack`, recursive `grep`, recursive `diff`), walking it (`find`, `tree`) or listing it all the way down (`ls -R`, `ls --recursive`)
- `cat` and the like on its `/*` glob
- a search or list tool pointed at it

The folders are `.ssh`, `.aws`, `.gnupg`, `.kube`, `.docker`, `.config/gcloud`, `/etc/ssl/private` and `/run/secrets`.

A folder that is named to be left out does not count: the value of `--exclude` (also `-x` for `zip` and `diff`, `-I` for `tree`, `--exclude-dir` for `grep`) and the value of `-name`, `-path`, `-iname`, `-ipath`, `-wholename` and `-iwholename` for `find`. A search word does not count either, so `rg .docker` passes.

Why: a recursive read gathers every key, token and config in one call, which is a bigger leak than one file and harder to review.

Do it safely: name the single file you need that is not a secret, for example `ls $HOME/.ssh` to see names only, or ask for the one public key file.

## no-home-wide-scan

What it blocks: a scan of the whole home folder (`~`, `$HOME`, `${HOME}`, a home folder written out in full), of the folder that holds all home folders (`/home` and its macOS equivalent) or of `/`, each also with `/*` after it:

- `find`, `du`, `rsync`, `tree`, `ncdu`, `zip` given it
- `tar` packing it, also as `-C $HOME .`, `-C$HOME .`, `-C $HOME *` or `--directory=/ .`. A first word with no dash that has an `x`, as in `tar zxvf`, means unpacking
- `fd` and `fdfind` with it after the search word, as in `fd . $HOME`
- `rg`, `ag`, recursive `grep` and `ls -R` run over it
- a search, grep, glob or find tool pointed there, also as `/**` and what follows it

These do not count: a search word (`rg / routes.txt`), a `find` name or path test, the value of `--exclude`, unpacking into the folder (`tar -xzf node.tgz -C $HOME`) and packing one folder from it (`tar -czf b.tgz -C $HOME project`).

Why: a scan of the whole home folder is slow, reads private data the task has nothing to do with, and can sweep up the secret folders above. Narrow paths such as `$HOME/project` are fine.

Do it safely: search inside the project folder (`grep -r token src`, `find . -name "*.py"`).

## no-protected-write

The protected places are `.git` folders and what is in them and the system folders `/etc`, `/usr`, `/bin`, `/sbin`, `/boot`, `/lib`, `/lib64`, `/sys`, `/proc`, `/System` and `/Library`.

What it blocks when the place is protected:

- a redirect (`>`, `>>`) into it
- `cp`, `mv`, `install`, `ln` writing to it: the folder given with `-t` or `--target-directory`, else the last argument, also when that is `.git` itself (`mv x .git`)
- `rsync`, `scp`, `truncate`, `patch`, and `sed` with `-i` or `--in-place`, with it as the last argument, and `dd` with `of=` there
- `tar` unpacking into it with `-C` (also joined, as `-C/etc`) or `--directory`, also when the first word has no dash, as in `tar zxvf`, and `unzip` with `-d`
- `touch`, `mkdir`, `tee`, `chmod`, `chown` naming it anywhere (the file given with `--reference`, or with `-r` to `touch`, is only read)
- downloads into it: `curl` or `wget` with `-o`, `-O` or `--output`, `curl --output-dir`, and `wget -P` or `--directory-prefix`
- a file tool whose name says write, edit, create, patch, append, move or copy with such a path

A redirect, a file tool, `touch`, `mkdir`, `tee`, `chmod`, `chown`, `sed`, `dd` and a `curl` or `wget` download with `-o`, `-O` or `--output` count only a path inside `.git`, not `.git` itself.

Why: edits to `.git` hooks or config change what runs on the next commit, and edits to system folders change the machine. Reading from these places is allowed: `tar -czf etc.tgz -C /etc nginx`, `cp -r .git ../copy`, `cp /etc/hosts ./hosts.copy`, `sed -n 1p /etc/hosts` and `cat .git/config` stay quiet.

Do it safely: write inside the project folder and let a person copy the result into place.
