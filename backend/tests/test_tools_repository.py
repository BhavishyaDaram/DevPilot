import os
import tempfile
import unittest
from pathlib import Path

from app.tools.base import ToolError
from app.tools.repository import (
    clone_repository, detect_project_type, inspect_repository, list_files,
    parse_github_url, read_file, search_code,
)
from tests.helpers import git, make_python_repo, write


class CloneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.src = make_python_repo(self.base / "src_repo")
        self.ws = self.base / "workspaces"

    def tearDown(self):
        self.tmp.cleanup()

    def err(self, *a, **kw):
        with self.assertRaises(ToolError) as cm:
            clone_repository(*a, **kw)
        return cm.exception

    def test_local_clone_ok_and_token_not_persisted(self):
        res = clone_repository(str(self.src), self.ws, "run-1", allow_local=True, token="ghp_SECRETTOKEN")
        self.assertEqual(res["head_commit"], git(self.src, "rev-parse", "HEAD"))
        self.assertEqual(res["default_branch"], "main")
        self.assertTrue((Path(res["path"]) / "app" / "validators.py").is_file())
        self.assertNotIn("SECRETTOKEN", (Path(res["path"]) / ".git" / "config").read_text())

    def test_local_path_rejected_by_default(self):
        self.assertEqual(self.err(str(self.src), self.ws, "r1").code, "invalid_url")

    def test_dangerous_urls_rejected(self):
        for url in ["file:///etc", "ext::sh -c id", "-oProxyCommand=x", "http://github.com/a/b",
                    "https://evil.com/a/b", "https://github.com/a/b/../c", ""]:
            with self.subTest(url=url):
                self.assertEqual(self.err(url, self.ws, "r1").code, "invalid_url")

    def test_bad_run_id_rejected(self):
        for rid in ["", "../x", "a/b", "x" * 65]:
            with self.subTest(rid=rid):
                self.assertEqual(self.err(str(self.src), self.ws, rid, allow_local=True).code, "invalid_run_id")

    def test_existing_clone_not_overwritten(self):
        clone_repository(str(self.src), self.ws, "run-2", allow_local=True)
        self.assertEqual(self.err(str(self.src), self.ws, "run-2", allow_local=True).code, "already_exists")

    def test_failed_clone_cleans_up_and_hides_token(self):
        e = self.err("https://github.com/devpilot-nonexistent-owner/no-such-repo", self.ws, "run-3",
                     token="ghp_SECRETTOKEN", timeout=20)
        self.assertNotIn("SECRETTOKEN", e.message)
        self.assertFalse((self.ws / "run-3").exists())

    def test_parse_github_url(self):
        self.assertEqual(parse_github_url("https://github.com/octo/hello.git"), ("octo", "hello"))
        self.assertEqual(parse_github_url("https://github.com/octo/hello/"), ("octo", "hello"))


class FileToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_python_repo(Path(self.tmp.name) / "repo")
        os.symlink(self.tmp.name, self.root / "escape_dir")
        os.symlink(self.root / "README.md", self.root / "readme_link")

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_files_skips_ignored_and_symlinks(self):
        paths = {f["path"] for f in list_files(self.root)["files"]}
        self.assertIn("app/validators.py", paths)
        self.assertFalse(any(p.startswith(("node_modules", ".git/", "escape_dir")) for p in paths))
        self.assertNotIn("readme_link", paths)

    def test_list_files_subdir_and_truncation(self):
        sub = list_files(self.root, "app")
        self.assertTrue(all(f["path"].startswith("app/") for f in sub["files"]))
        r = list_files(self.root, max_files=2)
        self.assertEqual((len(r["files"]), r["truncated"]), (2, True))

    def test_list_files_rejects_escape_and_file(self):
        for sub, code in [("../", "path_not_allowed"), ("escape_dir", "path_escape"), ("README.md", "not_a_directory")]:
            with self.subTest(sub=sub), self.assertRaises(ToolError) as cm:
                list_files(self.root, sub)
            self.assertEqual(cm.exception.code, code)

    def test_read_file_full_and_range(self):
        full = read_file(self.root, "app/api.py")
        self.assertEqual(full["total_lines"], 8)
        part = read_file(self.root, "app/api.py", start_line=6, end_line=7)
        self.assertEqual(part["content"].splitlines()[0], "def create_user(email: str):")
        self.assertEqual(part["end_line"], 7)

    def test_read_file_truncates(self):
        r = read_file(self.root, "app/api.py", max_bytes=10)
        self.assertTrue(r["truncated"])
        self.assertLessEqual(len(r["content"].encode()), 10)

    def test_read_file_errors(self):
        cases = [("assets/logo.png", "binary_file"), ("nope.py", "not_found"), ("app", "not_a_file"),
                 ("../x", "path_not_allowed"), (".git/HEAD", "path_not_allowed"),
                 ("escape_dir/anything", "path_escape")]
        for path, code in cases:
            with self.subTest(path=path), self.assertRaises(ToolError) as cm:
                read_file(self.root, path)
            self.assertEqual(cm.exception.code, code)

    def test_search_literal_case_insensitive_skips_ignored_and_binary(self):
        r = search_code(self.root, "VALIDATE_EMAIL")
        paths = {m["path"] for m in r["matches"]}
        self.assertEqual(paths, {"app/validators.py", "app/api.py", "tests/test_validators.py"})
        self.assertTrue(all(m["line"] >= 1 for m in r["matches"]))

    def test_search_regex_glob_case_sensitive(self):
        r = search_code(self.root, r"def \w+_email", regex=True, glob="*.py")
        self.assertEqual([m["path"] for m in r["matches"]], ["app/validators.py"])
        self.assertEqual(search_code(self.root, "FASTAPI", case_sensitive=True)["matches"], [])

    def test_search_invalid_regex_and_empty_query(self):
        for q, kw, code in [("(", {"regex": True}, "invalid_pattern"), ("", {}, "invalid_query")]:
            with self.subTest(q=q), self.assertRaises(ToolError) as cm:
                search_code(self.root, q, **kw)
            self.assertEqual(cm.exception.code, code)

    def test_search_max_results(self):
        r = search_code(self.root, "email", max_results=2)
        self.assertEqual((len(r["matches"]), r["truncated"]), (2, True))


class DetectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_python_fastapi_pytest(self):
        info = detect_project_type(make_python_repo(self.base / "py"))
        self.assertEqual(info["primary_language"], "python")
        self.assertIn("fastapi", info["frameworks"])
        self.assertEqual(info["test_framework"], "pytest")
        self.assertEqual(info["suggested_test_command"], "python -m pytest")
        self.assertIn("pip", info["package_managers"])
        self.assertEqual(info["test_file_count"], 1)

    def test_python_unittest(self):
        r = self.base / "ut"
        write(r, "calc.py", "def add(a, b):\n    return a + b\n")
        write(r, "test_calc.py", "import unittest\nfrom calc import add\n")
        info = detect_project_type(r)
        self.assertEqual((info["primary_language"], info["test_framework"]), ("python", "unittest"))
        self.assertEqual(info["suggested_test_command"], "python -m unittest discover")

    def test_pyproject_poetry_django(self):
        r = self.base / "poetry"
        write(r, "pyproject.toml", '[tool.poetry]\nname="x"\n[tool.poetry.dependencies]\ndjango="*"\n[tool.pytest.ini_options]\n')
        write(r, "x.py", "")
        info = detect_project_type(r)
        self.assertIn("poetry", info["package_managers"])
        self.assertIn("django", info["frameworks"])
        self.assertEqual(info["test_framework"], "pytest")

    def test_node_jest_react(self):
        r = self.base / "js"
        write(r, "package.json", '{"dependencies":{"react":"1"},"devDependencies":{"jest":"1"},"scripts":{"test":"jest"}}')
        write(r, "yarn.lock", "")
        write(r, "src/App.jsx", "")
        info = detect_project_type(r)
        self.assertEqual(info["primary_language"], "javascript")
        self.assertEqual((info["frameworks"], info["test_framework"]), (["react"], "jest"))
        self.assertEqual((info["package_managers"], info["suggested_test_command"]), (["yarn"], "npm test"))

    def test_unknown_project(self):
        r = self.base / "empty"
        write(r, "notes.txt", "hi")
        info = detect_project_type(r)
        self.assertEqual((info["primary_language"], info["test_framework"]), ("unknown", None))

    def test_malformed_manifests_do_not_crash(self):
        r = self.base / "bad"
        write(r, "package.json", "{not json")
        write(r, "pyproject.toml", "[[[")
        self.assertIn("primary_language", detect_project_type(r))

    def test_inspect_repository(self):
        rep = inspect_repository(make_python_repo(self.base / "py"))
        self.assertEqual(rep["project"]["test_framework"], "pytest")
        self.assertEqual(set(rep["top_level_dirs"]), {"app", "assets", "tests"})
        self.assertIn("README.md", rep["root_files"])
        self.assertFalse(rep["has_ci"] or rep["has_dockerfile"])
        self.assertIn("readme_excerpt_untrusted", rep)
        self.assertGreater(rep["file_count"], 5)


if __name__ == "__main__":
    unittest.main()
