"""Project-level consistency: config vs .env.example, imports vs requirements, compose, scripts, secrets hygiene."""
import ast
import os
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
THIRD_PARTY_TO_REQ = {"fastapi": "fastapi", "pydantic": "pydantic", "pydantic_settings": "pydantic-settings", "google": "google-genai",
                      "psycopg": "psycopg", "langgraph": "langgraph", "langchain_core": "langchain-core", "uvicorn": "uvicorn",
                      "tree_sitter_language_pack": "tree-sitter-language-pack", "tree_sitter_languages": "tree-sitter-language-pack"}


def requirement_names(*files):
    out = set()
    for f in files:
        for line in (BACKEND / f).read_text().splitlines():
            line = line.split("#")[0].strip()
            if line:
                out.add(re.split(r"[\[<>=!~ ]", line)[0].lower())
    return out


def imported_modules(directory: Path):
    mods = {}
    for py in directory.rglob("*.py"):
        tree = ast.parse(py.read_text())
        for n in ast.walk(tree):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name.split(".")[0] for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                names = [n.module.split(".")[0]]
            elif isinstance(n, ast.Call) and getattr(n.func, "id", "") == "__import__" and n.args and isinstance(n.args[0], ast.Constant):
                names = [str(n.args[0].value).split(".")[0]]
            for m in names:
                mods.setdefault(m, py.relative_to(BACKEND).as_posix())
    return mods


class ConfigConsistencyTests(unittest.TestCase):
    def test_env_example_keys_match_settings_fields(self):
        tree = ast.parse((BACKEND / "app/core/config.py").read_text())
        fields = {n.target.id.upper() for n in ast.walk(tree) if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
        env = {l.split("=")[0].strip() for l in (ROOT / ".env.example").read_text().splitlines() if "=" in l and not l.lstrip().startswith("#")}
        self.assertEqual(env - fields, set(), "keys in .env.example that Settings does not read")
        for required in ["DATABASE_URL", "GEMINI_API_KEY", "GITHUB_TOKEN", "JWT_SECRET", "EMBEDDING_DIMENSION"]:
            self.assertIn(required, env)

    def test_env_example_contains_no_real_secrets(self):
        for line in (ROOT / ".env.example").read_text().splitlines():
            if line.startswith(("GEMINI_API_KEY=", "GITHUB_TOKEN=", "JWT_SECRET=")):
                self.assertEqual(line.split("=", 1)[1], "", line)
        self.assertIn("devpilot:devpilot@localhost", (ROOT / ".env.example").read_text())   # documented local-only dev password


class DependencyConsistencyTests(unittest.TestCase):
    def test_every_third_party_import_is_declared(self):
        reqs = requirement_names("requirements.txt", "requirements-optional.txt")
        third = {m: f for m, f in imported_modules(BACKEND / "app").items() if m not in sys.stdlib_module_names and m != "app"}
        for mod, where in third.items():
            self.assertIn(mod, THIRD_PARTY_TO_REQ, f"unmapped third-party import {mod!r} in {where}")
            self.assertIn(THIRD_PARTY_TO_REQ[mod], reqs, f"{mod!r} (used in {where}) missing from requirements")

    def test_core_requirements_do_not_include_removed_stack(self):
        reqs = requirement_names("requirements.txt", "requirements-optional.txt")
        for banned in ["chromadb", "sqlalchemy", "alembic", "streamlit", "flask"]:
            self.assertNotIn(banned, reqs)
        for needed in ["psycopg", "fastapi", "langgraph", "google-genai", "pydantic-settings"]:
            self.assertIn(needed, reqs)

    def test_frontend_stack_is_react_only(self):
        import json
        pkg = json.loads((ROOT / "frontend/package.json").read_text())
        deps = {**pkg["dependencies"], **pkg["devDependencies"]}
        for banned in ["vue", "@angular/core", "next", "svelte", "streamlit"]:
            self.assertNotIn(banned, deps)
        for needed in ["react", "react-dom", "react-router-dom", "vite", "typescript", "tailwindcss"]:
            self.assertIn(needed, deps)


class InfraTests(unittest.TestCase):
    def test_compose_runs_postgres_with_pgvector_on_localhost_only(self):
        c = yaml.safe_load((ROOT / "infra/docker-compose.yml").read_text())["services"]
        self.assertEqual(c["db"]["image"], "pgvector/pgvector:pg16")
        self.assertTrue(all(p.startswith("127.0.0.1:") for p in c["db"]["ports"]))
        self.assertNotIn("/var/run/docker.sock", str(c))                      # the Docker socket is never mounted anywhere

    def test_ci_workflow_runs_all_three_jobs(self):
        ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
        self.assertEqual(set(ci["jobs"]), {"backend", "frontend", "sandbox"})
        url = ci["jobs"]["backend"]["env"]["DEVPILOT_TEST_DATABASE_URL"]
        self.assertTrue("test" in url.rsplit("/", 1)[-1])                     # wipe-guard: only disposable *test* databases

    def test_sandbox_dockerfile_is_non_root(self):
        text = (ROOT / "infra/docker/python-sandbox.Dockerfile").read_text()
        self.assertRegex(text, r"USER\s+10001")
        self.assertIn("FROM python:3.11", text)

    def test_scripts_exist_and_are_executable(self):
        for name in ["setup.sh", "db_up.sh", "build_sandbox.sh", "start_backend.sh", "start_frontend.sh"]:
            p = ROOT / "scripts" / name
            self.assertTrue(p.is_file() and os.access(p, os.X_OK), name)
            self.assertTrue(p.read_text().startswith("#!/usr/bin/env bash"))

    def test_migrations_present_and_gitignore_protects_secrets(self):
        self.assertEqual(sorted(p.name for p in (BACKEND / "migrations").glob("*.sql")), ["0001_init.sql", "0002_pgvector.sql", "0003_users.sql"])
        gi = (ROOT / ".gitignore").read_text().splitlines()
        for needed in [".env", "node_modules/", "__pycache__/", ".venv/", "data/"]:
            self.assertIn(needed, gi)


class SecretHygieneTests(unittest.TestCase):
    PATTERNS = [re.compile(p) for p in [r"ghp_[A-Za-z0-9]{30,}", r"github_pat_[A-Za-z0-9_]{30,}", r"AIza[0-9A-Za-z_\-]{35}", r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"]]

    def test_no_real_looking_secrets_in_source(self):
        skip = {".git", "node_modules", "__pycache__", ".venv", "data"}
        for p in ROOT.rglob("*"):
            if p.is_file() and not (set(p.relative_to(ROOT).parts) & skip) and p.suffix in {".py", ".ts", ".tsx", ".md", ".yml", ".yaml", ".sh", ".json", ".sql", ".example", ".js", ".html"}:
                if "tests/" in p.as_posix() or p.name == "test_project_files.py":
                    continue                      # tests deliberately contain FAKE token-shaped strings
                text = p.read_text(errors="ignore")
                for rx in self.PATTERNS:
                    self.assertIsNone(rx.search(text), f"secret-looking string in {p.relative_to(ROOT)}")
        self.assertFalse((ROOT / ".env").exists(), "a real .env must never be part of the project")


if __name__ == "__main__":
    unittest.main()
