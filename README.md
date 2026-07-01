# tracereplay-cli

Replays failed HTTP traces from a JSONL log with a capped retry budget, then
stores every attempt in SQLite so you can see what actually recovered.

## Quick start

```
python -m tracereplay.cli failures.jsonl --max-retries 2 --db runs.sqlite3
```

Sample output:

```json
{"attempts": 3, "failed": 0, "recovered": 3, "traces": 2}
```

Dry run keeps everything in memory and prints the same report:

```
python -m tracereplay.cli failures.jsonl --max-retries 1 --dry-run
```

## Input format

One JSON object per line. `trace_id`, `method` and `url` are required.

```json
{"trace_id": "t-1", "method": "POST", "url": "http://api.internal/items", "headers": {"accept": "application/json"}, "attempts": 0}
```

Blank lines are skipped. Anything else that is not an object with the three
required keys stops the run with exit code 2 and a line number in the message.

## Options

| Flag | Default | Meaning |
| --- | --- | --- |
| `log` | required | JSONL file holding the failed traces |
| `--max-retries` | `2` | total attempts allowed per trace |
| `--db` | `tracereplay.sqlite3` | SQLite file for attempt rows |
| `--dry-run` | off | skip the database write |

The retry budget is `max_retries - attempts`, floored at zero, so a trace that
already spent two attempts is skipped when the cap is two.

## Exit codes

- `0` every attempted trace recovered
- `1` at least one trace is still failing
- `2` bad arguments, missing log, or malformed JSONL

## Project layout

```
tracereplay/replay.py   parsing, retry budget, replay loop
tracereplay/store.py    SQLite schema and summary queries
tracereplay/cli.py      argparse entry point and report
tests/test_replay.py    unittest coverage for parsing and replay
```

## Development

```
python -m unittest discover -s tests -v
```

The package is stdlib only, so there is no install step before running tests.

## Limitations

The bundled sender is a stub that always fails; real traffic needs a transport
passed into `main`. Input must be JSONL and there is no concurrency yet.

## License

MIT. See LICENSE.
