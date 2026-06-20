import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tracereplay import cli
from tracereplay.replay import (
    Trace,
    TraceFormatError,
    iter_traces,
    parse_trace,
    replay,
    retry_budget,
)
from tracereplay.store import connect, save, summary


def make_sender(fail_first: int = 1):
    calls = []

    def sender(trace, attempt):
        calls.append((trace.trace_id, attempt))
        ok = attempt > fail_first
        return ok, 200 if ok else 503, "ok" if ok else "boom"

    return sender, calls


class ParseTraceTest(unittest.TestCase):
    def test_method_is_uppercased(self):
        trace = parse_trace({"trace_id": "a", "method": "post", "url": "http://x"})
        self.assertEqual(trace.method, "POST")

    def test_headers_are_stringified(self):
        trace = parse_trace(
            {"trace_id": "a", "method": "get", "url": "http://x", "headers": {"x-retry": 2}}
        )
        self.assertEqual(trace.headers, {"x-retry": "2"})

    def test_body_object_is_encoded(self):
        trace = parse_trace(
            {"trace_id": "a", "method": "get", "url": "http://x", "body": {"n": 1}}
        )
        self.assertEqual(json.loads(trace.body), {"n": 1})

    def test_missing_url_raises(self):
        with self.assertRaises(TraceFormatError):
            parse_trace({"trace_id": "a", "method": "get"}, 4)

    def test_negative_attempts_raise(self):
        with self.assertRaises(TraceFormatError):
            parse_trace({"trace_id": "a", "method": "get", "url": "http://x", "attempts": -1})


class IterTracesTest(unittest.TestCase):
    def test_blank_lines_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failures.jsonl"
            path.write_text('{"trace_id": "a", "method": "get", "url": "http://x"}\n\n', encoding="utf-8")
            self.assertEqual([trace.trace_id for trace in iter_traces(path)], ["a"])

    def test_broken_json_names_the_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failures.jsonl"
            path.write_text("{not json}\n", encoding="utf-8")
            with self.assertRaises(TraceFormatError) as ctx:
                list(iter_traces(path))
            self.assertIn("line 1", str(ctx.exception))


class RetryBudgetTest(unittest.TestCase):
    def test_budget_shrinks_with_attempts(self):
        trace = Trace("a", "GET", "http://x", attempts=1)
        self.assertEqual(retry_budget(trace, 2), 1)

    def test_budget_never_goes_negative(self):
        trace = Trace("a", "GET", "http://x", attempts=5)
        self.assertEqual(retry_budget(trace, 2), 0)

    def test_negative_cap_is_rejected(self):
        with self.assertRaises(ValueError):
            retry_budget(Trace("a", "GET", "http://x"), -1)


class ReplayTest(unittest.TestCase):
    def test_stops_after_first_success(self):
        sender, calls = make_sender(fail_first=1)
        outcomes = replay([Trace("a", "GET", "http://x")], 3, sender)
        self.assertEqual(calls, [("a", 1), ("a", 2)])
        self.assertTrue(outcomes[-1].ok)

    def test_cap_limits_attempts(self):
        sender, calls = make_sender(fail_first=99)
        outcomes = replay([Trace("a", "GET", "http://x")], 2, sender)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(outcomes), 2)
        self.assertFalse(outcomes[-1].ok)


class StoreTest(unittest.TestCase):
    def test_rows_round_trip(self):
        sender, _ = make_sender(fail_first=0)
        outcomes = replay([Trace("a", "GET", "http://x")], 1, sender)
        with tempfile.TemporaryDirectory() as tmp:
            conn = connect(Path(tmp) / "runs.sqlite3")
            try:
                self.assertEqual(save(conn, outcomes), 1)
                self.assertEqual(save(conn, outcomes), 1)
                self.assertEqual(summary(conn), {"attempts": 1, "recovered": 1, "failed": 0})
            finally:
                conn.close()


class CliTest(unittest.TestCase):
    def test_dry_run_prints_report(self):
        sender, _ = make_sender(fail_first=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "failures.jsonl"
            path.write_text('{"trace_id": "a", "method": "get", "url": "http://x"}\n', encoding="utf-8")
            buffer = StringIO()
            with redirect_stdout(buffer):
                code = cli.main([str(path), "--max-retries", "1", "--dry-run"], sender=sender)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["attempts"], 1)

    def test_missing_log_exits_two(self):
        self.assertEqual(cli.main(["/nonexistent/traces.jsonl"]), 2)


if __name__ == "__main__":
    unittest.main()
