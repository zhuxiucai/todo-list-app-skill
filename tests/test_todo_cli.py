import importlib.util
import json
import plistlib
import tempfile
import unittest
from pathlib import Path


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


if __name__ == "__main__":
    unittest.main()
