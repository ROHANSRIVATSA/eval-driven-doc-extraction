"""Basic tracing: one JSONL file per document, one line per step (span).

Each span records its inputs, outputs, tokens, cost, latency and error. These files
feed error analysis in Phase 4; Langfuse comes in Phase 8.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


def _jsonable(v: Any) -> Any:
    if isinstance(v, dt.date | dt.datetime):
        return v.isoformat()
    if isinstance(v, Path):
        return str(v)
    if isinstance(v, set | tuple):
        return list(v)
    return str(v)


class Span(dict):
    def set(self, **kw: Any) -> None:
        self.update(kw)


class Tracer:
    """Writes spans for one document. Opening truncates any trace from an earlier attempt."""

    def __init__(self, path: Path, *, run_id: str, filing_id: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.run_id = run_id
        self.filing_id = filing_id
        self._fh = path.open("w")
        self.spans: list[Span] = []

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> Tracer:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def span(self, name: str, **inputs: Any) -> Iterator[Span]:
        s = Span(
            run_id=self.run_id,
            filing_id=self.filing_id,
            span=name,
            start=dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds"),
            input=inputs,
            output=None,
            error=None,
        )
        t0 = time.monotonic()
        try:
            yield s
        except Exception as e:
            s["error"] = {
                "type": type(e).__name__,
                "message": str(e),
                "traceback": traceback.format_exc(limit=5),
            }
            raise
        finally:
            s["latency_ms"] = round((time.monotonic() - t0) * 1000, 1)
            self.spans.append(s)
            self._fh.write(json.dumps(s, default=_jsonable) + "\n")
            self._fh.flush()


def read_trace(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
