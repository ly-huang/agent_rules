## Environments and dependencies
- MUST reuse suitable isolated environments. Verify the project's Python virtual environment and interpreter before installing dependencies. For Node.js, use local packages and the lockfile's package manager. Isolate other stacks equivalently.
- MUST get explicit approval for global or user-wide installs, system settings, global variables, shell startup changes, or edits to other projects. Diagnose isolation failures without falling back to global installs.
- SHOULD prefer standard libraries and existing dependencies. Justify additions, update manifests and locks, avoid unrelated upgrades, and document versions, setup, and startup.
- SHOULD isolate special runtimes and services as needed. Separate development, test, and production. Use isolated test data.
