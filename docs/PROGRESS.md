# Current handoff

## 0.0.2 · GitHub CLI authentication

- Candidate based on main at `34f4718`. GitHub installs and updates prefer an explicit token, then GitHub CLI, then anonymous HTTPS when the CLI is absent or requires login on the first request.
- All 49 offline tests and package input checks passed. A disposable profile passed live main preview, installation, automatic sync via GitHub CLI, diagnostics, and uninstall with personal content preserved. Stable release selection and failure cases used simulated responses.
- The installed updater is outside the data payload. Existing profiles require a separately approved tool upgrade. See [architecture](ARCHITECTURE.md) and the [changelog](../CHANGELOG.md).

## Next steps

1. Follow the [development guide](DEVELOPMENT.md) to start new work from synchronized main and audit the committed tip before pushing.
2. For a stable release, obtain explicit approval and follow the [release steps](../README.md#review-and-release).
3. When a matching release exists, test stable preview and installation in a disposable profile. Verify loading in a new session before considering a real installation.

Replace stale details here when the milestone changes. Keep credentials, personal paths, and raw logs out of this file.
