import importlib.util
import json
import plistlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).parents[1] / "scripts" / "todo_cli.py"
SPEC = importlib.util.spec_from_file_location("todo_cli", SCRIPT)
todo_cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(todo_cli)


class TodoCliTests(unittest.TestCase):
    def setUp(self):
        self.original_state = todo_cli.BACKUP_STATE
        self.original_info = todo_cli.APP_INFO
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self):
        todo_cli.BACKUP_STATE = self.original_state
        todo_cli.APP_INFO = self.original_info
        self.tempdir.cleanup()

    def write_state(self):
        state = {
            "backup": {
                "user": json.dumps(
                    {
                        "userId": 123,
                        "token": "secret-test-token",
                        "userPassword": "must-not-be-returned",
                        "phoneNumber": "must-not-be-returned",
                    }
                ),
                "categoryState": {
                    "list": [
                        {"categoryId": 7, "categoryName": "Work", "delete": False},
                        {"categoryId": 8, "categoryName": "Deleted", "delete": True},
                        {"categoryId": 9, "categoryName": "", "delete": False},
                    ]
                },
            }
        }
        path = self.root / "critical-state-backup.json"
        path.write_text(json.dumps(state), encoding="utf-8")
        todo_cli.BACKUP_STATE = path

    def test_auth_returns_only_required_fields(self):
        self.write_state()
        self.assertEqual(
            todo_cli.load_auth(),
            {"userId": 123, "token": "secret-test-token"},
        )

    def test_categories_are_dynamic_and_deleted_entries_are_ignored(self):
        self.write_state()
        self.assertEqual(todo_cli.load_categories(), {"未分类": 0, "Work": 7})

    def test_version_code_comes_from_installed_app_version(self):
        info = self.root / "Info.plist"
        with info.open("wb") as handle:
            plistlib.dump({"CFBundleShortVersionString": "3.14.2"}, handle)
        todo_cli.APP_INFO = info
        self.assertEqual(todo_cli.app_version_code(), 31402)

    def test_help_does_not_require_app_state(self):
        parser = todo_cli.build_parser()
        self.assertIn("categories", parser.format_help())
        self.assertIn("add", parser.format_help())

    def test_closed_window_automatically_allows_cloud_only(self):
        with (
            mock.patch.object(todo_cli, "app_sync", return_value={"ok": False, "reason": "window_unavailable"}),
            mock.patch.object(todo_cli, "local_state", return_value=(10, 0)),
            mock.patch.object(todo_cli, "remote_version", return_value=12),
        ):
            _, state = todo_cli.preflight({}, auto_cloud=True)
        self.assertEqual(state["verificationMode"], "cloud-only")

    def test_closed_window_rejects_unsynced_local_rows(self):
        with (
            mock.patch.object(todo_cli, "app_sync", return_value={"ok": False, "reason": "window_unavailable"}),
            mock.patch.object(todo_cli, "local_state", return_value=(10, 1)),
            mock.patch.object(todo_cli, "remote_version", return_value=12),
            self.assertRaisesRegex(RuntimeError, "unsynced rows=1"),
        ):
            todo_cli.preflight({}, auto_cloud=True)

    def test_auto_cloud_does_not_hide_refresh_breakage(self):
        with (
            mock.patch.object(todo_cli, "app_sync", return_value={"ok": False, "reason": "refresh_not_found"}),
            mock.patch.object(todo_cli, "local_state", return_value=(12, 0)),
            mock.patch.object(todo_cli, "remote_version", return_value=12),
            self.assertRaisesRegex(RuntimeError, "refresh_not_found"),
        ):
            todo_cli.preflight({}, auto_cloud=True)

    def test_stale_local_payload_merges_latest_cloud_fields(self):
        payload = {"taskId": "tid-1", "taskContent": "old", "complete": False}
        cloud = {"taskId": "tid-1", "taskContent": "new", "complete": True}
        with mock.patch.object(todo_cli, "fetch_cloud_delta", return_value=[cloud]):
            merged = todo_cli.merge_cloud([payload], {}, 10, 12)
        self.assertEqual(merged[0]["taskContent"], "new")
        self.assertTrue(merged[0]["complete"])

    def test_db_connect_falls_back_to_immutable_without_wal(self):
        database = self.root / "todos.db"
        database.touch()
        first = mock.Mock()
        first.execute.side_effect = sqlite3.OperationalError("unable to open database file")
        second = mock.Mock()
        second.execute.return_value.fetchone.return_value = (1,)
        with (
            mock.patch.object(todo_cli, "DB", database),
            mock.patch.object(todo_cli.sqlite3, "connect", side_effect=[first, second]) as connect,
        ):
            result = todo_cli.db_connect()
        self.assertIs(result, second)
        first.close.assert_called_once()
        self.assertIn("immutable=1", connect.call_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
