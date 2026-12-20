import datetime as dt

import pytest

from hospital990.trace import Tracer, read_trace


def test_spans_are_written_in_order_with_latency(tmp_path):
    path = tmp_path / "t.jsonl"
    with Tracer(path, run_id="r1", filing_id="f1") as tr:
        with tr.span("parse", pages=10) as s:
            s.set(output={"date": dt.date(2023, 6, 30)})
        with tr.span("extract") as s:
            s.set(tokens={"input": 5})
    spans = read_trace(path)
    assert [s["span"] for s in spans] == ["parse", "extract"]
    assert spans[0]["input"] == {"pages": 10}
    assert spans[0]["output"] == {"date": "2023-06-30"}
    assert spans[1]["tokens"] == {"input": 5}
    assert all(s["latency_ms"] >= 0 and s["run_id"] == "r1" for s in spans)


def test_error_is_recorded_and_reraised(tmp_path):
    path = tmp_path / "t.jsonl"
    with (
        Tracer(path, run_id="r", filing_id="f") as tr,
        pytest.raises(ValueError),
        tr.span("route"),
    ):
        raise ValueError("bad page")
    (s,) = read_trace(path)
    assert s["error"]["type"] == "ValueError" and s["error"]["message"] == "bad page"


def test_reopening_replaces_an_earlier_trace(tmp_path):
    path = tmp_path / "t.jsonl"
    for name in ("first", "second"):
        with Tracer(path, run_id="r", filing_id="f") as tr, tr.span(name):
            pass
    assert [s["span"] for s in read_trace(path)] == ["second"]
