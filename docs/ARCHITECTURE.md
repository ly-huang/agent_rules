# Architecture and design decisions

## Two instruction scopes

[AGENTS.override.md](../AGENTS.override.md) directs work in this checkout and explicitly asks the agent to read [AGENTS.md](../AGENTS.md). Codex selects one instruction file per directory, giving the override priority. See [instruction discovery](https://developers.openai.com/codex/guides/agents-md/).

The [rule modules](../rules/) are the editable source. [scripts/rules.py](../scripts/rules.py) validates and joins them in a fixed order. The generated file is checked in so users can inspect the product and install without a build. Rebuilding it must leave the repository override untouched.

## Distribution boundary

[install.py](../install.py) uses only the Python standard library. Its FILES tuple defines the entire data payload for GitHub, local main, and ZIP sources. It includes the generated rules, [offline workflow](WORKFLOW.md), and two blank templates. An offline archive adds a checksum manifest. Maintenance instructions, handoff notes, scripts, and private drafts stay outside that payload. Review changes to FILES as distribution changes.

Remote sources resolve one revision before reading data. Local updates read committed main, independent of the checked-out branch. A repository fetch updates remote-tracking refs only. It does not update local main or global rules. Fast-forwarding local main can make new content eligible for a later, explicitly enabled local sync.

GitHub access is selected once per download. A dedicated token overrides the optional GitHub CLI. Otherwise the first API request doubles as the login check, avoiding an extra request and leaving credential handling to `gh`. Only a missing CLI or an initial login-required exit permits anonymous access. A connection that closes with EOF before any HTTP response gets one retry with the same credentials. HTTP errors and timeouts stop the download. Both paths use the same revision and blob checks.

## Profile lifecycle

The installer owns one marked section of the profile's AGENTS.md. It compares the current section with cached bytes and refuses conflicting edits. A lock serializes updates. Verified backups and per-file atomic replacement protect ordinary writes. A process interruption between file writes can require manual recovery. See [recovery](../README.md#personal-instructions-and-recovery).

The profile stores the tool, update policy, history, cached data, and private drafts under agent_rules/. No checkout is needed to read instructions, draft lessons, or roll back. Updates replace data only. New installations follow GitHub main by default so development updates need no release. Unpinned channels enable automatic updates at installation unless disabled. Existing preferences stay scoped to their source. Checks require a permitted invocation. Drafts become proposals through review and never change active rules on their own.
