import os
import tempfile
import unittest
from pathlib import Path

from app.tools.base import ToolError, resolve_in_workspace


class ResolveInWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "src").mkdir(parents=True)
        (self.root / "src" / "a.py").write_text("x")
        (self.root / ".git").mkdir()
        self.outside = Path(self.tmp.name) / "secret.txt"
        self.outside.write_text("secret")

    def tearDown(self):
        self.tmp.cleanup()

    def code(self, rel, **kw):
        with self.assertRaises(ToolError) as cm:
            resolve_in_workspace(self.root, rel, **kw)
        return cm.exception.code

    def test_valid_path(self):
        self.assertEqual(resolve_in_workspace(self.root, "src/a.py"), (self.root / "src/a.py").resolve())

    def test_traversal_rejected(self):
        self.assertEqual(self.code("../secret.txt"), "path_not_allowed")
        self.assertEqual(self.code("src/../../secret.txt"), "path_not_allowed")

    def test_absolute_rejected(self):
        self.assertEqual(self.code(str(self.outside)), "path_not_allowed")

    def test_nul_byte_rejected(self):
        self.assertEqual(self.code("src/a.py\x00.txt"), "invalid_path")

    def test_symlink_escape_rejected(self):
        os.symlink(self.outside, self.root / "link.txt")
        os.symlink(self.tmp.name, self.root / "dirlink")
        self.assertEqual(self.code("link.txt"), "path_escape")
        self.assertEqual(self.code("dirlink/secret.txt"), "path_escape")

    def test_git_dir_blocked_unless_allowed(self):
        self.assertEqual(self.code(".git/config"), "path_not_allowed")
        self.assertTrue(resolve_in_workspace(self.root, ".git", allow_git=True).exists())


if __name__ == "__main__":
    unittest.main()
