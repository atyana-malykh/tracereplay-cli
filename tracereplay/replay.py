"""Parse JSONL traces and replay them with a capped retry budget."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator


class TraceFormatError(ValueError):
    """Raised when a JSONL line cannot be turned into a trace."""


@dataclass(frozen=True)
class Trace:
    trace_id: str
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: str | None = None
    attempts: int = 0


@dataclass(frozen=True)
class Outcome:
    trace_id: str
    attempt: int
    ok: bool
    status: int | None
    detail: str


Sender = Callable[[Trace, int], tuple[bool, int | None, str]]


def _require(raw: dict, key: str, lineno: int):
    if key not in raw or raw[key] in (None, ""):
        raise TraceFormatError(f"line {lineno}: missing {key!r}")
    return raw[key]


def parse_trace(raw: dict, lineno: int = 0) -> Trace:
    """Turn one decoded JSONL object into a Trace."""
    trace_id = str(_require(raw, "trace_id", lineno))
    method = str(_require(raw, "method", lineno)).upper()
    url = str(_require(raw, "url", lineno))
    headers = raw.get("headers") or {}
    if not isinstance(headers, dict):
        raise TraceFormatError(f"line {lineno}: headers must be an object")
    body = raw.get("body")
    if body is not None and not isinstance(body, str):
        body = json.dumps(body, sort_keys=True)
    attempts = int(raw.get("attempts", 0))
    if attempts < 0:
        raise TraceFormatError(f"line {lineno}: attempts must be >= 0")
    clean_headers = {str(key): str(value) for key, value in headers.items()}
    return Trace(trace_id, method, url, clean_headers, body, attempts)


def iter_traces(path: Path) -> Iterator[Trace]:
    """Yield traces from a JSONL file, skipping blank lines."""
    with Path(path).open("r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise TraceFormatError(f"line {lineno}: {exc.msg}") from exc
            if not isinstance(raw, dict):
                raise TraceFormatError(f"line {lineno}: expected an object")
            yield parse_trace(raw, lineno)


def retry_budget(trace: Trace, max_retries: int) -> int:
    """Remaining attempts for a trace, never negative."""
    if max_retries < 0:
        raise ValueError("max_retries must be >= 0")
    return max(0, max_retries - trace.attempts)


def replay(traces: Iterable[Trace], max_retries: int, sender: Sender) -> list[Outcome]:
    """Run each trace until it succeeds or its budget is spent."""
    results: list[Outcome] = []
    for trace in traces:
        for attempt in range(1, retry_budget(trace, max_retries) + 1):
            ok, status, detail = sender(trace, attempt)
            results.append(Outcome(trace.trace_id, attempt, bool(ok), status, detail))
            if ok:
                break
    return results
