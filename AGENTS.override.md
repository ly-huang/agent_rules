# Maintaining agent_rules

These instructions apply only to this checkout. Communicate in Chinese by default and write repository content in English. Use the CLI first.

## Start a development session

1. Check `git status -sb`, `git branch -vv`, and existing changes before editing. Read [AGENTS.md](AGENTS.md) explicitly for the shared guidelines. It is generated product content. This file governs repository maintenance. Neither file grants permissions.
2. Read [the handoff](docs/PROGRESS.md) and [development guide](docs/DEVELOPMENT.md). Review relevant README, architecture, changelog, and code. Verify notes against files and Git.
3. Unless offline or instructed otherwise, verify origin and run `git fetch --no-tags origin` once before development. Follow the development guide's sync checks. Only fast-forward a clean, strictly behind branch from its verified same-name upstream. Never integrate main into a candidate automatically. Preserve dirty work, local commits, and in-progress Git operations. Report failed fetches and continue safe local work.
4. After a fast-forward, reread changed instructions and handoff notes. Resume the relevant candidate. Start unrelated work from an up-to-date clean main on a new candidate branch.

## Make and verify changes

- Edit rules in `rules/`, regenerate with `python3 scripts/rules.py build`, and review the generated diff. Never edit the generated file directly.
- Keep repository-only instructions, progress, and private drafts out of installed rules and archives. For installation tests use a temporary CODEX_HOME outside the checkout.
- Run the checks in [DEVELOPMENT.md](docs/DEVELOPMENT.md). After substantive work, refresh [PROGRESS.md](docs/PROGRESS.md) in place. Record user-facing changes in CHANGELOG.md and design decisions in ARCHITECTURE.md.
- Obtain explicit user authorization for merging candidates into main, pushing, publishing releases, changing the real global profile, or enabling automatic updates. During repository development, use only disposable profiles for auto checks. A fetch or fast-forward of an already shared branch grants none of these permissions.
