"""API health tests. Need FastAPI; they are skipped (not silently passed) when it is not installed."""
import os
import unittest

try:
    from fastapi.testclient import TestClient
    from app.core.config import get_settings
    from app.main import app
    HAVE_FASTAPI = True
except ImportError:
    HAVE_FASTAPI = False

PG_URL = os.getenv("DEVPILOT_TEST_DATABASE_URL", "")


@unittest.skipUnless(HAVE_FASTAPI, "fastapi / pydantic-settings not installed")
class HealthTests(unittest.TestCase):
    def setUp(self):
        get_settings.cache_clear()
        self.client = TestClient(app)

    def tearDown(self):
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()

    def test_liveness(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_db_unreachable_is_503_without_leaking_the_url(self):
        os.environ["DATABASE_URL"] = "postgresql://nobody:secretpw@127.0.0.1:1/none"
        get_settings.cache_clear()
        r = self.client.get("/health/db")
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("secretpw", r.text)

    def test_llm_health_503_without_key(self):
        os.environ["GEMINI_API_KEY"] = ""
        get_settings.cache_clear()
        self.assertEqual(self.client.get("/health/llm").status_code, 503)

    @unittest.skipUnless(PG_URL, "DEVPILOT_TEST_DATABASE_URL not set")
    def test_real_db_and_pgvector(self):
        os.environ["DATABASE_URL"] = PG_URL
        get_settings.cache_clear()
        self.assertEqual(self.client.get("/health/db").status_code, 200)
        self.assertEqual(self.client.get("/health/vector").status_code, 200)

    @unittest.skipUnless(os.getenv("GEMINI_API_KEY"), "GEMINI_API_KEY not set")
    def test_real_gemini_call(self):
        get_settings.cache_clear()
        r = self.client.get("/health/llm")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["reply"])


if __name__ == "__main__":
    unittest.main()
