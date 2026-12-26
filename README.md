# agent_rules

**0.0.1 · Unreleased development version**

This repository manages global Codex development guidelines with Git. For everyday use, read [AGENTS.md](AGENTS.md). To change a rule, edit its source in [rules/](rules/) and rebuild the file. Lessons and proposals stay local until reviewed and never become active automatically.

The rules are written in English. Use the CLI whenever possible. Only switch to a GUI for steps the CLI cannot perform or verify. Codex defaults to Chinese when communicating with the user.

## Getting started

You need Python 3.9 or later and Git 2.28 or later. The scripts use only the Python standard library. Run these commands from the repository root.

```sh
python3 scripts/rules.py check
python3 -m unittest discover -s tests -v
python3 scripts/rules.py preview
```

Use an absolute `CODEX_HOME` outside the rules repository. Compare the preview with your current global configuration. The diff can contain private local information. Keep it out of public discussions.

Once the user approves this release, run the following command from a clean `main` branch.

```sh
python3 scripts/rules.py publish --approved
```

The script writes to `~/.codex/AGENTS.md` by default. If you set `CODEX_HOME`, it writes to `$CODEX_HOME/AGENTS.md`. It appends the local repository path so other projects can find the guidelines and draft templates. Publish again if you move the repository.

Publication compares the script, modules, and generated file byte for byte with HEAD. Both publication and restoration require the full `--approved` flag. The script verifies a backup of an existing regular file before replacing it in full. It skips identical content and refuses to overwrite a symbolic link. Start a new session to verify that Codex loaded the rules.

## Rule modules

| Module | Scope |
| --- | --- |
| [Development](rules/development.md) | Goals, reuse, and failure diagnosis |
| [Execution](rules/execution.md) | CLI requirement, task size, risk, and recovery |
| [Environments](rules/environment.md) | Dependency isolation, lockfiles, and runtimes |
| [Files](rules/structure.md) | Directory layout, assets, caches, and temporary files |
| [Resources](rules/resources.md) | Cost, storage, checkpoints, and progress |
| [Security](rules/security.md) | Permissions, sensitive information, and publication |
| [Git](rules/git.md) | Preserving work, committing, and pushing |
| [Verification](rules/testing.md) | Testing, acceptance criteria, and session handoff |
| [Rule changes](rules/evolution.md) | Sanitized lessons, candidate rules, and human review |

## Turning project experience into rules

1. After a substantial task, look for reusable lessons. Keep project-specific commands in their original project. Remove sensitive details and check existing records for duplicates. Only with explicit write authorization, create the relevant draft and edit the file at the path printed by the command. The template must be a regular file and Git must ignore the destination.

   ```sh
   python3 scripts/rules.py draft lessons isolated-dependencies
   python3 scripts/rules.py draft proposals isolated-dependencies
   ```

2. A lesson can stand alone. Create a proposal only if a global rule needs to change. Include evidence, counterexamples, scope, and the smallest useful change. Check all modules for conflicting instructions. Give each module one second-level heading and put each rule on one line starting with `- MUST`, `- SHOULD`, or `- MAY`. Only the first module contains the title and introduction. The script checks basic formatting, duplicate rules, merge markers, and some patterns of sensitive information. Review meaning and privacy manually.
3. Start a candidate branch from a clean `main`. Edit the relevant module and update [CHANGELOG.md](CHANGELOG.md). For example, to change an environment rule, run the following commands.

   ```sh
   git switch -c candidate/isolated-dependencies
   # Edit rules/environment.md and CHANGELOG.md.
   python3 scripts/rules.py build
   python3 scripts/rules.py check
   python3 -m unittest discover -s tests -v
   git diff --check
   git diff -- rules/environment.md AGENTS.md CHANGELOG.md
   ```

4. Review and commit only the relevant files. Ask the user to review the diff and approve the merge into `main`. Preview again and publish only within the approved scope. Relaxing security restrictions, expanding permissions, and pushing to a remote require explicit authorization. The script never merges or pushes. The `--approved` flag only signals that the operator has obtained approval. The script cannot verify consent.
5. If another project cannot write to this repository, include a sanitized suggestion in the handoff. Global instructions prompt this review during a session. There is no background monitoring or automatic data collection.

**Public repositories** — Git ignores everything in `lessons/` and `proposals/` except the templates by default. Never force-add drafts. Review every outgoing commit and file before pushing. Browser uploads do not apply local Git ignore rules.

## Reviewing changes

Run these commands from the repository root. They do not install rules or contact a remote.

```sh
python3 scripts/rules.py status
python3 scripts/rules.py stats
python3 scripts/rules.py audit
```

- `status` compares the candidate with the installed file, including the local repository path. A matching version can still have different content. The version comes from the heading in `rules/development.md`.
- `stats` counts modules, rule bullets, generated bytes, and local Markdown drafts by kind. Compare these figures before and after a change to control context growth.
- Before a public push, verify the intended branch and run `audit` on the exact committed tip. It checks **all history reachable from HEAD**, including merged and deleted files. It rejects shallow history, uncommitted changes, drafts, links, submodules, binary or non-UTF-8 content, files over 2 MiB, selected sensitive filenames, and common patterns for home paths, email addresses, keys, and tokens. It checks commit messages and author and committer email addresses. It stops at the first problem. Review large files separately. GitHub noreply commit addresses and the synthetic test identity are allowed. Local `publish` also requires complete history free of committed drafts.
- Audit each intended branch tip separately. Other refs, tag messages, and ignored local files are outside this check. Review identities, diffs, and history manually. Pattern checks cannot certify privacy. An audit neither grants push permission nor runs automatically on push.

During maintenance, compare repeat errors, corrections, and rework with earlier evidence. Choose `ADD`, `MODIFY`, `MERGE`, `DEPRECATE`, or `REMOVE` in the proposal. Record the expected benefit and check it against later tasks. Revisit obsolete rules and request approval before changing active guidance.

## Rollback

To restore a local backup, use the filename printed during publication without its directory. The script backs up the current file before replacing it.

```sh
python3 scripts/rules.py restore AGENTS.md.bak-xxxxxxxx --approved
```

If the first installation had no previous file, move the installed file to a backup location to undo the installation. To reverse a shared change permanently, obtain approval, run `git revert <commit>`, then repeat the checks, tests, preview, and approved publication. Restoring a local backup leaves Git history unchanged.
