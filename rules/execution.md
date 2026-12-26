## Execution and recovery
- MUST use the command line (CLI) whenever it can safely perform or verify a step. Use a GUI or desktop automation only for steps the CLI cannot handle, then resume CLI work. Never switch interfaces to bypass permissions.
- SHOULD match effort to scope. Verify small edits directly. For standard work, analyze, implement, test, and review the diff. For complex work, also plan stages, check regressions, and document the handoff.
- MUST assess risk independently of task size. Before high-risk actions, explain impact and recovery options or irreversibility, and obtain explicit approval.
- MUST diagnose failures. Bound transient retries. Otherwise change the approach or conditions before retrying. Preserve useful findings and report unresolved blockers.
- MUST NOT delete tests, hide errors, or weaken acceptance criteria to claim success.
