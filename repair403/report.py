"""Read one process's opt-in stderr stream. Emit numeric V3 rows as JSONL."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"desktop"))
from herps_launcher.live_diagnostics import Metrics


def report(stream):
    metrics = Metrics(True)
    last = None
    for line in stream:
        if not line.startswith(b"HERPS6 "):
            continue
        metrics.feed(line)
        now = metrics.latest
        if last is None:
            last = now
        elif now - last >= 1_000_000:
            yield dict(end_us=now, **metrics.sample((now-last)/1e6))
            last = now
    if last is not None:
        yield dict(end_us=metrics.latest, **metrics.sample((metrics.latest-last)/1e6))


if __name__ == "__main__":
    for row in report(sys.stdin.buffer):
        print(json.dumps(row), flush=True)
