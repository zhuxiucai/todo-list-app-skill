# Todo清单 integration protocol

## Scope

Verified on Todo清单 macOS 3.14.x (`com.eve.todolist`). The Electron app uses a local SQLite cache plus a remote versioned synchronization service. Create, update/reschedule, complete, uncomplete, category changes, and soft delete were tested through the app's internal HTTPS synchronization protocol.

This interface is unofficial. Reinspect and revalidate the installed app after upgrades.

## Local resources

- App: `/Applications/Todo清单.app`
- Electron bundle: `/Applications/Todo清单.app/Contents/Resources/app.asar`
- Read-only cache: `~/Library/Application Support/todo-list/todos.db`
- Existing authenticated state: `~/Library/Application Support/todo-list/critical-state-backup.json`

Do not modify the Electron bundle or patch the installed app.

## Authentication boundary

The CLI reads only `userId` and `token` from the existing app state, keeps them in memory for the current process, and never emits or persists them. It must not read or expose unrelated account fields.

Requests use the installed app's version code and identifiers:

```text
tdChannelCode=Mac
packageName=com.eve.todolist
appName=Todo清单
```

## Request protocol

Mutations POST URL-encoded form data to the app's synchronization endpoint. `tasksJson` contains a JSON array.

Observed task fields:

```text
taskId, userId, taskContent, taskDescribe,
complete, delete, createTime, updateTime, syncTime,
todoTime, dayStart, reminderTime, taskSort,
snowAdd, snowAssess,
standbyStr1, standbyStr2, standbyStr3, standbyStr4,
standbyInt1, status, version
```

Observed semantics:

- Create: new `taskId`, `status="add"`, `version=0`, `complete=false`, `delete=false`.
- Update/reschedule/complete/category: preserve the task ID, change explicit fields, set a new `updateTime`, and use `status="update"`.
- Delete: set `delete=true`, `status="delete"`, and a new `updateTime`; the app also uses transient `deleting=true`.
- Successful writes receive monotonically increasing server versions and appear in later delta reads.
- Never change an existing task ID.

Generated IDs follow the installed client's observed `tid_<userId><random>_<milliseconds>` pattern.

## Synchronization invariant

Before every write:

1. Background-press refresh without changing the foreground app.
2. Read local `meta.todosVersion` and the remote current version.
3. Require equality and zero local rows where `status <> 'sync'`.
4. Back up SQLite through Python's SQLite backup API.

Write in chunks of at most 20. After each chunk, fetch the remote delta from the previous version and verify every target ID and expected field.

After writing:

1. Background-refresh again.
2. Wait for local and remote versions to converge.
3. Verify each target in SQLite with `status='sync'`.
4. Require zero unsynchronized rows globally.

If remote verification succeeded but one local row lags, retry only local convergence or the missing target. Never replay the whole remote batch.

## Background refresh

Do not activate the app merely to refresh. Through Accessibility/JXA, locate the existing Todo清单 window, identify the refresh control, press it in the background, and compare the foreground process before and after.

If the window is closed, never reopen it automatically. Read-only operations remain available; normal writes stop unless the user explicitly accepts cloud-only verification and deferred local convergence.

## Local database policy

SQLite is used only for search, statistics, snapshots, preflight checks, and post-write verification. It remains read-only for all agent operations.

## Categories

Category IDs are account-specific. Load active categories dynamically from `backup.categoryState.list` in the app's current local state. Never publish or reuse one user's category IDs as defaults for another user.
