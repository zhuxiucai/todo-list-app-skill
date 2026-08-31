# Todo清单 Bulk Workflow

Use with `todo-list-app` plus `durable-batch-workflows` when a Todo task spans many counted batches or requires repeated human decisions.

## Required work directory

Keep these machine-readable artifacts:

- `manifest.json`: every input batch, expected item count, result path, status, written version.
- `status.json`: run ID/PID, state, wave, stage, timestamps, progress, last verified result, blocker.
- `pending-review.json`: uncertain candidates with source wave.
- `decisions.json`: exact user decisions, `applied`, and `no_change` flags.
- `rejected.json`: second-review rejections.
- `runner-prompts/`, `runner-logs/`, `snapshots/`.
- runner lock plus the shared Todo mutation lock.

Write JSON atomically through temp file + rename.

## Validated classification stages

1. Build a read-only snapshot of active task texts and categories.
2. Normalize whitespace and group exact duplicate titles, but preserve row IDs and old category IDs.
3. Split into counted batches of about 60 unique texts.
4. Run initial semantic review with three concurrent children. Require:
   - allowed categories only;
   - every candidate has text/current/new/confidence/reason;
   - `high + medium + unchanged = reviewed`;
   - no proposed `new_category=未分类`.
5. Independently review every high/medium proposal into approve / ask user / reject.
6. Auto-apply only approved changes through the Todo synchronization invariant.
7. Append uncertain items to `pending-review.json` and rejected items to `rejected.json`.
8. Continue automatically to the next wave.

## Human review

Compute unresolved items as exact `pending - decisions`. Do not destructively remove entries while the runner can append.

- Wake the owning conversation at 20 unresolved items, or when the pipeline completes with a smaller remainder.
- Present a numbered table with current category and A/B/C choices.
- Accept terse replies and explicit category names.
- Apply each answered group immediately, then append to `decisions.json`.
- Manual and automated writes share the same mutation lock.

## App window policy

- Existing window: background AX refresh; verify foreground app unchanged.
- Closed window: never reopen automatically. Cloud-verified work may continue only when explicitly designed for `localSyncDeferred`; otherwise stop the write.
- A remote write verified by task ID must not be replayed because the local cache lagged. Retry only missing local convergence or the missing task ID.

## Monitoring

Agent monitoring receives only run start, wave start/complete, quiet-stage heartbeat, blocker, and verified completion. Human category questions stay in the task topic.

Delayed notifications from old PIDs are not current failures. Always compare the notification PID/run with `status.json` before acting.

## Provider failures

- Preserve valid sibling outputs.
- Retry only the failed counted batch in isolation.
- If isolated retry succeeds after concurrent timeout, reduce concurrency (three workers was stable in the validated run).
- Deterministic schema failure is `blocked`, not blind auto-restart.
- Unexpected process exit while state remains `running` may resume from the manifest.

## Completion reconciliation

Before claiming completion, deterministically verify:

- manifest completed count equals total batch count;
- raw pending count equals decisions + unresolved;
- unresolved is zero after final user group;
- every confirmed mutation was cloud-read back by task ID;
- local and cloud versions converge;
- local `status <> 'sync'` count is zero;
- final summary records applied/no-change totals and final version.
