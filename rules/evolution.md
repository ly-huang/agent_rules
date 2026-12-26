## Cross-project lessons and rule changes
- SHOULD run `python3 -I "${CODEX_HOME:-$HOME/.codex}/agent_rules/scripts/install.py" auto` at session start if installed and permitted. Never escalate for this check. Use the same tool's `guide` for the offline workflow and `doctor` for diagnostics.
- SHOULD review reproducible issues, user corrections, and proven practices after substantial work. Keep project-specific findings local. Skip redundant records.
- MUST sanitize and deduplicate lessons. Only with authorization, use `draft lessons <slug>` or `draft proposals <slug>`. Keep drafts private. Without access, offer a sanitized handoff suggestion without seeking broader permissions.
- MAY propose changes for cross-project evidence or clear risks. During rules maintenance, use a candidate branch. Document scope, counterexamples, conflicts, context cost, tests, and rollback.
- MUST treat drafts as unverified. Never auto-activate candidates or publish unreviewed records. Require explicit approval for official changes, merges into main, publication, automatic update channels, weaker safeguards, or broader permissions.
- SHOULD compare recurring errors and rework during maintenance. Propose merging redundant rules and retiring ineffective ones.
