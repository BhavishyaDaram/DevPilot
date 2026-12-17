import json
import unittest

from app.tools.base import ToolError
from app.tools.github_tools import (
    GitHubClient, check_token_capabilities, fetch_issue, fetch_repository_metadata,
    list_repository_issues, validate_repository_and_issue,
)


def fake(status=200, body=None, headers=None, raw=None, record=None):
    def transport(method, url, hdrs, timeout):
        if record is not None:
            record.append((method, url, hdrs))
        return status, headers or {}, raw if raw is not None else json.dumps(body).encode()
    return GitHubClient(token="ghp_SECRETTOKEN", transport=transport)


ISSUE = {"title": "Empty email 500", "body": "Please fix", "state": "open", "user": {"login": "alice"},
         "labels": [{"name": "bug"}, {"name": "api"}], "comments": 2,
         "html_url": "https://github.com/o/r/issues/7", "created_at": "2026-01-01T00:00:00Z"}


class FetchIssueTests(unittest.TestCase):
    def test_ok_and_request_shape(self):
        rec = []
        i = fetch_issue(fake(body=ISSUE, record=rec), "o", "r", 7)
        self.assertEqual((i.title, i.author, i.labels, i.comments), ("Empty email 500", "alice", ["bug", "api"], 2))
        method, url, hdrs = rec[0]
        self.assertEqual((method, url), ("GET", "https://api.github.com/repos/o/r/issues/7"))
        self.assertEqual(hdrs["Authorization"], "Bearer ghp_SECRETTOKEN")
        self.assertEqual(i.to_dict()["number"], 7)

    def test_null_body_and_truncation(self):
        self.assertEqual(fetch_issue(fake(body={**ISSUE, "body": None}), "o", "r", 1).body, "")
        big = fetch_issue(fake(body={**ISSUE, "body": "x" * 30_000}), "o", "r", 1)
        self.assertEqual((len(big.body), big.body_truncated), (20_000, True))

    def test_pull_request_rejected(self):
        with self.assertRaises(ToolError) as cm:
            fetch_issue(fake(body={**ISSUE, "pull_request": {}}), "o", "r", 7)
        self.assertEqual(cm.exception.code, "not_an_issue")

    def test_http_errors_map_to_codes(self):
        cases = [(404, {}, "not_found"), (401, {}, "unauthorized"), (403, {"X-RateLimit-Remaining": "0"}, "rate_limited"),
                 (403, {}, "forbidden"), (429, {}, "rate_limited"), (500, {}, "github_error")]
        for status, hdrs, code in cases:
            with self.subTest(status=status), self.assertRaises(ToolError) as cm:
                fetch_issue(fake(status=status, body={}, headers=hdrs), "o", "r", 1)
            self.assertEqual(cm.exception.code, code)
            self.assertNotIn("SECRETTOKEN", str(cm.exception))

    def test_bad_json_and_wrong_shape(self):
        for kw in [{"raw": b"<html>"}, {"body": [1, 2]}]:
            with self.subTest(kw=kw), self.assertRaises(ToolError) as cm:
                fetch_issue(fake(**kw), "o", "r", 1)
            self.assertEqual(cm.exception.code, "bad_response")

    def test_transport_exception_hides_details(self):
        def boom(*a):
            raise ConnectionError("dns failure for ghp_SECRETTOKEN")
        with self.assertRaises(ToolError) as cm:
            fetch_issue(GitHubClient(token="ghp_SECRETTOKEN", transport=boom), "o", "r", 1)
        self.assertEqual(cm.exception.code, "network_error")
        self.assertNotIn("SECRETTOKEN", str(cm.exception))

    def test_input_validation(self):
        c = fake(body=ISSUE)
        for owner, repo, num in [("../x", "r", 1), ("o", "r/../x", 1), ("o", "..", 1), ("", "r", 1),
                                 ("o", "r", 0), ("o", "r", "7"), ("o", "r", True)]:
            with self.subTest(args=(owner, repo, num)), self.assertRaises(ToolError):
                fetch_issue(c, owner, repo, num)


class FetchRepoMetadataTests(unittest.TestCase):
    def test_ok(self):
        m = fetch_repository_metadata(fake(body={
            "full_name": "o/r", "default_branch": "develop", "clone_url": "https://github.com/o/r.git",
            "html_url": "https://github.com/o/r", "private": True, "archived": False, "language": "Python",
            "description": None}), "o", "r")
        self.assertEqual((m.default_branch, m.private, m.language, m.description), ("develop", True, "Python", ""))

    def test_not_found(self):
        with self.assertRaises(ToolError) as cm:
            fetch_repository_metadata(fake(status=404, body={}), "o", "r")
        self.assertEqual(cm.exception.code, "not_found")


class ValidationAndListingTests(unittest.TestCase):
    REPO = {
        "full_name": "o/r", "default_branch": "main", "clone_url": "https://github.com/o/r.git",
        "html_url": "https://github.com/o/r", "private": False, "archived": False,
        "language": "Python", "description": "demo", "has_issues": True,
        "permissions": {"pull": True, "push": True},
    }

    @staticmethod
    def routed(routes: dict):
        def transport(method, url, hdrs, timeout):
            path = url.split("api.github.com", 1)[1]
            status, body = routes.get((method, path), (404, {"message": "Not Found"}))
            return status, {}, json.dumps(body).encode()
        return GitHubClient(token="ghp_SECRETTOKEN", transport=transport)

    def test_validate_repository_and_issue_distinguishes_errors(self):
        # 1. Valid repo & issue
        c = self.routed({
            ("GET", "/repos/o/r"): (200, self.REPO),
            ("GET", "/repos/o/r/issues/1"): (200, ISSUE),
        })
        meta, iss = validate_repository_and_issue(c, "o", "r", 1)
        self.assertEqual((meta.default_branch, iss.title), ("main", "Empty email 500"))
        self.assertEqual(check_token_capabilities(meta)["can_open_pr"], True)

        # 2. Invalid / missing repo
        with self.assertRaises(ToolError) as cm:
            validate_repository_and_issue(self.routed({}), "o", "missing", 1)
        self.assertEqual(cm.exception.code, "repo_not_found")

        # 3. Nonexistent issue on existing repo (0 issues)
        c0 = self.routed({
            ("GET", "/repos/o/r"): (200, self.REPO),
            ("GET", "/repos/o/r/issues?state=all&per_page=10"): (200, []),
        })
        with self.assertRaises(ToolError) as cm:
            validate_repository_and_issue(c0, "o", "r", 2)
        self.assertEqual(cm.exception.code, "issue_not_found")
        self.assertIn("0 issues", cm.exception.message)

        # 4. Nonexistent issue when other issues exist
        c_avail = self.routed({
            ("GET", "/repos/o/r"): (200, self.REPO),
            ("GET", "/repos/o/r/issues?state=all&per_page=10"): (200, [{**ISSUE, "number": 3}, {"number": 4, "pull_request": {}}]),
        })
        with self.assertRaises(ToolError) as cm:
            validate_repository_and_issue(c_avail, "o", "r", 2)
        self.assertEqual(cm.exception.code, "issue_not_found")
        self.assertIn("#3", cm.exception.message)
        self.assertNotIn("#4", cm.exception.message)

        # 5. Insufficient permissions / issues disabled / timeout
        c_perm = self.routed({("GET", "/repos/o/r"): (200, {**self.REPO, "permissions": {"pull": False}})})
        with self.assertRaises(ToolError) as cm:
            validate_repository_and_issue(c_perm, "o", "r", 1)
        self.assertEqual(cm.exception.code, "forbidden")

        c_dis = self.routed({("GET", "/repos/o/r"): (200, {**self.REPO, "has_issues": False})})
        with self.assertRaises(ToolError) as cm:
            validate_repository_and_issue(c_dis, "o", "r", 1)
        self.assertEqual(cm.exception.code, "issues_disabled")

        def timeout_transport(*a):
            raise TimeoutError("timed out")
        with self.assertRaises(ToolError) as cm:
            validate_repository_and_issue(GitHubClient(token="ghp_SECRETTOKEN", transport=timeout_transport), "o", "r", 1)
        self.assertEqual(cm.exception.code, "timeout")

    def test_list_repository_issues_filters_pull_requests(self):
        c = self.routed({
            ("GET", "/repos/o/r/issues?state=open&per_page=30"): (200, [
                {**ISSUE, "number": 1},
                {**ISSUE, "number": 2, "pull_request": {"url": "..."}},
            ])
        })
        out = list_repository_issues(c, "o", "r")
        self.assertEqual([i["number"] for i in out], [1])


if __name__ == "__main__":
    unittest.main()
