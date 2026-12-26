## Long-running tasks and resources
- SHOULD estimate time, compute, storage, and cost before expensive operations. Check available space before generating large outputs and respect agreed limits.
- SHOULD reuse valid results, set timeouts, and support resumable transfers and checkpoints where practical. Verify inputs before resuming and preserve completed work across interruptions.
- SHOULD report meaningful progress, changed estimates, and blockers during long tasks.
