#!/usr/bin/env python3
"""Offline tests for plausible.py.

Run from the skill directory:

    python3 scripts/tests/test_plausible.py

A stub ClickHouse HTTP server records each request and returns a canned
body, so nothing here needs a real database.
"""

import contextlib
import importlib.util
import io
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "plausible", os.path.join(HERE, "..", "plausible.py"))
plausible = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plausible)


class StubClickHouse(BaseHTTPRequestHandler):
    requests = []
    body = "0\n"

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        StubClickHouse.requests.append({
            "path": self.path,
            "sql": self.rfile.read(length).decode("utf-8"),
            "db": self.headers.get("X-ClickHouse-Database"),
        })
        data = StubClickHouse.body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


def run(*argv):
    """Run plausible.main() with argv. Returns (code, stdout, message, request).

    code is 0 on success, or whatever sys.exit was given. Plausible exits
    with a message string on failure, which becomes `message`."""
    StubClickHouse.requests.clear()
    out = io.StringIO()
    code, message = 0, ""
    argv = ["--url", run.url, *argv]
    with contextlib.redirect_stdout(out):
        old = sys.argv
        sys.argv = ["plausible.py", *argv]
        try:
            plausible.main()
        except SystemExit as exc:
            code = 0 if exc.code is None else exc.code
            if isinstance(exc.code, str):
                message = exc.code
        finally:
            sys.argv = old
    request = StubClickHouse.requests[-1] if StubClickHouse.requests else None
    return code, out.getvalue(), message, request


class PlausibleTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), StubClickHouse)
        run.url = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        StubClickHouse.body = "0\n"

    # --- verify --minutes ---

    def test_verify_defaults_to_a_five_minute_window(self):
        code, _, message, request = run("verify", "--hostname", "example.com")
        self.assertIn("INTERVAL 5 MINUTE", request["sql"])
        self.assertIn("last 5 minutes", message)

    def test_verify_minutes_widens_the_window(self):
        StubClickHouse.body = "3\n"
        code, out, _, request = run("verify", "--hostname", "example.com",
                                    "--minutes", "120")
        self.assertEqual(code, 0)
        self.assertIn("INTERVAL 120 MINUTE", request["sql"])
        self.assertIn("last 120 minutes", out)

    def test_verify_failure_names_the_flag(self):
        _, _, message, _ = run("verify", "--hostname", "example.com")
        self.assertIn("--minutes", message)

    def test_verify_rejects_a_non_numeric_window(self):
        code, _, _, request = run("verify", "--hostname", "example.com",
                                  "--minutes", "soon")
        self.assertNotEqual(code, 0)
        self.assertIsNone(request)

    # --- --db reaches every subcommand ---

    def test_raw_gets_the_default_database(self):
        run("raw", "SELECT count() FROM events_v2")
        self.assertEqual(StubClickHouse.requests[-1]["db"],
                         "plausible_events_db")

    def test_raw_gets_the_database_flag(self):
        run("--db", "other_db", "raw", "SELECT count() FROM events_v2")
        self.assertEqual(StubClickHouse.requests[-1]["db"], "other_db")

    def test_default_database_is_not_sticky_between_calls(self):
        run("--db", "other_db", "raw", "SELECT 1")
        run("raw", "SELECT 1")
        self.assertEqual(StubClickHouse.requests[-1]["db"],
                         "plausible_events_db")

    def test_database_comes_from_the_environment(self):
        os.environ["PLAUSIBLE_CH_DB"] = "env_db"
        try:
            run("raw", "SELECT 1")
        finally:
            del os.environ["PLAUSIBLE_CH_DB"]
        self.assertEqual(StubClickHouse.requests[-1]["db"], "env_db")

    def test_built_in_query_still_qualifies_its_table(self):
        run("referrers", "--hostname", "example.com")
        self.assertIn("FROM plausible_events_db.events_v2",
                      StubClickHouse.requests[-1]["sql"])

    # --- the read-only guard still holds ---

    def test_raw_refuses_writes_without_sending_them(self):
        _, _, message, request = run("raw", "DELETE FROM events_v2")
        self.assertIn("Refusing statement", message)
        self.assertIsNone(request)


if __name__ == "__main__":
    unittest.main(verbosity=2)
