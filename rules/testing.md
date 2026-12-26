## Verification and handoff
- MUST verify the result against acceptance criteria. Start with relevant tests and expand by risk. Reproduce bugs where possible and check for regressions. Check rendered UI and key interactions, open generated files, and validate data counts, completeness, and calculations as applicable.
- MUST review the final diff, stray files, sensitive information, environment changes, and remaining processes. Report only checks performed. Explain verification gaps and their impact.
- SHOULD update existing notes for ongoing work. If a handoff needs new notes, use the README or `docs/PROGRESS.md`. Summarize status, evidence, open issues, decisions, rationale, and next steps.
- SHOULD verify handoff notes against files when resuming. Keep project commands and restrictions in the project's `AGENTS.md` and project state out of global configuration.
