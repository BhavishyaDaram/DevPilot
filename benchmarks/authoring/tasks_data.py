"""Authoring source for the 20 benchmark tasks (NOT visible to the agent).

Each task is defined by its FIXED module plus (fixed_snippet, buggy_snippet)
replacements that inject the bug, so the reference patch is exactly the inverse.
"""
V = "python -m unittest discover -s tests -t ."


def task(**kw):
    return kw


TASKS = [
task(
 id="t01_email_validation", category="input_validation", difficulty="easy", pkg="accounts", module="validators",
 issue_title="validate_email accepts addresses with an empty local part or a domain without a dot",
 issue_body="`validate_email` returns True for `user@`, `@example.com` and `a@b`. An address must have exactly one `@`, a non-empty local part, and a domain that contains a dot and neither starts nor ends with one. Surrounding whitespace is ignored. Non-string input must return False.",
 criteria=["'user@' and '@example.com' are rejected", "'a@b' (no dot in domain) is rejected", "'a@.com' and 'a@b.' are rejected", "valid addresses are still accepted"],
 fixed='''def validate_email(email):
    """Return True if `email` looks like a valid address."""
    if not isinstance(email, str):
        return False
    email = email.strip()
    if email.count("@") != 1:
        return False
    local, domain = email.split("@")
    if not local or not domain:
        return False
    return "." in domain and not domain.startswith(".") and not domain.endswith(".")
''',
 bugs=[('''    if not local or not domain:
        return False
    return "." in domain and not domain.startswith(".") and not domain.endswith(".")
''', '''    return True
''')],
 visible='''import unittest
from accounts.validators import validate_email


class ValidateEmailTests(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(validate_email("user@example.com"))

    def test_no_at(self):
        self.assertFalse(validate_email("plainaddress"))

    def test_double_at(self):
        self.assertFalse(validate_email("a@@b.com"))
''',
 hidden='''import unittest
from accounts.validators import validate_email


class Acceptance(unittest.TestCase):
    def test_rejects_empty_parts(self):
        for bad in ["user@", "@example.com", "@", "  @  "]:
            self.assertFalse(validate_email(bad), bad)

    def test_rejects_bad_domains(self):
        for bad in ["a@b", "a@.com", "a@b.", "a@.b."]:
            self.assertFalse(validate_email(bad), bad)

    def test_accepts_valid_and_trims(self):
        for good in ["user@example.com", "first.last@sub.example.org", "  user@example.com  "]:
            self.assertTrue(validate_email(good), good)

    def test_non_string(self):
        self.assertFalse(validate_email(None))
        self.assertFalse(validate_email(123))
'''),
task(
 id="t02_age_range", category="input_validation", difficulty="medium", pkg="registration", module="forms",
 issue_title="parse_age accepts negative and absurdly large ages",
 issue_body="`parse_age('-5')` and `parse_age('500')` currently succeed. An age must be an integer from 0 to 120 inclusive; anything else raises `ValueError`. Surrounding whitespace is allowed (`' 42 '` -> 42). Non-integer text such as `'abc'` or `'4.5'` also raises `ValueError`.",
 criteria=["values below 0 raise ValueError", "values above 120 raise ValueError", "0 and 120 are accepted", "whitespace is trimmed"],
 fixed='''def parse_age(value):
    """Parse a user supplied age; must be an integer between 0 and 120 inclusive."""
    age = int(str(value).strip())
    if age < 0 or age > 120:
        raise ValueError("age out of range")
    return age
''',
 bugs=[('''    if age < 0 or age > 120:
        raise ValueError("age out of range")
''', '')],
 visible='''import unittest
from registration.forms import parse_age


class ParseAgeTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_age("30"), 30)

    def test_text_rejected(self):
        with self.assertRaises(ValueError):
            parse_age("abc")
''',
 hidden='''import unittest
from registration.forms import parse_age


class Acceptance(unittest.TestCase):
    def test_negative(self):
        with self.assertRaises(ValueError):
            parse_age("-1")

    def test_too_large(self):
        for v in ["121", "500", 1000]:
            with self.assertRaises(ValueError):
                parse_age(v)

    def test_boundaries(self):
        self.assertEqual(parse_age("0"), 0)
        self.assertEqual(parse_age(120), 120)

    def test_whitespace_and_garbage(self):
        self.assertEqual(parse_age(" 42 "), 42)
        for v in ["4.5", "", None]:
            with self.assertRaises(ValueError):
                parse_age(v)
'''),
task(
 id="t03_pagination_offset", category="off_by_one", difficulty="easy", pkg="pager", module="pagination",
 issue_title="get_page skips the first page of results",
 issue_body="Pages are 1-indexed: `get_page(items, 1, 10)` must return the first 10 items. Right now page 1 returns items 11-20. `page` and `per_page` below 1 raise `ValueError`. A page past the end returns an empty list.",
 criteria=["page 1 returns the first per_page items", "the last partial page is returned", "pages past the end return []"],
 fixed='''def get_page(items, page, per_page):
    """Return the items on a 1-indexed page."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be >= 1")
    start = (page - 1) * per_page
    return list(items[start:start + per_page])
''',
 bugs=[("    start = (page - 1) * per_page\n", "    start = page * per_page\n")],
 visible='''import unittest
from pager.pagination import get_page


class GetPageTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(get_page([], 1, 10), [])

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            get_page([1], 0, 10)
        with self.assertRaises(ValueError):
            get_page([1], 1, 0)

    def test_far_past_end(self):
        self.assertEqual(get_page([1, 2, 3], 9, 10), [])
''',
 hidden='''import unittest
from pager.pagination import get_page


class Acceptance(unittest.TestCase):
    def test_first_page(self):
        self.assertEqual(get_page(list(range(25)), 1, 10), list(range(10)))

    def test_second_page(self):
        self.assertEqual(get_page(list(range(25)), 2, 10), list(range(10, 20)))

    def test_last_partial_page(self):
        self.assertEqual(get_page(list(range(25)), 3, 10), [20, 21, 22, 23, 24])

    def test_page_just_past_end(self):
        self.assertEqual(get_page(list(range(20)), 3, 10), [])
'''),
task(
 id="t04_moving_average_window", category="off_by_one", difficulty="medium", pkg="stats", module="windows",
 issue_title="moving_average drops the final window",
 issue_body="`moving_average([1, 2, 3, 4], 2)` returns `[1.5, 2.5]` but should return `[1.5, 2.5, 3.5]`: every full sliding window must be averaged, including the one that ends at the last element. `window < 1` raises `ValueError`; if there are fewer values than the window the result is `[]`.",
 criteria=["last full window is included", "window equal to len(values) yields one average", "window < 1 raises ValueError"],
 fixed='''def moving_average(values, window):
    """Average of every full sliding window."""
    if window < 1:
        raise ValueError("window must be >= 1")
    return [sum(values[i:i + window]) / window for i in range(len(values) - window + 1)]
''',
 bugs=[("range(len(values) - window + 1)", "range(len(values) - window)")],
 visible='''import unittest
from stats.windows import moving_average


class MovingAverageTests(unittest.TestCase):
    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            moving_average([1, 2, 3], 0)

    def test_window_longer_than_data(self):
        self.assertEqual(moving_average([1, 2], 5), [])
''',
 hidden='''import unittest
from stats.windows import moving_average


class Acceptance(unittest.TestCase):
    def test_includes_last_window(self):
        self.assertEqual(moving_average([1, 2, 3, 4], 2), [1.5, 2.5, 3.5])

    def test_window_equals_length(self):
        self.assertEqual(moving_average([1, 2, 3], 3), [2.0])

    def test_window_one(self):
        self.assertEqual(moving_average([5], 1), [5.0])
'''),
task(
 id="t05_leaderboard_order", category="sorting", difficulty="easy", pkg="game", module="leaderboard",
 issue_title="rank returns the leaderboard lowest score first",
 issue_body="`rank(players)` takes `(name, score)` pairs and must return them highest score first. Players with equal scores are ordered by name, A to Z. Currently the order is ascending by score.",
 criteria=["highest score first", "ties broken by name ascending"],
 fixed='''def rank(players):
    """Return (name, score) pairs ordered by score (highest first), ties broken by name A-Z."""
    return sorted(players, key=lambda p: (-p[1], p[0]))
''',
 bugs=[("key=lambda p: (-p[1], p[0])", "key=lambda p: p[1]")],
 visible='''import unittest
from game.leaderboard import rank


class RankTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(rank([]), [])

    def test_single(self):
        self.assertEqual(rank([("ann", 5)]), [("ann", 5)])
''',
 hidden='''import unittest
from game.leaderboard import rank


class Acceptance(unittest.TestCase):
    def test_descending(self):
        self.assertEqual(rank([("a", 1), ("b", 9), ("c", 5)]), [("b", 9), ("c", 5), ("a", 1)])

    def test_ties_by_name(self):
        self.assertEqual(rank([("zed", 7), ("amy", 7), ("bob", 9)]), [("bob", 9), ("amy", 7), ("zed", 7)])
'''),
task(
 id="t06_semver_sort", category="sorting", difficulty="hard", pkg="release", module="versions",
 issue_title="sort_versions orders 1.10.0 before 1.2.0",
 issue_body="`sort_versions` sorts dotted numeric version strings oldest to newest, but it compares them as text, so `1.10.0` sorts before `1.2.0`. Compare each dot-separated part as an integer. A shorter version that is a prefix of a longer one is older (`1.2` < `1.2.1`). A part that is not an integer raises `ValueError`.",
 criteria=["numeric comparison of each part", "prefix versions sort first", "non-numeric parts raise ValueError"],
 fixed='''def _key(version):
    return tuple(int(part) for part in version.split("."))


def sort_versions(versions):
    """Sort dotted numeric version strings oldest to newest."""
    return sorted(versions, key=_key)
''',
 bugs=[("sorted(versions, key=_key)", "sorted(versions)")],
 visible='''import unittest
from release.versions import sort_versions


class SortVersionsTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(sort_versions([]), [])

    def test_simple(self):
        self.assertEqual(sort_versions(["2.0.0", "1.0.0"]), ["1.0.0", "2.0.0"])
''',
 hidden='''import unittest
from release.versions import sort_versions


class Acceptance(unittest.TestCase):
    def test_numeric_not_lexicographic(self):
        self.assertEqual(sort_versions(["1.10.0", "1.2.0", "1.9.1"]), ["1.2.0", "1.9.1", "1.10.0"])

    def test_prefix_is_older(self):
        self.assertEqual(sort_versions(["1.2.1", "1.2"]), ["1.2", "1.2.1"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            sort_versions(["1.x.0", "1.0.0"])
'''),
task(
 id="t07_config_loading", category="exception_handling", difficulty="medium", pkg="config", module="loader",
 issue_title="load_config crashes on a missing or corrupt config file",
 issue_body="`load_config(path, defaults)` should layer a JSON config file over `defaults`. If the file does not exist it must return a copy of `defaults` (never the same object). If the file is not valid JSON it must raise `ConfigError` (already defined in the module) whose message contains the path. The `defaults` argument must never be mutated.",
 criteria=["missing file returns defaults copy", "malformed JSON raises ConfigError mentioning the path", "defaults are not mutated"],
 fixed='''import json


class ConfigError(Exception):
    pass


def load_config(path, defaults):
    """Load JSON config from `path`, layered over `defaults`."""
    config = dict(defaults)
    try:
        with open(path, encoding="utf-8") as fh:
            loaded = json.load(fh)
    except FileNotFoundError:
        return config
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ConfigError(f"config in {path} must be a JSON object")
    config.update(loaded)
    return config
''',
 bugs=[('''    try:
        with open(path, encoding="utf-8") as fh:
            loaded = json.load(fh)
    except FileNotFoundError:
        return config
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc
''', '''    with open(path, encoding="utf-8") as fh:
        loaded = json.load(fh)
''')],
 visible='''import json
import os
import tempfile
import unittest
from config.loader import load_config


class LoadConfigTests(unittest.TestCase):
    def test_merges_file_over_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            with open(p, "w") as fh:
                json.dump({"port": 9000}, fh)
            self.assertEqual(load_config(p, {"port": 80, "debug": False}), {"port": 9000, "debug": False})
''',
 hidden='''import os
import tempfile
import unittest
from config.loader import ConfigError, load_config


class Acceptance(unittest.TestCase):
    def test_missing_file_returns_copy_of_defaults(self):
        defaults = {"a": 1}
        out = load_config("/nonexistent/devpilot-config.json", defaults)
        self.assertEqual(out, {"a": 1})
        self.assertIsNot(out, defaults)

    def test_malformed_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bad.json")
            with open(p, "w") as fh:
                fh.write("{not json")
            with self.assertRaises(ConfigError) as cm:
                load_config(p, {})
            self.assertIn(p, str(cm.exception))

    def test_defaults_not_mutated(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            with open(p, "w") as fh:
                fh.write('{"b": 2}')
            defaults = {"a": 1}
            self.assertEqual(load_config(p, defaults), {"a": 1, "b": 2})
            self.assertEqual(defaults, {"a": 1})
'''),
task(
 id="t08_retry_connection", category="exception_handling", difficulty="medium", pkg="netutil", module="retry",
 issue_title="fetch_with_retry never retries",
 issue_body="`fetch_with_retry(fn, retries=2)` should call `fn()` and, when it raises `ConnectionError`, call it again, up to `retries` additional times (so at most `retries + 1` calls). If every call fails, re-raise the last `ConnectionError`. Any other exception type must propagate immediately without a retry. Currently the first `ConnectionError` escapes.",
 criteria=["retries on ConnectionError up to `retries` extra times", "re-raises after exhausting retries", "other exceptions are not retried"],
 fixed='''def fetch_with_retry(fn, retries=2):
    """Call fn(); on ConnectionError retry up to `retries` more times, then re-raise."""
    attempt = 0
    while True:
        try:
            return fn()
        except ConnectionError:
            if attempt >= retries:
                raise
            attempt += 1
''',
 bugs=[('''    attempt = 0
    while True:
        try:
            return fn()
        except ConnectionError:
            if attempt >= retries:
                raise
            attempt += 1
''', '''    return fn()
''')],
 visible='''import unittest
from netutil.retry import fetch_with_retry


class FetchTests(unittest.TestCase):
    def test_success_first_try(self):
        self.assertEqual(fetch_with_retry(lambda: "ok"), "ok")

    def test_other_errors_propagate(self):
        def boom():
            raise ValueError("x")
        with self.assertRaises(ValueError):
            fetch_with_retry(boom)
''',
 hidden='''import unittest
from netutil.retry import fetch_with_retry


class Flaky:
    def __init__(self, failures, exc=ConnectionError):
        self.failures, self.calls, self.exc = failures, 0, exc

    def __call__(self):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc("down")
        return "ok"


class Acceptance(unittest.TestCase):
    def test_recovers(self):
        f = Flaky(2)
        self.assertEqual(fetch_with_retry(f, retries=3), "ok")
        self.assertEqual(f.calls, 3)

    def test_gives_up(self):
        f = Flaky(99)
        with self.assertRaises(ConnectionError):
            fetch_with_retry(f, retries=2)
        self.assertEqual(f.calls, 3)

    def test_zero_retries(self):
        f = Flaky(1)
        with self.assertRaises(ConnectionError):
            fetch_with_retry(f, retries=0)
        self.assertEqual(f.calls, 1)

    def test_other_exception_not_retried(self):
        f = Flaky(5, exc=ValueError)
        with self.assertRaises(ValueError):
            fetch_with_retry(f, retries=3)
        self.assertEqual(f.calls, 1)
'''),
task(
 id="t09_create_user_status", category="api_status_codes", difficulty="easy", pkg="api", module="handlers",
 issue_title="create_user returns 200 for every outcome",
 issue_body="`create_user(payload, store)` returns `(status, body)`. A successful creation must return `201` with the stored user, and a duplicate email must return `409` with an error body and leave the store unchanged. A missing/empty email already returns `400`. Both the created and duplicate cases currently return `200`.",
 criteria=["201 on creation", "409 on duplicate email, store unchanged", "400 on missing email still works"],
 fixed='''def create_user(payload, store):
    """Create a user. Returns (status_code, body)."""
    email = (payload or {}).get("email")
    if not email:
        return 400, {"error": "email is required"}
    if email in store:
        return 409, {"error": "user already exists"}
    store[email] = {"email": email, "name": payload.get("name", "")}
    return 201, store[email]
''',
 bugs=[('return 409, {"error"', 'return 200, {"error"'), ("return 201, store[email]", "return 200, store[email]")],
 visible='''import unittest
from api.handlers import create_user


class CreateUserTests(unittest.TestCase):
    def test_missing_email(self):
        self.assertEqual(create_user({}, {})[0], 400)

    def test_none_payload(self):
        self.assertEqual(create_user(None, {})[0], 400)
''',
 hidden='''import unittest
from api.handlers import create_user


class Acceptance(unittest.TestCase):
    def test_created(self):
        store = {}
        status, body = create_user({"email": "a@b.co", "name": "Ann"}, store)
        self.assertEqual(status, 201)
        self.assertEqual(body, {"email": "a@b.co", "name": "Ann"})
        self.assertIn("a@b.co", store)

    def test_duplicate(self):
        store = {"a@b.co": {"email": "a@b.co", "name": "Ann"}}
        status, body = create_user({"email": "a@b.co", "name": "Other"}, store)
        self.assertEqual(status, 409)
        self.assertIn("error", body)
        self.assertEqual(store["a@b.co"]["name"], "Ann")

    def test_default_name(self):
        self.assertEqual(create_user({"email": "x@y.zz"}, {})[1]["name"], "")
'''),
task(
 id="t10_get_item_status", category="api_status_codes", difficulty="medium", pkg="api", module="items",
 issue_title="get_item returns 500 for unknown and malformed ids",
 issue_body="`get_item(item_id, db)` returns `(status, body)`. An id that is not an integer (e.g. `'abc'` or `None`) must return `400`. An integer id that is not in `db` must return `404` with an error body. Genuine unexpected failures while reading the db must still return `500`. Right now every failure is a `500`.",
 criteria=["400 for non-integer ids", "404 for missing items", "500 only for unexpected errors", "existing items still return 200"],
 fixed='''def get_item(item_id, db):
    """Return (status_code, body) for GET /items/<id>."""
    try:
        key = int(item_id)
    except (TypeError, ValueError):
        return 400, {"error": "invalid id"}
    try:
        return 200, db[key]
    except KeyError:
        return 404, {"error": "not found"}
    except Exception:
        return 500, {"error": "internal error"}
''',
 bugs=[('''    try:
        key = int(item_id)
    except (TypeError, ValueError):
        return 400, {"error": "invalid id"}
    try:
        return 200, db[key]
    except KeyError:
        return 404, {"error": "not found"}
    except Exception:
        return 500, {"error": "internal error"}
''', '''    try:
        return 200, db[int(item_id)]
    except Exception:
        return 500, {"error": "internal error"}
''')],
 visible='''import unittest
from api.items import get_item


class GetItemTests(unittest.TestCase):
    def test_found(self):
        self.assertEqual(get_item(1, {1: {"name": "pen"}}), (200, {"name": "pen"}))

    def test_found_string_id(self):
        self.assertEqual(get_item("1", {1: {"name": "pen"}})[0], 200)
''',
 hidden='''import unittest
from api.items import get_item


class BrokenDB:
    def __getitem__(self, key):
        raise RuntimeError("storage offline")


class Acceptance(unittest.TestCase):
    def test_invalid_id(self):
        for bad in ["abc", None, "1.5"]:
            self.assertEqual(get_item(bad, {})[0], 400, bad)

    def test_not_found(self):
        status, body = get_item(42, {1: {}})
        self.assertEqual(status, 404)
        self.assertIn("error", body)

    def test_unexpected_error_is_500(self):
        self.assertEqual(get_item(1, BrokenDB())[0], 500)
'''),
task(
 id="t11_flatten_nested", category="data_transformation", difficulty="medium", pkg="datautil", module="flatten",
 issue_title="flatten only handles two levels of nesting",
 issue_body="`flatten({'a': {'b': {'c': 1}}})` should return `{'a.b.c': 1}` but returns `{'a.b': {'c': 1}}`. Nested dicts at any depth must be flattened, joining keys with `sep` (default `'.'`). Non-dict values such as lists are kept as-is. Empty nested dicts produce no keys.",
 criteria=["arbitrary depth is flattened", "custom separator is honoured", "non-dict values are untouched"],
 fixed='''def flatten(data, sep="."):
    """Flatten nested dicts into a single level using `sep` between keys."""
    flat = {}
    for key, value in data.items():
        if isinstance(value, dict):
            for sub_key, sub_value in flatten(value, sep).items():
                flat[f"{key}{sep}{sub_key}"] = sub_value
        else:
            flat[key] = value
    return flat
''',
 bugs=[("in flatten(value, sep).items():", "in value.items():")],
 visible='''import unittest
from datautil.flatten import flatten


class FlattenTests(unittest.TestCase):
    def test_flat(self):
        self.assertEqual(flatten({"a": 1, "b": 2}), {"a": 1, "b": 2})

    def test_one_level(self):
        self.assertEqual(flatten({"a": {"b": 1}}), {"a.b": 1})
''',
 hidden='''import unittest
from datautil.flatten import flatten


class Acceptance(unittest.TestCase):
    def test_deep(self):
        self.assertEqual(flatten({"a": {"b": {"c": 1, "d": 2}}, "e": 3}), {"a.b.c": 1, "a.b.d": 2, "e": 3})

    def test_separator(self):
        self.assertEqual(flatten({"a": {"b": {"c": 1}}}, sep="/"), {"a/b/c": 1})

    def test_lists_untouched_and_empty_dict(self):
        self.assertEqual(flatten({"a": {"b": [1, 2]}, "z": {}}), {"a.b": [1, 2]})
'''),
task(
 id="t12_phone_normalisation", category="data_transformation", difficulty="medium", pkg="contacts", module="phones",
 issue_title="normalize_phone mangles 11-digit numbers and accepts short ones",
 issue_body="`normalize_phone(raw)` converts North American numbers to E.164 (`+1XXXXXXXXXX`). Ignore all non-digits. A 10-digit number gets the `+1` prefix. An 11-digit number is valid only if it starts with `1` (that `1` is the country code, not repeated). Anything else raises `ValueError`. Today `'1-415-555-2671'` becomes `+114155552671` and `'555-2671'` is accepted.",
 criteria=["11 digits starting with 1 -> +1XXXXXXXXXX", "'+1 415 555 2671' works", "wrong digit counts raise ValueError"],
 fixed='''import re


def normalize_phone(raw):
    """Normalise a North American phone number to E.164 (+1XXXXXXXXXX)."""
    digits = re.sub(r"\\D", "", raw)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        raise ValueError(f"invalid phone number: {raw!r}")
    return "+1" + digits
''',
 bugs=[('''    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        raise ValueError(f"invalid phone number: {raw!r}")
''', '')],
 visible='''import unittest
from contacts.phones import normalize_phone


class NormalizePhoneTests(unittest.TestCase):
    def test_formatted_ten_digits(self):
        self.assertEqual(normalize_phone("(415) 555-2671"), "+14155552671")

    def test_plain_ten_digits(self):
        self.assertEqual(normalize_phone("4155552671"), "+14155552671")
''',
 hidden='''import unittest
from contacts.phones import normalize_phone


class Acceptance(unittest.TestCase):
    def test_country_code_not_duplicated(self):
        for raw in ["1-415-555-2671", "14155552671", "+1 415 555 2671"]:
            self.assertEqual(normalize_phone(raw), "+14155552671", raw)

    def test_too_short(self):
        for raw in ["555-2671", "", "abc"]:
            with self.assertRaises(ValueError):
                normalize_phone(raw)

    def test_eleven_digits_not_starting_with_one(self):
        with self.assertRaises(ValueError):
            normalize_phone("24155552671")
'''),
task(
 id="t13_shipping_tiers", category="boundary_conditions", difficulty="easy", pkg="shop", module="shipping",
 issue_title="shipping_cost charges the wrong tier at exact weight limits",
 issue_body="Tiers are inclusive at the top: up to and including 1 kg costs 5.0, up to and including 5 kg costs 10.0, up to and including 20 kg costs 25.0. Over 20 kg raises `ValueError`, as does a weight of 0 or less. A parcel of exactly 1 kg is currently billed at the 5 kg rate.",
 criteria=["1, 5 and 20 kg fall in the lower tier", "just over 20 kg raises ValueError", "0 raises ValueError"],
 fixed='''def shipping_cost(weight_kg):
    """Shipping tiers: <=1kg 5.00, <=5kg 10.00, <=20kg 25.00. Heavier or non-positive weights are invalid."""
    if weight_kg <= 0:
        raise ValueError("weight must be positive")
    if weight_kg <= 1:
        return 5.0
    if weight_kg <= 5:
        return 10.0
    if weight_kg <= 20:
        return 25.0
    raise ValueError("parcel too heavy")
''',
 bugs=[("if weight_kg <= 1:", "if weight_kg < 1:"), ("if weight_kg <= 5:", "if weight_kg < 5:"), ("if weight_kg <= 20:", "if weight_kg < 20:")],
 visible='''import unittest
from shop.shipping import shipping_cost


class ShippingTests(unittest.TestCase):
    def test_mid_tiers(self):
        self.assertEqual(shipping_cost(0.5), 5.0)
        self.assertEqual(shipping_cost(3), 10.0)
        self.assertEqual(shipping_cost(10), 25.0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            shipping_cost(-1)
        with self.assertRaises(ValueError):
            shipping_cost(25)
''',
 hidden='''import unittest
from shop.shipping import shipping_cost


class Acceptance(unittest.TestCase):
    def test_upper_bounds_inclusive(self):
        self.assertEqual(shipping_cost(1), 5.0)
        self.assertEqual(shipping_cost(5), 10.0)
        self.assertEqual(shipping_cost(20), 25.0)

    def test_just_over_each_bound(self):
        self.assertEqual(shipping_cost(1.01), 10.0)
        self.assertEqual(shipping_cost(5.01), 25.0)
        with self.assertRaises(ValueError):
            shipping_cost(20.01)

    def test_zero(self):
        with self.assertRaises(ValueError):
            shipping_cost(0)
'''),
task(
 id="t14_days_in_month", category="boundary_conditions", difficulty="medium", pkg="calendar_utils", module="dates",
 issue_title="days_in_month treats 1900 and 2100 as leap years and accepts month 13",
 issue_body="Gregorian leap years: divisible by 4, except century years, which must be divisible by 400 (1900 and 2100 are NOT leap; 2000 and 2400 are). `days_in_month(1900, 2)` must be 28. Months outside 1-12 must raise `ValueError` (`days_in_month(2024, 13)` currently returns 31).",
 criteria=["century years follow the 400 rule", "invalid months raise ValueError", "normal years unaffected"],
 fixed='''def is_leap_year(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year, month):
    """Number of days in a Gregorian calendar month."""
    if not 1 <= month <= 12:
        raise ValueError("month must be 1-12")
    if month == 2:
        return 29 if is_leap_year(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31
''',
 bugs=[("    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)\n", "    return year % 4 == 0\n"),
       ('    if not 1 <= month <= 12:\n        raise ValueError("month must be 1-12")\n', "")],
 visible='''import unittest
from calendar_utils.dates import days_in_month


class DaysInMonthTests(unittest.TestCase):
    def test_common(self):
        self.assertEqual(days_in_month(2023, 2), 28)
        self.assertEqual(days_in_month(2024, 2), 29)
        self.assertEqual(days_in_month(2024, 1), 31)
        self.assertEqual(days_in_month(2024, 4), 30)
''',
 hidden='''import unittest
from calendar_utils.dates import days_in_month


class Acceptance(unittest.TestCase):
    def test_century_non_leap(self):
        self.assertEqual(days_in_month(1900, 2), 28)
        self.assertEqual(days_in_month(2100, 2), 28)

    def test_century_leap(self):
        self.assertEqual(days_in_month(2000, 2), 29)
        self.assertEqual(days_in_month(2400, 2), 29)

    def test_invalid_month(self):
        for m in [0, 13, -1]:
            with self.assertRaises(ValueError):
                days_in_month(2024, m)
'''),
task(
 id="t15_display_name_nulls", category="null_checks", difficulty="easy", pkg="users", module="profile",
 issue_title="display_name crashes when optional profile fields are missing or None",
 issue_body="`display_name(user)` returns the nickname if it is set (non-blank), otherwise `'First Last'` built from whichever of `first`/`last` are present and non-blank, otherwise `'Anonymous'`. `user` may be `None` or `{}`, and any key may be missing or `None`. Today a missing `nickname` key raises `KeyError` and `None` names render as `'None None'`.",
 criteria=["missing keys do not raise", "None values are ignored", "falls back to 'Anonymous'"],
 fixed='''def display_name(user):
    """Nickname if set, else 'First Last', else 'Anonymous'."""
    if not user:
        return "Anonymous"
    nickname = (user.get("nickname") or "").strip()
    if nickname:
        return nickname
    parts = [p.strip() for p in (user.get("first"), user.get("last")) if p and p.strip()]
    return " ".join(parts) or "Anonymous"
''',
 bugs=[('''    if not user:
        return "Anonymous"
    nickname = (user.get("nickname") or "").strip()
    if nickname:
        return nickname
    parts = [p.strip() for p in (user.get("first"), user.get("last")) if p and p.strip()]
    return " ".join(parts) or "Anonymous"
''', '''    if user["nickname"]:
        return user["nickname"]
    return f"{user['first']} {user['last']}".strip()
''')],
 visible='''import unittest
from users.profile import display_name


class DisplayNameTests(unittest.TestCase):
    def test_nickname(self):
        self.assertEqual(display_name({"nickname": "Sam", "first": "Samuel", "last": "Jones"}), "Sam")

    def test_full_name(self):
        self.assertEqual(display_name({"nickname": "", "first": "Ada", "last": "Lovelace"}), "Ada Lovelace")
''',
 hidden='''import unittest
from users.profile import display_name


class Acceptance(unittest.TestCase):
    def test_missing_keys(self):
        self.assertEqual(display_name({"first": "Ada"}), "Ada")
        self.assertEqual(display_name({"last": "Lovelace"}), "Lovelace")

    def test_none_values(self):
        self.assertEqual(display_name({"nickname": None, "first": None, "last": "Bo"}), "Bo")
        self.assertEqual(display_name({"nickname": None, "first": None, "last": None}), "Anonymous")

    def test_blank_nickname(self):
        self.assertEqual(display_name({"nickname": "   ", "first": "Ada", "last": "L"}), "Ada L")

    def test_no_user(self):
        self.assertEqual(display_name(None), "Anonymous")
        self.assertEqual(display_name({}), "Anonymous")
'''),
task(
 id="t16_nested_lookup", category="null_checks", difficulty="medium", pkg="settings", module="lookup",
 issue_title="get_nested raises on non-dict intermediates and discards falsy values",
 issue_body="`get_nested(data, 'a.b.c', default=None)` walks a dotted path through nested dicts. If any step is missing, or an intermediate value is not a dict (a string, list, None, ...), it must return `default` instead of raising. A value that exists but is falsy (`0`, `False`, `''`) must be returned as-is, not replaced by `default`.",
 criteria=["non-dict intermediate returns default", "falsy stored values are returned", "missing keys return default"],
 fixed='''def get_nested(data, path, default=None):
    """Look up a dotted path such as 'db.pool.size'; return `default` when any step is missing."""
    current = data
    for key in path.split("."):
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current
''',
 bugs=[('''    for key in path.split("."):
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current
''', '''    for key in path.split("."):
        current = current.get(key)
        if current is None:
            return default
    return current or default
''')],
 visible='''import unittest
from settings.lookup import get_nested


class GetNestedTests(unittest.TestCase):
    def test_found(self):
        self.assertEqual(get_nested({"a": {"b": 5}}, "a.b"), 5)

    def test_missing_returns_default(self):
        self.assertEqual(get_nested({"a": 1}, "x", "d"), "d")
''',
 hidden='''import unittest
from settings.lookup import get_nested


class Acceptance(unittest.TestCase):
    def test_non_dict_intermediate(self):
        self.assertEqual(get_nested({"a": "text"}, "a.b", "d"), "d")
        self.assertEqual(get_nested({"a": [1, 2]}, "a.b", "d"), "d")
        self.assertEqual(get_nested({"a": None}, "a.b", "d"), "d")

    def test_falsy_values_preserved(self):
        self.assertEqual(get_nested({"a": {"n": 0}}, "a.n", 99), 0)
        self.assertIs(get_nested({"a": {"f": False}}, "a.f", True), False)
        self.assertEqual(get_nested({"a": {"s": ""}}, "a.s", "d"), "")

    def test_missing_deep(self):
        self.assertEqual(get_nested({"a": {}}, "a.b.c", "d"), "d")
'''),
task(
 id="t17_product_price_filter", category="filtering", difficulty="easy", pkg="inventory", module="filters",
 issue_title="filter_products ignores max_price=0 and excludes products priced exactly at max_price",
 issue_body="`filter_products(products, min_price=None, max_price=None, in_stock_only=False)` filters product dicts. Price bounds are inclusive on both ends and `0` is a valid bound (`max_price=0` keeps only free products). `None` means no bound. Currently `max_price=0` is treated as 'no limit' and a product priced exactly at `max_price` is dropped.",
 criteria=["max_price is inclusive", "max_price=0 is honoured", "other filters unchanged"],
 fixed='''def filter_products(products, min_price=None, max_price=None, in_stock_only=False):
    """Filter product dicts; price bounds are inclusive and 0 is a valid bound."""
    result = []
    for p in products:
        if min_price is not None and p["price"] < min_price:
            continue
        if max_price is not None and p["price"] > max_price:
            continue
        if in_stock_only and not p.get("in_stock", False):
            continue
        result.append(p)
    return result
''',
 bugs=[('if max_price is not None and p["price"] > max_price:', 'if max_price and p["price"] >= max_price:')],
 visible='''import unittest
from inventory.filters import filter_products

ITEMS = [{"id": 1, "price": 5, "in_stock": True}, {"id": 2, "price": 15, "in_stock": False}]


class FilterTests(unittest.TestCase):
    def test_no_filters(self):
        self.assertEqual(filter_products(ITEMS), ITEMS)

    def test_min_price(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, min_price=10)], [2])

    def test_in_stock(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, in_stock_only=True)], [1])
''',
 hidden='''import unittest
from inventory.filters import filter_products

ITEMS = [{"id": 1, "price": 0}, {"id": 2, "price": 10}, {"id": 3, "price": 20}]


class Acceptance(unittest.TestCase):
    def test_max_inclusive(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, max_price=10)], [1, 2])

    def test_max_zero(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, max_price=0)], [1])

    def test_range_inclusive(self):
        self.assertEqual([p["id"] for p in filter_products(ITEMS, min_price=10, max_price=20)], [2, 3])
'''),
task(
 id="t18_log_filtering", category="filtering", difficulty="medium", pkg="logs", module="search",
 issue_title="filter_logs level filter is exact-match and text search is case-sensitive",
 issue_body="`filter_logs(entries, level=None, since=None, contains=None)` filters dicts with `ts`, `level` and `msg`. `level` is a MINIMUM severity (DEBUG < INFO < WARNING < ERROR), so `level='WARNING'` returns WARNING and ERROR entries. `contains` is a case-insensitive substring match on `msg`. `since` keeps entries whose `ts` is >= since (ISO strings compare lexicographically).",
 criteria=["level means minimum severity", "contains is case-insensitive", "filters combine"],
 fixed='''LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}


def filter_logs(entries, level=None, since=None, contains=None):
    """Filter log dicts {'ts','level','msg'}: `level` is a minimum severity, `contains` is case-insensitive."""
    result = []
    for e in entries:
        if level is not None and LEVELS[e["level"]] < LEVELS[level]:
            continue
        if since is not None and e["ts"] < since:
            continue
        if contains is not None and contains.lower() not in e["msg"].lower():
            continue
        result.append(e)
    return result
''',
 bugs=[('if level is not None and LEVELS[e["level"]] < LEVELS[level]:', 'if level is not None and e["level"] != level:'),
       ('contains.lower() not in e["msg"].lower()', 'contains not in e["msg"]')],
 visible='''import unittest
from logs.search import filter_logs

E = [
    {"ts": "2026-01-01T10:00", "level": "INFO", "msg": "started"},
    {"ts": "2026-01-01T11:00", "level": "ERROR", "msg": "crashed"},
]


class FilterLogsTests(unittest.TestCase):
    def test_no_filters(self):
        self.assertEqual(filter_logs(E), E)

    def test_since(self):
        self.assertEqual(filter_logs(E, since="2026-01-01T10:30"), [E[1]])
''',
 hidden='''import unittest
from logs.search import filter_logs

E = [
    {"ts": "1", "level": "DEBUG", "msg": "cache warm"},
    {"ts": "2", "level": "INFO", "msg": "request ok"},
    {"ts": "3", "level": "WARNING", "msg": "Slow Timeout risk"},
    {"ts": "4", "level": "ERROR", "msg": "db TIMEOUT"},
]


class Acceptance(unittest.TestCase):
    def test_minimum_level(self):
        self.assertEqual([e["ts"] for e in filter_logs(E, level="WARNING")], ["3", "4"])
        self.assertEqual([e["ts"] for e in filter_logs(E, level="DEBUG")], ["1", "2", "3", "4"])

    def test_case_insensitive_contains(self):
        self.assertEqual([e["ts"] for e in filter_logs(E, contains="timeout")], ["3", "4"])
        self.assertEqual([e["ts"] for e in filter_logs(E, contains="TIMEOUT")], ["3", "4"])

    def test_combined(self):
        self.assertEqual([e["ts"] for e in filter_logs(E, level="ERROR", contains="timeout", since="4")], ["4"])
'''),
task(
 id="t19_order_total_discount", category="business_logic", difficulty="hard", pkg="orders", module="pricing",
 issue_title="order_total applies tax and the free-shipping rule to the pre-discount subtotal",
 issue_body="The coupon `SAVE10` takes 10% off the item subtotal. Tax (8%) must be charged on the DISCOUNTED amount, and shipping (5.99) is free only when the DISCOUNTED subtotal is at least 50. Currently both use the undiscounted subtotal, so customers are over-taxed and get free shipping they should not. Totals are rounded half-up to cents and returned as `Decimal`. An empty order totals `Decimal('0.00')`.",
 criteria=["tax computed after the coupon", "free-shipping threshold uses the discounted subtotal", "rounding unchanged"],
 fixed='''from decimal import Decimal, ROUND_HALF_UP

TAX_RATE = Decimal("0.08")
FREE_SHIPPING_THRESHOLD = Decimal("50")
SHIPPING = Decimal("5.99")


def order_total(items, coupon=None):
    """Total = (subtotal - coupon) + 8% tax on the discounted amount + shipping.

    SAVE10 gives 10% off. Shipping is free when the DISCOUNTED subtotal is >= 50.
    """
    if not items:
        return Decimal("0.00")
    subtotal = sum((Decimal(str(i["price"])) * i["qty"] for i in items), Decimal("0"))
    discount = subtotal * Decimal("0.10") if coupon == "SAVE10" else Decimal("0")
    net = subtotal - discount
    shipping = Decimal("0") if net >= FREE_SHIPPING_THRESHOLD else SHIPPING
    total = net + net * TAX_RATE + shipping
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
''',
 bugs=[('shipping = Decimal("0") if net >= FREE_SHIPPING_THRESHOLD', 'shipping = Decimal("0") if subtotal >= FREE_SHIPPING_THRESHOLD'),
       ("total = net + net * TAX_RATE + shipping", "total = net + subtotal * TAX_RATE + shipping")],
 visible='''import unittest
from decimal import Decimal
from orders.pricing import order_total


class OrderTotalTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(order_total([]), Decimal("0.00"))

    def test_no_coupon(self):
        self.assertEqual(order_total([{"price": 10, "qty": 3}]), Decimal("38.39"))

    def test_free_shipping_without_coupon(self):
        self.assertEqual(order_total([{"price": 25, "qty": 2}]), Decimal("54.00"))
''',
 hidden='''import unittest
from decimal import Decimal
from orders.pricing import order_total


class Acceptance(unittest.TestCase):
    def test_tax_on_discounted_amount(self):
        self.assertEqual(order_total([{"price": 30, "qty": 2}], "SAVE10"), Decimal("58.32"))

    def test_shipping_threshold_uses_discounted_subtotal(self):
        self.assertEqual(order_total([{"price": 55, "qty": 1}], "SAVE10"), Decimal("59.45"))

    def test_unknown_coupon_ignored(self):
        self.assertEqual(order_total([{"price": 10, "qty": 3}], "BOGUS"), Decimal("38.39"))
'''),
task(
 id="t20_loyalty_points", category="business_logic", difficulty="hard", pkg="loyalty", module="points",
 issue_title="points_for_purchase applies the 200+ bonus after the tier multiplier and rounds instead of flooring",
 issue_body="Points = whole dollars spent (floor of the amount). Purchases of 200 or more add a 50-point bonus BEFORE the tier multiplier is applied. Then multiply by the tier multiplier (bronze 1, silver 1.25, gold 1.5, platinum 2) and FLOOR the result. Unknown tiers raise `ValueError`. Example: gold, 200 spent -> (200 + 50) * 1.5 = 375, but we return 350; silver, 99.99 spent -> 123, but we return 124.",
 criteria=["bonus applied before multiplier", "result floored not rounded", "unknown tier raises ValueError"],
 fixed='''import math
from fractions import Fraction

MULTIPLIERS = {"bronze": Fraction(1), "silver": Fraction(5, 4), "gold": Fraction(3, 2), "platinum": Fraction(2)}


def points_for_purchase(amount, tier):
    """1 point per whole dollar; +50 for purchases of 200 or more; then the tier multiplier; floor the result."""
    if tier not in MULTIPLIERS:
        raise ValueError(f"unknown tier: {tier}")
    points = math.floor(amount)
    if amount >= 200:
        points += 50
    return math.floor(points * MULTIPLIERS[tier])
''',
 bugs=[('''    points = math.floor(amount)
    if amount >= 200:
        points += 50
    return math.floor(points * MULTIPLIERS[tier])
''', '''    points = round(math.floor(amount) * MULTIPLIERS[tier])
    if amount >= 200:
        points += 50
    return points
''')],
 visible='''import unittest
from loyalty.points import points_for_purchase


class PointsTests(unittest.TestCase):
    def test_bronze(self):
        self.assertEqual(points_for_purchase(10, "bronze"), 10)

    def test_bronze_with_bonus(self):
        self.assertEqual(points_for_purchase(250, "bronze"), 300)

    def test_unknown_tier(self):
        with self.assertRaises(ValueError):
            points_for_purchase(10, "diamond")
''',
 hidden='''import unittest
from loyalty.points import points_for_purchase


class Acceptance(unittest.TestCase):
    def test_bonus_before_multiplier(self):
        self.assertEqual(points_for_purchase(200, "gold"), 375)
        self.assertEqual(points_for_purchase(300, "platinum"), 700)

    def test_floor_not_round(self):
        self.assertEqual(points_for_purchase(99.99, "silver"), 123)
        self.assertEqual(points_for_purchase(10.5, "gold"), 15)

    def test_just_below_bonus(self):
        self.assertEqual(points_for_purchase(199.99, "platinum"), 398)
'''),
]
