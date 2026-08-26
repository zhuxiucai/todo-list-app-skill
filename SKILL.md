---
name: todo-list-app
description: "Operate the Todo清单 macOS app safely: sync, read, search, add, edit, reschedule, complete, delete, and bulk-recategorize tasks. Use only when the user explicitly wants to work with Todo清单 on macOS."
license: MIT
compatibility: macOS with Todo清单 desktop app 3.14.x, Python 3, and Accessibility permission for background refresh. Uses an unofficial internal sync interface that may change after app upgrades.
metadata:
  author: zhuxiucai
  version: "1.0.1"
  repository: "https://github.com/zhuxiucai/todo-list-app-skill"
  canonical: "https://raw.githubusercontent.com/zhuxiucai/todo-list-app-skill/main/SKILL.md"
---

# Todo清单 for macOS

Operate the macOS/phone-synchronized **Todo清单** app with strict sync and verification rules.

This is an independent community Skill. It is not affiliated with or endorsed by Todo清单 or Eve Studio. The write interface is unofficial; revalidate after app upgrades.

## When to use

Use when the user explicitly asks to view, search, sync, add, edit, reschedule, categorize, complete, restore, delete, or bulk-review Todo清单 tasks on macOS.

Do not use for Apple Reminders, Things, Todoist, Microsoft To Do, or generic task planning.

## Safety rules

1. **Sync → operate → sync → exact readback.** An HTTP response or version increment alone is not completion.
2. The local SQLite database is strictly read-only. Never run SQL `INSERT`, `UPDATE`, or `DELETE`.
3. Reuse the app's existing authenticated state only in memory. Never print, copy, upload, or persist credentials.
4. Refresh the existing app window through background Accessibility. Do not steal focus.
5. Never reopen a closed Todo清单 window automatically. Normal writes stop unless the user explicitly accepts `--cloud-only` and deferred local verification.
6. Select existing tasks by immutable `taskId` whenever possible. Text selectors must be unique unless `--all-matches` is deliberate.
7. Before the first write after an app upgrade, use a disposable canary task and verify it on another device.

## CLI setup

From the installed Skill directory:

```bash
TODO_SKILL="${TODO_SKILL:-$HOME/.agents/skills/todo-list-app}"
TODO_CLI="$TODO_SKILL/scripts/todo_cli.py"
```

If your agent installs Skills elsewhere, replace `TODO_SKILL` with the actual directory.

The CLI uses only Python's standard library. It emits JSON and never emits credentials.

## Sync and status

```bash
python3 "$TODO_CLI" status --refresh
python3 "$TODO_CLI" sync --timeout 25
```

Success requires:

```text
localVersion == remoteVersion
unsyncedRows == 0
verified == true
```

## Read and search

```bash
python3 "$TODO_CLI" read --query '关键词' --limit 50
python3 "$TODO_CLI" read --query '关键词' --include-completed --include-deleted
```

Reads use the local SQLite cache in read-only mode. Refresh first when current cloud state matters.

## Discover categories

Categories are loaded dynamically from the current Todo清单 account. Never hardcode another user's category IDs.

```bash
python3 "$TODO_CLI" categories
```

## Add a task

Interpret natural language first, then pass explicit values:

```bash
python3 "$TODO_CLI" add \
  --content '明天预约体检' \
  --category '健康' \
  --date 2026-08-27 \
  --remind-at '2026-08-27T09:00:00+08:00'
```

Rules:

- No temporal phrase: follow Todo清单 quick-add behavior and use today.
- Date without time: set local midnight and no reminder.
- Date plus time: set the date and reminder.
- Use `--no-date` only when the user clearly wants no date.
- Resolve relative dates from the live system date and timezone.
- Ask before interpreting genuinely ambiguous phrases such as “周末” or “过几天”.
- Choose only an existing category returned by `categories`; otherwise leave it uncategorized or ask.

## Modify, reschedule, complete, and delete

```bash
python3 "$TODO_CLI" update --task-id TASK_ID --content '新内容' --category '学习'
python3 "$TODO_CLI" reschedule --task-id TASK_ID --date 2026-08-28 \
  --remind-at '2026-08-28T10:00:00+08:00'
python3 "$TODO_CLI" reschedule --task-id TASK_ID --no-date --remind-at none
python3 "$TODO_CLI" complete --task-id TASK_ID
python3 "$TODO_CLI" uncomplete --task-id TASK_ID
python3 "$TODO_CLI" delete --task-id TASK_ID
```

Delete performs the app's normal soft delete and verifies the exact task remotely and locally.

## Bulk category updates

Only apply already-reviewed category decisions:

```bash
python3 "$TODO_SKILL/scripts/bulk_category.py" --changes /absolute/path/changes.json
```

Input:

```json
[
  {"text": "任务标题", "current_category": "未分类", "new_category": "家务"},
  {"text": "旧任务", "current_category_id": 12345, "new_category": "学习"}
]
```

The writer snapshots SQLite, checks the reviewed old category, pushes at most 20 rows per chunk, verifies each task ID remotely, refreshes in the background, and verifies local convergence.

## Window policy

- Existing window: background Accessibility refresh; verify the foreground app is unchanged.
- Closed window: keep read-only operations available; refuse normal writes.
- Changed or unsupported UI: inspect fresh Accessibility state before retrying. Do not retain absolute coordinates as the only selector.
- Login, password, permission, payment, or CAPTCHA dialogs: stop and ask the user.

## Verification checklist

- [ ] Pre-sync converged with zero unsynced rows.
- [ ] A SQLite snapshot exists for the contiguous write.
- [ ] Every target task ID was read back from the remote delta.
- [ ] Post-sync local and remote versions match.
- [ ] Every expected local field matches with `status='sync'`.
- [ ] Foreground focus was preserved.
- [ ] No credential or private state appeared in output.

See `references/integration-protocol.md` for the verified field contract and `references/bulk-workflow.md` for human-reviewed batch work.
