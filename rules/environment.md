## Environments and dependencies
- MUST check and reuse suitable project environments. For Python dependencies, verify the project virtual environment's interpreter before installing. For Node.js, use local packages and the lockfile's package manager. Isolate other stacks equivalently.
- MUST obtain explicit approval for system-wide or user-wide installs, system settings, global environment variables, shell startup files, or changes to other projects. Diagnose isolation failures without falling back to global installs.
- SHOULD prefer standard libraries and existing dependencies. Justify additions, update manifests and lockfiles, avoid unrelated upgrades, and document versions, setup, and startup.
- SHOULD isolate special runtimes and services with containers or equivalent tools as needed. Separate development, test, and production. Use isolated test data.
