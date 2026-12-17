import os
import tempfile
import unittest
from pathlib import Path

from app.tools.base import ToolError
from app.tools.file_system import apply_edits, create_file, delete_file, edit_file, is_protected
from app.tools.git_tools import (commit_changes, create_branch, current_branch, get_git_diff, inspect_commit,
                                 push_branch, stage_changes)
from app.tools.repository import clone_repository
from tests.helpers import git, make_python_repo, write


class FileToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_python_repo(Path(self.tmp.name) / "repo")

    def tearDown(self):
        self.tmp.cleanup()

    def code(self, fn, *a):
        with self.assertRaises(ToolError) as cm:
            fn(self.root, *a)
        return cm.exception.code

    def test_create_edit_delete(self):
        create_file(self.root, "app/new.py", "x = 1\n")
        self.assertEqual((self.root / "app/new.py").read_text(), "x = 1\n")
        edit_file(self.root, "app/new.py", "x = 1", "x = 2")
        self.assertEqual((self.root / "app/new.py").read_text(), "x = 2\n")
        delete_file(self.root, "app/new.py")
        self.assertFalse((self.root / "app/new.py").exists())

    def test_edit_requires_exactly_one_match(self):
        write(self.root, "dup.py", "a\na\n")
        self.assertEqual(self.code(edit_file, "dup.py", "a", "b"), "edit_mismatch")
        self.assertEqual(self.code(edit_file, "dup.py", "zzz", "b"), "edit_mismatch")
        self.assertEqual(self.code(edit_file, "dup.py", "", "b"), "invalid_edit")

    def test_create_does_not_overwrite_and_missing_edit(self):
        self.assertEqual(self.code(create_file, "app/api.py", "x"), "already_exists")
        self.assertEqual(self.code(edit_file, "nope.py", "a", "b"), "not_found")
        self.assertEqual(self.code(delete_file, "nope.py"), "not_found")

    def test_path_safety(self):
        for p, code in [("../x.py", "path_not_allowed"), ("/etc/x", "path_not_allowed"), (".git/config", "protected_path" if False else "path_not_allowed")]:
            with self.subTest(p=p):
                self.assertEqual(self.code(create_file, p, "x"), code)
        os.symlink("/etc/hostname", self.root / "link.py")
        self.assertEqual(self.code(edit_file, "link.py", "a", "b"), "path_not_allowed")

    def test_protected_paths(self):
        for p in [".github/workflows/ci.yml", ".env", ".env.local", "deploy/server.pem", "id_rsa"]:
            self.assertTrue(is_protected(p), p)
            self.assertEqual(self.code(create_file, p, "x"), "protected_path")
        self.assertFalse(is_protected("app/validators.py"))

    def test_content_limits(self):
        self.assertEqual(self.code(create_file, "big.txt", "x" * 300_000), "file_too_large")
        self.assertEqual(self.code(create_file, "bin.txt", "a\x00b"), "invalid_content")

    def test_apply_edits_is_atomic(self):
        before = (self.root / "app/validators.py").read_text()
        edits = [{"op": "edit", "path": "app/validators.py", "old_str": "return", "new_str": "return not not"},
                 {"op": "create", "path": "app/added.py", "content": "y = 1\n"},
                 {"op": "edit", "path": "app/billing.py", "old_str": "NOT PRESENT", "new_str": "z"}]
        with self.assertRaises(ToolError):
            apply_edits(self.root, edits)
        self.assertEqual((self.root / "app/validators.py").read_text(), before)   # rolled back
        self.assertFalse((self.root / "app/added.py").exists())
        res = apply_edits(self.root, edits[:2])
        self.assertEqual([r["op"] for r in res], ["edit", "create"])


class GitToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = make_python_repo(Path(self.tmp.name) / "src")
        git(self.src, "config", "receive.denyCurrentBranch", "ignore")
        self.ws = Path(clone_repository(str(self.src), Path(self.tmp.name) / "w", "r1", allow_local=True)["path"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_diff_includes_modified_new_and_deleted(self):
        write(self.ws, "app/validators.py", "def validate_email(email):\n    return bool(email) and '@' in email\n")
        write(self.ws, "tests/test_new.py", "def test_x():\n    pass\n")
        (self.ws / "app/billing.py").unlink()
        d = get_git_diff(self.ws)
        status = {f["path"]: f["status"] for f in d["files"]}
        self.assertEqual(status, {"app/validators.py": "modified", "tests/test_new.py": "added", "app/billing.py": "deleted"})
        self.assertIn("+    return bool(email)", d["diff"])
        self.assertIn("test_new.py", d["diff"])
        self.assertGreater(d["changed_lines"], 3)
        self.assertEqual(get_git_diff(self.ws)["files"], d["files"])   # idempotent

    def test_clean_tree_has_empty_diff(self):
        d = get_git_diff(self.ws)
        self.assertEqual((d["files"], d["diff"]), ([], ""))

    def test_branch_rules(self):
        for bad in ["main", "master", "devpilot/main", "feature/x", "devpilot/../x", "devpilot/x.lock", "devpilot/", "-x", ""]:
            with self.subTest(bad=bad), self.assertRaises(ToolError):
                create_branch(self.ws, bad)
        create_branch(self.ws, "devpilot/issue-7-abc")
        self.assertEqual(current_branch(self.ws), "devpilot/issue-7-abc")
        reused = create_branch(self.ws, "devpilot/issue-7-abc")
        self.assertEqual(reused, {"branch": "devpilot/issue-7-abc", "created": False})

    def test_stage_commit_inspect_push_to_non_default_branch(self):
        create_branch(self.ws, "devpilot/fix-1")
        write(self.ws, "app/billing.py", "def total(prices):\n    return sum(prices) or 0\n")
        write(self.ws, "app/extra.py", "z = 1\n")
        stage_changes(self.ws, ["app/billing.py"])          # only the staged path is committed
        sha = commit_changes(self.ws, "fix: billing")["sha"]
        info = inspect_commit(self.ws)
        self.assertEqual((info["sha"], info["files"]), (sha, ["app/billing.py"]))
        push_branch(self.ws, "devpilot/fix-1")
        self.assertEqual(git(self.src, "rev-parse", "devpilot/fix-1"), sha)
        self.assertNotEqual(git(self.src, "rev-parse", "main"), sha)     # default branch untouched

    def test_commit_without_staged_changes_and_push_to_protected_refused(self):
        with self.assertRaises(ToolError) as cm:
            commit_changes(self.ws, "empty")
        self.assertEqual(cm.exception.code, "nothing_to_commit")
        for b in ["main", "master"]:
            with self.assertRaises(ToolError) as cm:
                push_branch(self.ws, b)
            self.assertEqual(cm.exception.code, "invalid_branch")

    def test_stage_rejects_escape(self):
        with self.assertRaises(ToolError):
            stage_changes(self.ws, ["../outside"])
        with self.assertRaises(ToolError):
            stage_changes(self.ws, [])


if __name__ == "__main__":
    unittest.main()
