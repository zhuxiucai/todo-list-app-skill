#!/usr/bin/env python3
"""Apply already-reviewed Todo category changes in safe chunks."""

import argparse
import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

from todo_cli import (
    COLS,
    DB,
    KEYMAP,
    db_connect,
    emit,
    finalize,
    merge_cloud,
    mutation_context,
    load_categories,
    push_verify,
    remote_version,
    row_to_payload,
)


def normalize(text):
    text = re.sub(r"\s+", " ", (text or "").strip())
    return re.sub(r"\s*副本\s*$", "", text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--changes", required=True)
    parser.add_argument("--cloud-only", action="store_true")
    args = parser.parse_args()

    requested = json.loads(Path(args.changes).read_text(encoding="utf-8"))
    if not requested:
        emit({"verified": True, "requestedUnique": 0, "changedRows": 0})

    category_ids = load_categories()
    by_text = {}
    for item in requested:
        text = normalize(item["text"])
        new_name = item["new_category"]
        if new_name not in category_ids or new_name == "未分类":
            raise RuntimeError(f"invalid category for {text}")
        old_name = item.get("current_category", "未分类")
        if "current_category_id" in item:
            old_id = int(item["current_category_id"])
        elif old_name in category_ids:
            old_id = category_ids[old_name]
        else:
            raise RuntimeError(f"unknown old category for {text}; provide current_category_id")
        by_text[text] = {"old": old_id, "new": category_ids[new_name], "newName": new_name}

    ctx_args = SimpleNamespace(cloud_only=args.cloud_only)
    lock, common, sync_before, state, snapshot = mutation_context(ctx_args, "bulk-category")

    con = db_connect()
    rows = con.execute(f"SELECT {','.join(COLS)} FROM todos WHERE deleted=0").fetchall()
    con.close()
    payloads = merge_cloud(
        [row_to_payload(row) for row in rows],
        common,
        state["localVersion"],
        state["remoteVersion"],
    )

    tasks = []
    expected_local = {}
    matched_texts = set()
    eligible_texts = set()
    now = int(time.time() * 1000)
    for index, payload in enumerate(payloads):
        text = normalize(payload.get("taskContent"))
        if text not in by_text or bool(payload.get("delete")):
            continue
        matched_texts.add(text)
        spec = by_text[text]
        old_id = int(payload.get("standbyInt1") or 0)
        if old_id == spec["new"]:
            eligible_texts.add(text)
            continue
        if old_id != spec["old"]:
            continue
        eligible_texts.add(text)
        payload["standbyInt1"] = spec["new"]
        payload["updateTime"] = now + index
        payload["status"] = "update"
        tasks.append(payload)
        expected_local[str(payload["taskId"])] = {"standby_int1": spec["new"]}

    missing = set(by_text) - matched_texts
    if missing:
        raise RuntimeError(f"missing task texts: {sorted(missing)}")
    ineligible = set(by_text) - eligible_texts
    if ineligible:
        raise RuntimeError(f"no rows match reviewed old category: {sorted(ineligible)}")
    if not tasks:
        emit({
            "verified": True,
            "requestedUnique": len(by_text),
            "changedRows": 0,
            "alreadyApplied": len(by_text),
            "snapshot": snapshot,
        })

    previous = state["remoteVersion"]
    found_all = {}
    for offset in range(0, len(tasks), 20):
        chunk = tasks[offset:offset + 20]
        expected_api = {
            str(item["taskId"]): {"standbyInt1": int(item["standbyInt1"])}
            for item in chunk
        }
        found = push_verify(common, chunk, previous, expected_api)
        found_all.update(found)
        previous = max(int(item["version"]) for item in found.values())

    result = finalize(common, sync_before, snapshot, found_all, expected_local)
    result.update({
        "operation": "bulk-category",
        "requestedUnique": len(by_text),
        "changedRows": len(tasks),
        "taskIds": list(expected_local),
    })
    emit(result, 0 if result["localVerified"] or args.cloud_only else 4)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        emit({"verified": False, "error": f"{type(exc).__name__}: {exc}"}, 1)
