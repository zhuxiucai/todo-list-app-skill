# Todo清单 Agent Skill

A cross-agent `SKILL.md` package for safely operating the **Todo清单** macOS app.

支持同步、读取、搜索、新建、编辑、改期、完成、恢复、软删除和批量分类；应用打开时验证云端与本地，应用关闭时对单任务写入执行精确云端读回。

> Independent community project. Not affiliated with or endorsed by Todo清单 or Eve Studio. The app's internal sync interface is unofficial and may change after upgrades.

## Canonical source and updates

The only editable source of truth is:

- Repository: https://github.com/zhuxiucai/todo-list-app-skill
- Skill entry: https://raw.githubusercontent.com/zhuxiucai/todo-list-app-skill/main/SKILL.md

Every Agent must retain the repository URL when referencing this Skill. Local installations are disposable runtime caches, not independent copies.

Before using a cached copy, compare its source revision with the current `main` branch. If the remote branch changed, refresh the cache before continuing. A modification is complete only after it has been tested, committed, pushed to GitHub, and read back from the public repository.

## Install

```bash
DO_NOT_TRACK=1 npx skills add zhuxiucai/todo-list-app-skill
```

Or clone the repository and link it into any Agent Skills-compatible client.

## Requirements

- macOS
- Todo清单 desktop app 3.14.x
- Python 3 (standard library only)
- Accessibility permission for background refresh
- An existing signed-in Todo清单 session

## Security model

- The SQLite cache is opened with `mode=ro` and is never mutated directly.
- Authentication is read transiently from Todo清单's existing local state.
- Credentials are never printed, copied, uploaded, or stored elsewhere.
- Writes go through Todo清单's own synchronization service and require exact cloud readback; local readback is additionally required whenever the app window is available.
- No analytics or telemetry are included in this Skill.

## Quick check

```bash
python3 scripts/todo_cli.py --help
python3 scripts/todo_cli.py categories
python3 scripts/todo_cli.py status --refresh
```

Read `SKILL.md` before using write commands.

## Repository layout

```text
SKILL.md
scripts/
  todo_cli.py
  bulk_category.py
references/
  integration-protocol.md
  bulk-workflow.md
tests/
  test_todo_cli.py
```

## License

MIT
