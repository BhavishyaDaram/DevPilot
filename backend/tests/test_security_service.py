import base64
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.core.security import (AuthError, RateLimiter, create_token, hash_password, validate_secret, verify_password, verify_token)
from app.orchestration.pipeline import Pipeline
from app.services.app_service import (AppService, BadRequest, Conflict, Forbidden, NotFound, RateLimited, Unauthorized)
from tests.test_agents_pipeline import GOOD, OK, PLAN, TOKEN, Base as PipeBase, ScriptedLLM
from tests.helpers import write

SECRET = "x" * 7 + "S3cureRandomSecretValueForTests-0123456789abcdef"


class SecurityTests(unittest.TestCase):
    def test_password_hashing(self):
        h = hash_password("correct horse", n=2 ** 10)
        self.assertTrue(verify_password("correct horse", h))
        self.assertFalse(verify_password("wrong horse", h))
        self.assertNotEqual(h, hash_password("correct horse", n=2 ** 10))      # salted
        self.assertFalse(verify_password("x", "garbage"))
        self.assertFalse(verify_password("x", "bcrypt$1$a$b"))
        with self.assertRaises(AuthError):
            hash_password("short")

    def test_token_roundtrip_and_claims(self):
        t = create_token(SECRET, "alice", "admin", 60, now=1000)
        c = verify_token(SECRET, t, now=1010)
        self.assertEqual((c["sub"], c["role"]), ("alice", "admin"))

    def test_token_rejections(self):
        t = create_token(SECRET, "alice", "user", 60, now=1000)
        with self.assertRaises(AuthError):
            verify_token(SECRET, t, now=2000)                                  # expired
        with self.assertRaises(AuthError):
            verify_token("y" * 40, t, now=1010)                                # wrong key
        h, b, s = t.split(".")
        forged_body = base64.urlsafe_b64encode(json.dumps({"sub": "alice", "role": "admin", "exp": 9999999999}).encode()).rstrip(b"=").decode()
        with self.assertRaises(AuthError):
            verify_token(SECRET, f"{h}.{forged_body}.{s}", now=1010)           # privilege escalation attempt
        none_head = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
        with self.assertRaises(AuthError):
            verify_token(SECRET, f"{none_head}.{b}.", now=1010)                # alg=none attack
        for junk in ["", "a.b", "a.b.c", "....", "not a token"]:
            with self.assertRaises(AuthError):
                verify_token(SECRET, junk)

    def test_weak_secret_refused(self):
        for bad in ["", "short", "changeme" + "x" * 40, "secret" + "x" * 40]:
            with self.assertRaises(AuthError):
                validate_secret(bad)

    def test_rate_limiter(self):
        now = [0.0]
        rl = RateLimiter(2, 10, clock=lambda: now[0])
        self.assertEqual([rl.allow("a"), rl.allow("a"), rl.allow("a"), rl.allow("b")], [True, True, False, True])
        now[0] = 11
        self.assertTrue(rl.allow("a"))


class ServiceBase(PipeBase):
    def setUp(self):
        super().setUp()
        self.reports = self.t / "reports"
        self.reports.mkdir()
        self.llm = ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK])
        self.pipeline = self.build(self.llm)
        self.svc = self.make_service()
        self.svc.register("alice", "alicepassword")
        self.alice = {"username": "alice", "role": "admin"}
        self.bob = {"username": "bob", "role": "user"}
        self.carol = {"username": "carol", "role": "user"}

    def make_service(self, **kw):
        args = dict(store=self.store, pipeline=self.pipeline, vectors=self.vectors, github=self.pipeline.github, jwt_secret=SECRET,
                    workspace_root=str(self.t / "ws"), allow_registration=True, reports_dir=self.reports,
                    clone=lambda url, root, run_id, token: __import__("app.tools.repository", fromlist=["x"]).clone_repository(str(self.src), root, run_id, allow_local=True),
                    info={"llm_model": "gemini-x", "gemini_key_configured": True})
        args.update(kw)
        return AppService(**args)


class AuthServiceTests(ServiceBase):
    def test_first_user_is_admin_then_registration_follows_the_flag(self):
        self.assertEqual(self.store.get_user("alice")["role"], "admin")
        self.assertEqual(self.svc.register("bob", "bobpassword1")["role"], "user")
        closed = self.make_service(allow_registration=False)
        with self.assertRaises(Forbidden):
            closed.register("eve", "evepassword1")
        for bad in [("a", "longenough1"), ("bad name!", "longenough1"), ("okname", "short")]:
            with self.assertRaises(BadRequest):
                self.svc.register(*bad)
        with self.assertRaises(Conflict):
            self.svc.register("alice", "anotherpass1")

    def test_login_and_authenticate(self):
        out = self.svc.login("alice", "alicepassword")
        self.assertEqual(self.svc.authenticate(out["access_token"]), {"username": "alice", "role": "admin"})
        self.assertNotIn("password", json.dumps(out))
        for u, p in [("alice", "wrongpassword"), ("nobody", "whatever123")]:
            with self.assertRaises(Unauthorized) as cm:
                self.svc.login(u, p)
            self.assertEqual(str(cm.exception), "invalid username or password")   # no user enumeration
        with self.assertRaises(Unauthorized):
            self.svc.authenticate("garbage")

    def test_login_brute_force_is_rate_limited(self):
        svc = self.make_service(login_limiter=RateLimiter(3, 300))
        for _ in range(3):
            with self.assertRaises(Unauthorized):
                svc.login("alice", "bad-password")
        with self.assertRaises(RateLimited):
            svc.login("alice", "alicepassword")


class RepoRagServiceTests(ServiceBase):
    def test_add_repository_validates_with_github(self):
        repo = self.svc.add_repository(self.alice, "o", "other")
        self.assertEqual((repo["default_branch"], repo["index"]), ("main", None))
        with self.assertRaises(Conflict):
            self.svc.add_repository(self.alice, "o", "shop")                      # already registered by the fixture
        with self.assertRaises(NotFound):
            self.svc.add_repository(self.alice, "o", "does-not-exist")
        with self.assertRaises(BadRequest):
            self.svc.add_repository(self.alice, "bad owner!", "x")

    def test_index_then_search_with_filters(self):
        with self.assertRaises(Conflict):
            self.svc.search(self.alice, self.rid, "email")                       # not indexed yet
        self.svc.start_index(self.alice, self.rid)                                # inline executor
        repo = self.svc.get_repository(self.rid)
        self.assertEqual((repo["index"]["status"], repo["index"]["files_indexed"] > 3), ("ready", True))
        hits = self.svc.search(self.alice, self.rid, "validate email address")
        self.assertEqual(hits[0]["file_path"], "app/validators.py")
        self.assertRegex(hits[0]["citation"], r"app/validators.py:\d+-\d+")
        self.assertTrue(all(h["language"] == "markdown" for h in self.svc.search(self.alice, self.rid, "shop", language="markdown")))
        for bad in ["", "x" * 501]:
            with self.assertRaises(BadRequest):
                self.svc.search(self.alice, self.rid, bad)
        with self.assertRaises(BadRequest):
            self.svc.search(self.alice, self.rid, "q", top_k=100)
        self.assertFalse((self.t / "ws").glob("index-*") and list((self.t / "ws").glob("index-*")))   # temp clone removed

    def test_reset_rebuilds_after_an_embedding_model_change(self):
        from app.rag.embeddings import HashingEmbedder
        from app.rag.vector_service import VectorService
        self.svc.start_index(self.alice, self.rid)
        self.vectors.embedder = HashingEmbedder(64)                              # embedding settings changed
        self.svc.start_index(self.alice, self.rid)
        failed = self.svc.get_repository(self.rid)["index"]
        self.assertEqual(failed["status"], "failed")
        self.assertIn("re-index", failed["error"].lower())
        self.svc.start_index(self.alice, self.rid, reset=True)
        ok = self.svc.get_repository(self.rid)["index"]
        self.assertEqual((ok["status"], ok["embedding_model"]), ("ready", "hashing-64"))
        self.assertTrue(self.svc.search(self.alice, self.rid, "validate email"))

    def test_failed_index_is_reported_not_raised_in_background(self):
        svc = self.make_service(clone=lambda *a: (_ for _ in ()).throw(RuntimeError("network down")))
        repo = svc.start_index(self.alice, self.rid)
        self.assertEqual(svc.get_repository(self.rid)["index"]["status"], "failed")
        self.assertIn("network down", svc.get_repository(self.rid)["index"]["error"])

    def test_only_admin_can_remove_a_repository(self):
        with self.assertRaises(Forbidden):
            self.svc.delete_repository(self.bob, self.rid)
        self.svc.delete_repository(self.alice, self.rid)
        with self.assertRaises(NotFound):
            self.svc.get_repository(self.rid)


class RunServiceTests(ServiceBase):
    def test_run_lifecycle_through_the_service(self):
        v = self.svc.start_run(self.bob, self.rid, 7)
        run = self.svc.get_run(self.bob, v["id"])
        self.assertEqual(run["status"], "awaiting_approval")
        self.assertNotIn("workspace", run["state"])                              # server paths are not exposed
        self.assertNotIn(TOKEN, json.dumps(run))
        self.assertTrue(self.svc.events(self.bob, v["id"]))
        done = self.svc.approve(self.bob, v["id"])
        self.assertEqual((done["status"], done["state"]["pr"]["number"]), ("completed", 5))
        self.assertEqual(self.svc.list_pull_requests(self.bob)[0]["repo"], "o/shop")

    def test_authorisation_is_enforced_by_the_backend(self):
        v = self.svc.start_run(self.bob, self.rid, 7)
        rid = v["id"]
        for fn in (lambda: self.svc.get_run(self.carol, rid), lambda: self.svc.events(self.carol, rid),
                   lambda: self.svc.approve(self.carol, rid), lambda: self.svc.reject(self.carol, rid)):
            with self.assertRaises(Forbidden):
                fn()
        self.assertEqual(self.svc.list_runs(self.carol), [])
        self.assertEqual(self.svc.list_pull_requests(self.carol), [])
        self.assertEqual([r["id"] for r in self.svc.list_runs(self.bob)], [rid])
        self.assertEqual(self.svc.get_run(self.alice, rid)["id"], rid)           # admin can see everything
        self.assertEqual(self.gh.created, [])                                    # carol's attempts published nothing

    def test_conflicts_and_validation(self):
        v = self.svc.start_run(self.bob, self.rid, 7)
        self.svc.reject(self.bob, v["id"], "no")
        with self.assertRaises(Conflict):
            self.svc.approve(self.bob, v["id"])
        for n in [0, -1, "7", True, None]:
            with self.assertRaises(BadRequest):
                self.svc.start_run(self.bob, self.rid, n)
        with self.assertRaises(NotFound):
            self.svc.start_run(self.bob, 999, 7)
        with self.assertRaises(NotFound):
            self.svc.get_run(self.bob, "nope")

    def test_run_rate_limit(self):
        svc = self.make_service(run_limiter=RateLimiter(1, 3600))
        svc.start_run(self.bob, self.rid, 7)
        with self.assertRaises(RateLimited):
            svc.start_run(self.bob, self.rid, 7)

    def test_orphaned_runs_are_marked_failed_on_restart(self):
        run_id = self.pipeline.create_run(self.rid, 7, "bob")
        self.assertEqual(self.svc.recover_orphans(), 1)
        self.assertEqual(self.svc.get_run(self.bob, run_id)["status"], "failed")
        self.assertIn("restart", self.svc.get_run(self.bob, run_id)["state"]["error"])
        self.assertEqual(self.svc.recover_orphans(), 0)

    def test_preflight_issue_validation_and_resume_service(self):
        with self.assertRaises(NotFound):
            self.svc.start_run(self.bob, self.rid, 999)
        self.assertEqual(self.svc.list_runs(self.bob), [])
        bad_llm = ScriptedLLM(planner=["not json", "still bad", PLAN], coder=[GOOD], reviewer=[OK])
        p = self.build(bad_llm)
        svc = self.make_service(pipeline=p)
        run = svc.start_run(self.bob, self.rid, 7)
        self.assertEqual(run["status"], "failed")
        resumed = svc.resume_run(self.bob, run["id"])
        self.assertEqual(resumed["status"], "awaiting_approval")
        with self.assertRaises(Conflict):
            svc.resume_run(self.bob, run["id"])


class ReportsSettingsTests(ServiceBase):
    def test_reports_list_and_safe_read(self):
        rep = {"generated_at_utc": "2026-01-01T00:00:00+00:00", "runner": {"name": "noop"}, "executor": {"name": "x"}, "aggregate": {"n_tasks": 20}}
        write(self.reports, "noop__x__1.json", json.dumps(rep))
        write(self.reports, "noop__x__1.md", "# report")
        write(self.reports, "broken.json", "{not json")
        out = self.svc.list_reports(self.bob)
        self.assertEqual([(r["name"], r["markdown"], r["n_tasks"]) for r in out], [("noop__x__1.json", "noop__x__1.md", 20)])
        self.assertEqual(self.svc.get_report(self.bob, "noop__x__1.md"), {"markdown": "# report"})
        for bad in ["../secret.json", "..%2f..", "a/b.json", "x.txt", ""]:
            with self.assertRaises((BadRequest, NotFound)):
                self.svc.get_report(self.bob, bad)

    def test_settings_never_contain_secrets(self):
        svc = self.make_service(docker_check=lambda: None)
        view = json.dumps(svc.settings_view(self.bob))
        for secret in (SECRET, TOKEN, "alicepassword"):
            self.assertNotIn(secret, view)
        self.assertTrue(svc.settings_view(self.bob)["docker"]["available"])
        down = self.make_service(docker_check=lambda: (_ for _ in ()).throw(RuntimeError("daemon down")))
        self.assertEqual(down.settings_view(self.bob)["docker"], {"available": False, "detail": "daemon down"})


if __name__ == "__main__":
    unittest.main()
