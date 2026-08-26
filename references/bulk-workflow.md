# Todo清单 bulk workflow

Use this workflow when a Todo task spans many counted batches or requires repeated human decisions.

## Durable artifacts

Keep machine-readable files such as:

- `manifest.json`: every input batch, expected item count, result path, status, and written version.
- `status.json`: run identity, stage, timestamps, progress, last verified result, and blocker.
- `pending-review.json`: uncertain candidates with their source batch.
- `decisions.json`: exact user decisions plus `applied` and `no_change` flags.
- `rejected.json`: independent-review rejections.
- `runner-logs/` and `snapshots/`.
- A runner lock plus the shared Todo mutation lock.

Write JSON atomically through a temporary file and rename.

## Classification stages

1. Build a read-only snapshot of active task texts and categories.
2. Normalize whitespace and group exact duplicate titles while preserving task IDs and old category IDs.
3. Split the input into explicitly counted batches.
4. Review meaning and intended action, not isolated keywords.
5. Independently review every proposed category change into approve / ask user / reject.
6. Automatically apply only approved changes through the Todo synchronization invariant.
7. Append uncertain items to `pending-review.json` and rejected items to `rejected.json`.
8. Continue from the manifest without replaying verified batches.

## Human review

Compute unresolved items as exact `pending - decisions`. Do not destructively remove entries while a runner can append.

- Present small numbered groups with the current category and explicit choices.
- Accept terse replies and exact category names.
- Apply each answered group, verify it, then append the decision.
- Manual and automated writes share the same mutation lock.

## Window policy

- Existing window: background Accessibility refresh; verify foreground focus is unchanged.
- Closed window: never reopen automatically.
- A remote write already verified by task ID must not be replayed because the local cache lagged. Retry only local convergence or the missing task ID.

## Failure handling

- Preserve valid sibling batch outputs.
- Retry only the failed counted batch.
- Reduce concurrency after repeated concurrent timeouts.
- Treat deterministic schema failures as blocked, not as a reason for blind restart.
- Resume an interrupted run from the manifest and exact remote/local verification state.

## Completion reconciliation

Before claiming completion, deterministically verify:

- completed batch count equals total batch count;
- raw pending count equals decisions plus unresolved;
- unresolved is zero after the final user group;
- every confirmed mutation was read back remotely by task ID;
- local and remote versions converge;
- local `status <> 'sync'` count is zero;
- the summary records applied/no-change totals and the final version.
