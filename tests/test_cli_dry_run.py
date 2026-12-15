import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tracereplay import cli


def ok_sender(trace, attempt):
    return True, 200, "ok"


class DryRunTest(unittest.TestCase):
    def test_no_database_file_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "failures.jsonl"
            log.write_text('{"trace_id": "a", "method": "get", "url": "http://x"}\n', encoding="utf-8")
            db = Path(tmp) / "runs.sqlite3"
            buffer = StringIO()
            with redirect_stdout(buffer):
                code = cli.main([str(log), "--dry-run", "--db", str(db)], sender=ok_sender)
            self.assertEqual(code, 0)
            self.assertFalse(db.exists())


if __name__ == "__main__":
    unittest.main()
