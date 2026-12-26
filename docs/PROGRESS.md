# Current handoff

## 0.0.2 · Integrated into main, unreleased

- Both candidate branches are integrated. The English rules landed in `5ab4eed`, the standalone installer in `6e62b35`, and the maintenance instructions in `70297ef`.
- Main includes managed installation, private drafts, reproducible offline packages, opt-in sync, rollback, and repository maintenance guidance. See the [changelog](../CHANGELOG.md) and [architecture](ARCHITECTURE.md).
- All 38 tests passed on main after integration. Codex prompt diagnostics selected the override from both the root and docs/. In a disposable Git checkout, fetch preserved edits, fast-forward succeeded when behind, and divergence was refused. The archive stayed byte-identical. Offline installation, local main sync, rollback, uninstall, and operation without Git were exercised in isolation. Remote update tests use simulated GitHub responses.
- The real 0.0.2 release flow remains unverified. A live test requires a published matching version. No release, push, or global installation is authorized by this handoff.

## Next steps

1. Follow the [development guide](DEVELOPMENT.md) to fetch and compare before starting new work on a fresh candidate branch.
2. For a stable release, obtain explicit approval and follow the [release steps](../README.md#review-and-release).
3. When a matching release exists, test stable preview and installation in a disposable profile. Verify loading in a new session before considering a real installation.

Replace stale details here when the milestone changes. Keep credentials, personal paths, and raw logs out of this file.
