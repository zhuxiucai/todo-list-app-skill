# Todo清单 integration protocol

## Scope

Verified on Todo清单 macOS 3.14.0 (`com.eve.todolist`). The Electron app uses a local SQLite cache plus a remote versioned synchronization service. Create, update/reschedule, complete, uncomplete, and delete were tested through the app's internal HTTPS protocol and confirmed in the Mac database; core create/update/delete semantics were also confirmed on the user's phone.

This interface is unofficial. Reinspect the installed app after upgrades.

## Locations

- App: `/Applications/Todo清单.app`
- Electron bundle: `/Applications/Todo清单.app/Contents/Resources/app.asar`
- Read-only local cache: `~/Library/Application Support/todo-list/todos.db`
- Existing authenticated state: `~/Library/Application Support/todo-list/critical-state-backup.json`

The bundle exposed `todo-db:call`, Vuex Todo actions, and:

- `/todoList/getCurrentVersion`
- `/todoList/syncGetData`
- `/todoList/syncPushData`

Do not modify `app.asar` or patch the installed app.

## Authentication

Read `userId` and `token` transiently from the app's existing state. Never display, log, or persist the token elsewhere. Requests carry the installed client's `versionCode`, `tdChannelCode=Mac`, `packageName=com.eve.todolist`, and `appName=Todo清单`.

## Request protocol

Mutations POST to `/todoList/syncPushData` as `application/x-www-form-urlencoded`; `tasksJson` contains a JSON array.

Observed fields:

```text
taskId, userId, taskContent, taskDescribe,
complete, delete, createTime, updateTime, syncTime,
todoTime, dayStart, reminderTime, taskSort,
snowAdd, snowAssess,
standbyStr1, standbyStr2, standbyStr3, standbyStr4,
standbyInt1, status, version
```

Semantics:

- Create: new `taskId`, `status="add"`, `version=0`, `complete=false`, `delete=false`.
- Update/reschedule/complete/category: preserve the task, change explicit fields, set new `updateTime`, `status="update"`.
- Delete: `delete=true`, `status="delete"`, new `updateTime`; the app also uses transient `deleting=true`.
- Success assigns a monotonically increasing server version and returns the task in later offset data.
- Preserve immutable task IDs on every non-create mutation.

Generated IDs use `tid_<userId><random6>_<milliseconds>`.

## Synchronization

Before every write, snapshot SQLite and choose one mode:

- **Open-window mode:** background-press refresh without changing the foreground app; require local and remote versions to match and zero rows with `status <> 'sync'`.
- **Closed-window mode:** do not launch the app. Single-task mutations automatically proceed only when local unsynced rows are zero and the local version is not ahead of cloud. Existing tasks must resolve uniquely from the local cache, then merge any cloud delta since the local version before mutation. Bulk writes require explicit `--cloud-only`.

Write in chunks of at most 20. After each chunk, fetch delta from the previous version and verify every target ID and expected field.

After writing:

- In open-window mode, background-refresh again, wait for local/remote convergence, verify each target in SQLite with `status='sync'`, and require zero unsynchronized rows globally.
- In closed-window mode, fetch the cloud delta from the pre-write remote version and verify every target ID and expected field. Return success with `verificationMode="cloud-only"` and `localSyncDeferred=true`; the next open-window operation performs normal convergence.

If remote verification succeeded but one local row lags, retry only local convergence or the missing target. Never replay the whole remote batch.

## Background refresh

Do not use `activate` plus `Command+S`. Through JXA/System Events, locate the existing Todo window, walk its AX tree, identify the two blank header buttons relative to the window, press the leftmost refresh control, and compare the frontmost process before and after.

If the window is closed, never reopen it automatically. Single-task writes use the closed-window cloud path above. UI failures other than `window_unavailable` still stop by default because they may indicate an app or Accessibility change; `--cloud-only` remains an explicit override. Bulk writes never enter cloud-only mode automatically.

## Local database policy

SQLite supports search, statistics, snapshots, and post-write verification only. It remains read-only for agent operations.

Todo清单 uses WAL. When the process is fully stopped and the WAL sidecar is absent, a normal `mode=ro` connection may fail because SQLite cannot create shared-memory state. The CLI then falls back to `mode=ro&immutable=1`; it never uses immutable mode while a WAL file exists, because that could ignore uncheckpointed changes.

## Categories

Category IDs are account-specific. Load active categories dynamically from `backup.categoryState.list` in the app's current local state. Never publish or reuse one user's category IDs as defaults for another user. Retired IDs can remain on historical tasks.
