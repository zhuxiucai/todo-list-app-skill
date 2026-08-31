---
name: todo-list-app
description: "Use when operating Todo清单 on macOS."
version: 1.1.0
author: zhuxiucai
license: MIT
platforms: [macos]
compatibility: macOS with Todo清单 desktop app 3.14.x, Python 3, and Accessibility permission for background refresh. Uses an unofficial internal sync interface that may change after app upgrades.
metadata:
  repository: https://github.com/zhuxiucai/todo-list-app-skill
  canonical: https://raw.githubusercontent.com/zhuxiucai/todo-list-app-skill/main/SKILL.md
  hermes:
    tags: [todo, macos, electron, synchronization, task-management, human-review]
    related_skills: [desktop-app-integration, durable-batch-workflows, computer-use]
---

# Todo清单 App

Use this Skill for the user's macOS/phone-synchronized **Todo清单** app: refresh/sync, fast read/search, natural-language add, edit/reschedule, complete/uncomplete, delete, category changes, and long human-reviewed bulk cleanup.

Verified against Todo清单 macOS 3.14.0 (`com.eve.todolist`). Its internal HTTPS interface is unofficial; revalidate after app upgrades.

## When to Use

Load this Skill whenever the user asks to view, search, sync, add, edit, reschedule, categorize, complete, restore, delete, or bulk-review Todo清单 tasks, or when operating the Todo清单 window in the background.

## Hard rules

1. **Sync → operate → sync → exact readback.** A successful click, HTTP response, or version increment alone is not completion.
2. SQLite at `~/Library/Application Support/todo-list/todos.db` is **read-only**. Never run SQL `INSERT`, `UPDATE`, or `DELETE`.
3. Mutations use the app's existing authenticated state transiently. Never print or copy its token.
4. Use background Accessibility refresh; never activate Todo清单 or steal focus merely to sync.
5. If the Todo window is closed, do not reopen it automatically. Single-task writes automatically use exact cloud verification when there are no unsynced local rows; local convergence is deferred until the app next opens. Bulk writes still require explicit `--cloud-only`.
6. Select existing tasks by immutable `taskId` whenever possible. Exact text is allowed only when it resolves uniquely; otherwise show IDs and ask or use `--all-matches` deliberately.
7. Writes from daily operations and batch workflows share `~/Library/Application Support/TodoListAgentSkill/mutation.lock` unless `TODO_LIST_SKILL_STATE_DIR` explicitly overrides the shared state directory.

## CLI

```bash
TODO_SKILL="$HOME/.hermes/skills/productivity/todo-list-app"
TODO_CLI="$TODO_SKILL/scripts/todo_cli.py"
```

See `references/integration-protocol.md` for the verified field and synchronization contract. The CLI always emits JSON and never prints credentials.

### 0. Sync data

```bash
python3 "$TODO_CLI" status --refresh
python3 "$TODO_CLI" sync --timeout 25
```

With an open window, success requires `localVersion == remoteVersion`, `unsyncedRows == 0`, and `verified=true`. With a closed window, a single-task mutation may instead succeed with `verificationMode="cloud-only"`, exact cloud readback, and deferred local convergence.

### 1. Read/search

```bash
python3 "$TODO_CLI" read --query '关键词' --limit 50
python3 "$TODO_CLI" read --query '关键词' --include-completed --include-deleted
```

Reads come from SQLite in read-only mode. Refresh first when current cloud state matters.

### 2. Add with automatic time/category interpretation

The agent interprets the user's natural language first, then passes explicit values:

```bash
python3 "$TODO_CLI" add \
  --content '明天给爸爸挂号' \
  --category 运动健康 \
  --date 2026-08-26 \
  --remind-at '2026-08-26T09:00:00+08:00'
```

- No temporal phrase: follow Todo清单 quick-add convention and use today.
- Date without a time: set `todoTime` to local midnight and no reminder.
- Date plus time: set the date and `reminderTime`.
- Use `--no-date` only when the user clearly wants no date.
- Resolve relative dates with the live macOS date/time, not model memory.
- If phrases such as “周末” or “过几天” have multiple reasonable meanings, ask rather than guess.

Choose category from the user's stable boundaries:

- 学习: understand, research, compare, evaluate.
- 搞机: install, configure, repair, upgrade, migrate software/devices.
- 财: investing, banking, cards, points, reimbursements, financial benefits.
- 家事: household items/appliances, pets, parcels, organizing, carrying, errands.
- 运动健康: exercise, medical care, appointments, dental, checkups, counseling.
- 休闲: travel, hotels, food/drink, entertainment, loose life plans.
- 创业: RCI, content/product production, knowledge-production systems, work AI workflows.
- Explicit media consumption: 书 / 电影 / 音乐 / 游戏.
- Ambiguous short titles stay 未分类 or go to user review; do not classify by keyword alone.

Use the task's **intended action and practical goal**, not isolated keywords:

- A bare “X 是什么 / 了解 X” is 学习 even when X is financial or technical; use 财 only for actual investing, payment, banking, benefits, or money management.
- Household/family intent overrides a technical object: organizing family disks/files, sharing something with a partner, buying groceries or household goods, and operating household appliances are 家事. Use 搞机 only when installation, configuration, migration, repair, or technical maintenance is the main action.
- An app tied to explicit media use follows the media category (for example, a book-excerpt app → 书), unless the task is specifically to install, configure, or repair the app.
- Career, product, content, or work-direction exploration may be 创业 when it serves the user's own output/business system; use 学习 when the task is only to understand or compare.
- When a short title supports several plausible goals, leave it 未分类 or ask. Do not infer from a proper noun alone.

### 3. Modify/reschedule/reorder

```bash
python3 "$TODO_CLI" update --task-id TASK_ID --content '新内容' --category 学习
python3 "$TODO_CLI" reschedule --task-id TASK_ID --date 2026-08-28 \
  --remind-at '2026-08-28T10:00:00+08:00'
python3 "$TODO_CLI" reschedule --task-id TASK_ID --no-date --remind-at none
python3 "$TODO_CLI" update --task-id TASK_ID --sort 1200
```

Supported fields: content, description, category, date, reminder, and `taskSort`.

### 4. Delete

```bash
python3 "$TODO_CLI" delete --task-id TASK_ID
```

This performs the app's normal soft delete (`delete=true`) and verifies the exact task in cloud and local cache.

### 5. Complete/uncomplete

```bash
python3 "$TODO_CLI" complete --task-id TASK_ID
python3 "$TODO_CLI" uncomplete --task-id TASK_ID
```

## Bulk category writes

For already reviewed category changes:

```bash
python3 "$TODO_SKILL/scripts/bulk_category.py" --changes /absolute/path/changes.json
```

Input:

```json
[
  {"text":"任务标题","current_category":"未分类","new_category":"家事"},
  {"text":"旧分类任务","current_category":"旧分类","current_category_id":734467,"new_category":"搞机"}
]
```

The writer snapshots SQLite, changes only rows still matching the reviewed old category, pushes at most 20 rows per API chunk, verifies every task ID remotely, refreshes in the background, and verifies local convergence. Duplicate titles may update multiple matching rows; declared row totals must reflect that.

## Long tasks and human review

For long counted work, load `durable-batch-workflows`; it owns manifests, status files, retries, watchdogs, heartbeats, independent review, and resume semantics. This Skill owns only Todo-specific inputs, category boundaries, mutation commands, window policy, and exact cloud/local verification.

Todo-specific bulk classification rules live in `references/bulk-workflow.md`, including 60-item semantic batches, three concurrent reviewers, 20-item user review tables, explicit category-name replies, and final reconciliation.

## App foreground/background window management

- Existing window: press the left blank header refresh button through AX and verify foreground app is unchanged.
- Closed window: never reopen automatically. Single-task add/update/reschedule/complete/uncomplete/delete automatically use cloud-only verification when local unsynced rows are zero. Existing tasks must still resolve uniquely from the local cache, then their payload is merged with cloud changes since the local version. Bulk writes require explicit `--cloud-only`.
- Unsupported or changed UI: use `computer-use` background-first; capture fresh AX state, then follow its verify/escalate ladder. Do not retain absolute coordinates as the only selector.
- Login, password, permission, or payment dialogs: stop and ask the user.

## Verification checklist

- [ ] Open-window mode: pre-sync converged. Closed-window mode: zero unsynced local rows and local version is not ahead of cloud.
- [ ] SQLite snapshot exists for the contiguous write.
- [ ] Every target task ID was verified in cloud delta.
- [ ] Open-window mode: post-sync local/remote versions match and every expected local field has `status='sync'`.
- [ ] Closed-window mode: exact cloud fields and assigned remote version were read back; local verification is explicitly marked deferred.
- [ ] Foreground app was preserved.
- [ ] No token or private state appeared in logs/output.
- [ ] For a new operation type or app upgrade, use a disposable canary and confirm another device once.

## Related skills

- `desktop-app-integration`: generic interface selection, sync safety, and canary principles.
- `durable-batch-workflows`: manifests, resumes, watchdogs, human queues, and failure handling.
- `computer-use`: background macOS UI control and escalation.
