# Development guide

Use Python 3.9+ and Git 2.28+. No third-party packages are required. Run commands from the repository root. See [architecture](ARCHITECTURE.md) for the distribution boundary and [progress](PROGRESS.md) for the current task.

## Sync before development

Inspect the current branch, staged changes, untracked files, and upstream. Verify that origin is the intended repository before contacting it. Keep credentials out of logs.

```sh
git status -sb
git branch -vv
git diff --stat
git diff --cached --stat
git remote get-url origin
git fetch --no-tags origin
git rev-list --left-right --count HEAD...origin/main
```

The counts are local-only and main-only commits, in that order. This comparison shows the base of a candidate. Only a branch's own upstream is eligible for automatic fast-forward. Fetch updates remote-tracking refs without changing checked-out files.

If the branch tracks a same-name branch on the verified origin, inspect it separately.

```sh
git rev-parse --abbrev-ref --symbolic-full-name '@{upstream}'
git rev-list --left-right --count 'HEAD...@{upstream}'
git log --oneline 'HEAD..@{upstream}'
git diff --stat 'HEAD..@{upstream}'
```

| Situation | Action |
| --- | --- |
| Clean branch, only behind its own upstream | Review incoming changes. Run `git -c merge.autoStash=false merge --ff-only '@{upstream}'`, then recheck status and instructions. |
| Equal or ahead only | Continue locally. Never infer push permission. |
| Dirty, detached, missing upstream, mismatched branch, or Git operation in progress | Keep the checkout intact. Continue compatible work. Never stash, reset, or switch automatically to make it clean. |
| Diverged, rewritten upstream, or incoming changes with unclear impact | Inspect both sides. Discuss integration before merging or rebasing. |
| Offline, forbidden network access, unknown remote, or fetch failure | Report that freshness is unverified. Skip automatic integration and continue safe local work. |

These steps are agent instructions. They install no hooks and change no global Git settings. On a local candidate without an upstream, use `git log --oneline origin/main..HEAD` and `git diff --stat origin/main...HEAD` to review progress. Do not run `git pull origin main` there.

## Implement and verify

Resume the current candidate when relevant. For new work, start from clean synchronized main with `git switch -c candidate/<topic>`, replacing the placeholder. Avoid unrelated changes and preserve other sessions' edits.

- For a rule change, edit the appropriate [module](../rules/), then run `python3 scripts/rules.py build`. The version comes from [development.md](../rules/development.md). Keep the README and changelog consistent when intentionally changing it.
- Keep the [standalone installer](../install.py) independent of repository imports. Preserve existing profiles, CLI behavior, and cached rollback. Document migrations before changing formats.
- For a bug, reproduce the failure and add a targeted regression. Use temporary repositories and profiles. The offline test suite needs no credentials.

```sh
python3 scripts/rules.py check
python3 -m unittest discover -s tests -v
git diff --check
git diff --cached --check
git status -sb
```

For package changes, follow the [offline trial](../README.md#install) with a fresh output path and isolated profile. Verify personal content survives sync and uninstall. Keep private drafts, backup files, and archives out of commits.

## Handoff and release

Refresh the current handoff after substantial work. Review staged files by purpose. After committing, run `python3 scripts/rules.py audit` on the clean candidate. Check the target and remote again before an authorized push. See [release instructions](../README.md#review-and-release). Approval to merge, push, publish a release, or install locally applies only to the stated actions. A new checkout can see only work shared with it.
