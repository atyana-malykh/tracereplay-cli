"""Command line entry point for the trace replayer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .replay import Sender, TraceFormatError, iter_traces, replay
from .store import connect, save, summary


def http_sender(trace, attempt: int) -> tuple[bool, int | None, str]:
    """Offline default: no transport is wired in yet, so every try fails."""
    return False, None, "transport unavailable"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tracereplay",
        description="Replay failed HTTP traces with a capped retry budget.",
    )
    parser.add_argument("log", type=Path, help="JSONL file holding the failed traces")
    parser.add_argument("--max-retries", type=int, default=2, help="attempts per trace")
    parser.add_argument("--db", type=Path, default=Path("tracereplay.sqlite3"))
    parser.add_argument("--dry-run", action="store_true", help="skip the database write")
    return parser


def main(argv=None, sender: Sender = http_sender) -> int:
    args = build_parser().parse_args(argv)
    if args.max_retries < 0:
        print("max-retries must be >= 0", file=sys.stderr)
        return 2
    try:
        traces = list(iter_traces(args.log))
    except FileNotFoundError:
        print(f"no such log: {args.log}", file=sys.stderr)
        return 2
    except TraceFormatError as exc:
        print(f"bad trace: {exc}", file=sys.stderr)
        return 2
    outcomes = replay(traces, args.max_retries, sender)
    report = {
        "traces": len(traces),
        "attempts": len(outcomes),
        "recovered": sum(1 for item in outcomes if item.ok),
    }
    if not args.dry_run:
        conn = connect(args.db)
        try:
            save(conn, outcomes)
            report.update(summary(conn))
        finally:
            conn.close()
    print(json.dumps(report, sort_keys=True))
    return 0 if all(item.ok for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
