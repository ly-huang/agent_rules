# agent_rules

**0.0.2 · Unreleased** — [English Codex guidelines](AGENTS.md) for CLI-first work, isolated environments, verification, and reviewed improvements. User communication defaults to Chinese. See the [agent workflow](docs/WORKFLOW.md) for session checks and private lessons.

## Install

Use Python 3.9+ and a reviewed copy of [install.py](install.py). GitHub and offline installs need neither Git nor a checkout. The installer uses the standard library. It targets `~/.codex` or an absolute `CODEX_HOME` outside this repository.

**New installs default to GitHub main with automatic updates enabled.** Use `--disable-auto` for manual updates. No release is required. The `github` alias follows the same default. A version pin selects a stable release on installation. Explicit `stable` never falls back to main. Existing installations keep their saved source on sync.

Choose one preview command.

| Source | Command |
| --- | --- |
| GitHub main (default) | `python3 install.py install` |
| Latest stable release | `python3 install.py install --source stable` |
| Specific stable release | `python3 install.py install --source stable --version 0.0.2` |
| Local committed main, requires Git | `python3 install.py install --source local --repo .` |
| Offline archive | `python3 install.py install --source ./rules.zip` |

Review the source, update policy, revision, and file changes. Previews exclude surrounding personal instructions. After approval repeat the same command with `--expect REVISION --approved`. Replace REVISION with the exact commit ID or archive SHA-256 from the preview. The flag signals approval to the tool. It cannot verify consent.

For an isolated offline trial, run these commands in a subshell with a fresh temporary profile. Keep this shell open to inspect the result.

```sh
CODEX_HOME="$(mktemp -d)" || exit 1
export CODEX_HOME
python3 install.py install --source ./rules.zip
# After review, replace REVISION with the printed archive checksum.
python3 install.py install --source ./rules.zip --expect REVISION --approved
```

GitHub installs and updates read one commit from `ly-huang/agent_rules` and verify blob IDs. The installer reports which access method it uses.

1. An explicit `AGENT_RULES_GITHUB_TOKEN` takes priority. If needed, supply a read-only token through a secret manager.
2. Otherwise, the installer uses `gh api` with your existing GitHub CLI authentication for github.com. No separate token setup is needed.
3. If `gh` is missing or the first request requires login (exit code 4), the installer uses anonymous HTTPS for this download.

The installer never stores credentials. A rejected token, rate limit, timeout, or failure during download stops the update and preserves the installed rules. Retry later or use a reviewed ZIP. Updates download data only. Existing installations need a separate, reviewed installer upgrade to use this authentication order.

## Use and update

Set the tool path for the selected profile. Start a new Codex session to load changed rules.

```sh
tool="${CODEX_HOME:-$HOME/.codex}/agent_rules/scripts/install.py"
python3 -I "$tool" status
python3 -I "$tool" doctor
python3 -I "$tool" guide
```

| Task | Arguments after `python3 -I "$tool"` |
| --- | --- |
| Preview saved source or switch source | `sync` or `sync --source main` |
| Apply reviewed changes | Repeat the preview arguments with `--expect REVISION --approved` |
| Preview re-enabling updates | `sync --source main --enable-auto` |
| Run an authorized check | `auto` |
| Stop automatic updates offline | `pause --approved` |
| Restore previous cached rules and pause | `rollback --approved` |
| Remove managed rules and configuration | `uninstall --approved` |

**Approving an install with automatic updates enabled authorizes future updates from that channel without individual review.** New unpinned main, stable, and local installs enable updates by default. Existing profiles keep their setting on the same channel. Switching sources pauses updates unless you explicitly use `--enable-auto`. Main trusts every commit. Choose stable to follow published releases only. Local follows the local main ref without pulling. A version pin disables automation and applies to one operation. ZIP updates are manual.

When permitted, the agent runs `auto` at session start. Successful checks are spaced at least 24 hours apart. For predictable timing, an existing scheduler can run the same command. No service or hook is installed. Offline failures, automatic downgrades, and changed same-version stable tags leave active rules intact.

### Personal instructions and recovery

Only the `AGENT_RULES:BEGIN` through `AGENT_RULES:END` block in `AGENTS.md` is managed. Keep personal edits outside it. The profile's private `agent_rules/` directory holds configuration, backups, versions, drafts, and the standalone tool. Uninstall retains backups, versions, drafts, and the tool. It removes the global file only if it created it and nothing else remains.

- For changed markers or managed text, preserve personal edits, compare against private backups, and restore the last managed block exactly. Run `doctor` to check the installation and global override.
- After an interruption, inspect the target, cache, and config. Clear `update.lock` only after verifying no updater is running.
- To migrate 0.0.1, back up the file and remove only the verified old rules and local footer. For pre-0.0.2 whole-file backups, `python3 scripts/rules.py restore AGENTS.md.bak-xxxxxxxx --approved` works only outside managed installations.

## Maintain and package

For a new development session, read the [repository instructions](AGENTS.override.md), [current handoff](docs/PROGRESS.md), [development guide](docs/DEVELOPMENT.md), and [architecture](docs/ARCHITECTURE.md). Fetch first and fast-forward only a clean branch behind its own verified upstream.

Maintainers need Git 2.28+ and Python 3.9+. Follow the [workflow](docs/WORKFLOW.md) and keep drafts private. Repository drafts use `python3 scripts/rules.py draft lessons SLUG` or `draft proposals SLUG`. Never force-add drafts. Browser uploads ignore Git exclusions.

Start a candidate branch from clean main. Edit the relevant [module](rules/) and [changelog](CHANGELOG.md). Each module has one second-level heading and one rule per line beginning with `- MUST`, `- SHOULD`, or `- MAY`. Only [development.md](rules/development.md) contains the version and introduction.

```sh
python3 scripts/rules.py build
python3 scripts/rules.py check
python3 -m unittest discover -s tests -v
python3 scripts/rules.py stats
python3 scripts/rules.py status
python3 scripts/rules.py preview
git diff --check
python3 scripts/rules.py package ./rules.zip
```

`stats` reports rule and draft counts and generated bytes. `status` compares all four candidate files with the installed cache. `preview` shows working-tree changes. Use the standalone installer's preview for the exact source revision. Legacy `publish --approved` selects local main after checking history, cleanliness, and tracked inputs.

Distribute the reviewed installer alongside the ZIP. The reproducible archive contains only the rules, workflow, two templates, and a SHA-256 manifest. Verify the printed archive checksum through a trusted channel. Internal checksums detect damage but cannot establish authorship. Keep distribution files out of commits.

### Review and release

Review the diff and stage only intended files. Obtain separate authorization for merging, pushing, and publishing. Before a public push, run `python3 scripts/rules.py audit` on each clean committed tip. It scans reachable history including merged and deleted files, commit messages, and email addresses. It rejects shallow history, tracked drafts, links, submodules, binary or non-UTF-8 files, files over 2 MiB, and selected sensitive patterns.

Review identities, contents, tags, and other refs manually. An audit cannot guarantee privacy or grant approval. To publish stable, create an approved non-draft, non-prerelease GitHub release tagged `vX.Y.Z` matching the rules heading. A push alone does not publish stable. To reverse shared changes, review a Git revert and repeat verification.
