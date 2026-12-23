"""The extract pipeline end to end with a fake LLM and canned OCR: free and offline."""

import datetime as dt
import json
from pathlib import Path

import pytest
from PIL import Image

from hospital990.config import Limits, RunConfig
from hospital990.data.manifest import ManifestEntry
from hospital990.extract import (
    Job,
    OcrCache,
    Pacer,
    UsageLedger,
    build_parts,
    check_quota,
    choose_route,
    estimate,
    run,
    summarize,
)
from hospital990.fields import FIELDS
from hospital990.llm import DailyQuotaExhausted, ImagePart, LLMResponse, Usage
from hospital990.pages import OcrResult, PageMap
from hospital990.trace import read_trace

ROOT = Path(__file__).resolve().parents[1]
STRIPS = [
    "Form 990 Return of Organization Exempt From Income Tax",
    "Form 990 (2022) Page 2 Statement of Program Service Accomplishments",
    "Form 990 (2022) Page 3 Checklist of Required Schedules",
    "SCHEDULE H Hospitals (Form 990)",
    "Schedule H (Form 990) 2022 Page 2",
    "Schedule H (Form 990) 2022 Page 3 Facility Information",
]


def _cfg(**limits) -> RunConfig:
    cfg = RunConfig.load(ROOT / "configs" / "baseline.toml")
    for model, lim in limits.items():
        cfg.limits[model] = lim
    return cfg


def _entry(tmp_path: Path, fid: str = "202300000000000001") -> ManifestEntry:
    raw = tmp_path / "raw"
    e = ManifestEntry(
        filing_id=fid,
        ein="141348692",
        name="Test Hospital",
        tax_year=2022,
        tax_period="202212",
        index_year=2023,
        return_version="2022v5.0",
        irs_batch=None,
        xml_url="https://example.invalid/x.xml",
        xml_sha256="0" * 64,
        xml_bytes=1,
        pdf_url="https://example.invalid/p.pdf",
        pdf_file="141348692_202212_990_x.pdf",
        pdf_sha256="0" * 64,
        pdf_bytes=1,
        pdf_pages=len(STRIPS),
        cy_total_revenue=1,
    )
    pdf = e.pdf_path(raw)
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pages = [Image.new("L", (200, 260), 255) for _ in STRIPS]
    pages[0].save(pdf, format="PDF", save_all=True, append_images=pages[1:])
    return e


@pytest.fixture
def canned_ocr(monkeypatch):
    conf = {"value": 80.0}
    monkeypatch.setattr(OcrCache, "strip", lambda self, doc, page, dpi, h: STRIPS[page])
    monkeypatch.setattr(
        OcrCache,
        "page",
        lambda self, doc, page, dpi: OcrResult(f"text of page {page + 1}", conf["value"], 100),
    )
    return conf


class FakeClient:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def generate(self, **kw):
        self.calls.append(kw)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return LLMResponse(
            text=json.dumps(a),
            model=kw["model"],
            usage=Usage(1000, 200, 30),
            latency_s=0.5,
            attempts=1,
            finish_reason="STOP",
        )


def _answer(**over):
    base = dict.fromkeys((f.name for f in FIELDS), None)
    base.update(over)
    return base


def _run(tmp_path, jobs, client, cfg=None, **kw):
    cfg = cfg or _cfg()
    return run(
        jobs,
        cfg=cfg,
        client=client,
        raw_dir=tmp_path / "raw",
        run_dir=tmp_path / "run",
        rid="test-run",
        cache_dir=tmp_path / "cache",
        meta={"run_id": "test-run"},
        log=lambda _: None,
        **kw,
    )


def test_clean_filing_takes_text_route_and_writes_prediction_and_trace(tmp_path, canned_ocr):
    e = _entry(tmp_path)
    client = FakeClient([_answer(ein="14-1348692", total_revenue_cy=736485460)])
    out = _run(tmp_path, [Job(e, "clean")], client)

    pred = json.loads((tmp_path / "run" / "predictions" / f"{e.filing_id}.json").read_text())
    assert pred["route"] == "ocr_text" and pred["model"] == "gemini-3.5-flash-lite"
    assert pred["pages"] == {
        "f990_p1": 0,
        "f990_p2": 1,
        "sch_h_p1": 3,
        "sch_h_p2": 4,
        "sch_h_p3": 5,
    }
    assert pred["values"]["ein"] == "141348692"
    assert pred["values"]["total_revenue_cy"] == 736485460
    assert pred["usage"]["input_tokens"] == 1000
    assert out["summary"]["documents"] == 1 and out["failed"] == []

    spans = read_trace(tmp_path / "run" / "traces" / f"{e.filing_id}.jsonl")
    assert [s["span"] for s in spans] == [
        "parse",
        "find_pages",
        "ocr",
        "route",
        "extract",
        "postprocess",
    ]
    ext = spans[4]
    assert ext["tokens"] == {"input": 1000, "output": 200, "thinking": 30}
    assert ext["cost_usd"] > 0 and all(s["error"] is None for s in spans)
    assert not any(isinstance(p, ImagePart) for p in client.calls[0]["parts"])
    assert client.calls[0]["thinking_level"] == "minimal"


def test_low_ocr_confidence_takes_vision_route_with_images(tmp_path, canned_ocr):
    canned_ocr["value"] = 60.0
    e = _entry(tmp_path)
    client = FakeClient([_answer()])
    _run(tmp_path, [Job(e, "scan")], client)
    pred = json.loads((tmp_path / "run" / "predictions" / f"{e.filing_id}.json").read_text())
    assert pred["route"] == "vision" and pred["model"] == "gemini-3.5-flash-lite"
    images = [p for p in client.calls[0]["parts"] if isinstance(p, ImagePart)]
    assert len(images) == 5 and images[0].data.startswith(b"\x89PNG")


def test_rerun_skips_finished_documents(tmp_path, canned_ocr):
    e = _entry(tmp_path)
    _run(tmp_path, [Job(e, "clean")], FakeClient([_answer()]))
    client = FakeClient([])
    out = _run(tmp_path, [Job(e, "clean")], client)
    assert client.calls == [] and out["skipped_existing"] == 1


def test_failed_document_writes_no_prediction_but_keeps_trace(tmp_path, canned_ocr):
    e = _entry(tmp_path)
    out = _run(tmp_path, [Job(e, "clean")], FakeClient([{"not": "the schema"}]))
    assert out["failed"][0]["error"].startswith("ValidationError")
    assert not (tmp_path / "run" / "predictions" / f"{e.filing_id}.json").exists()
    spans = read_trace(tmp_path / "run" / "traces" / f"{e.filing_id}.jsonl")
    assert spans[-1]["span"] == "postprocess" and spans[-1]["error"]["type"] == "ValidationError"


def test_daily_quota_stops_the_run(tmp_path, canned_ocr):
    a, b = _entry(tmp_path, "1"), _entry(tmp_path, "2")
    client = FakeClient([DailyQuotaExhausted("429 per day", 429, 1)])
    out = _run(tmp_path, [Job(a, "clean"), Job(b, "clean")], client)
    assert len(client.calls) == 1 and "daily quota" in out["failed"][0]["error"]


def test_choose_route():
    cfg = _cfg()
    assert choose_route(5000, 0.0, cfg) == ("pdf_text", "cheap")
    assert choose_route(0, 76.0, cfg) == ("ocr_text", "cheap")
    assert choose_route(0, 75.9, cfg) == ("vision", "cheap")  # baseline: vision_tier = cheap
    cfg.routing.vision_tier = "strong"
    assert choose_route(0, 75.9, cfg) == ("vision", "strong")


def test_build_parts_marks_missing_pages():
    pm = PageMap(
        pages={"f990_p1": 0, "f990_p2": 1, "sch_h_p1": None, "sch_h_p2": None, "sch_h_p3": None}
    )
    parts = build_parts(pm, {"f990_p1": "a", "f990_p2": "b"}, None)
    assert any("Schedule H page 1" in p and "not found" in p for p in parts)
    assert "PDF page 1 ===\na" in parts[1]


def test_quota_guard(tmp_path):
    e = _entry(tmp_path)
    jobs = [Job(e, "clean")] * 6
    blank = _cfg(**{"gemini-3.5-flash-lite": Limits(rpm=0, tpm=0, rpd=0)})
    unknown = check_quota(estimate(jobs, blank), blank, {}, allow_over_half=False)[1]
    assert any("limits unknown" in p for p in unknown)

    cfg = _cfg(**{"gemini-3.5-flash-lite": Limits(rpm=15, tpm=250_000, rpd=10)})
    _, problems = check_quota(estimate(jobs, cfg), cfg, {}, allow_over_half=False)
    assert any("more than half" in p for p in problems)
    _, problems = check_quota(estimate(jobs, cfg), cfg, {}, allow_over_half=True)
    assert problems == []
    used = {"gemini-3.5-flash-lite": {"requests": 5}}
    _, problems = check_quota(estimate(jobs, cfg), cfg, used, allow_over_half=True)
    assert any("exceed the daily" in p for p in problems)


def test_usage_ledger_is_per_pacific_day(tmp_path):
    day = {"now": dt.datetime(2026, 12, 19, 23, 0)}
    ledger = UsageLedger(tmp_path, now=lambda: day["now"])
    ledger.add("m", 100, 10)
    ledger.add("m", 50, 5)
    assert ledger.today() == {"m": {"requests": 2, "input_tokens": 150, "output_tokens": 15}}
    ledger.add("m", 0, 0, requests=3)
    assert ledger.today()["m"]["requests"] == 5
    day["now"] = dt.datetime(2026, 12, 20, 0, 5)
    assert ledger.today() == {}


def test_pacer_spaces_requests_by_rpm_and_tpm():
    cfg = _cfg(**{"m": Limits(rpm=10, tpm=60_000, rpd=100)})
    sleeps = []
    pacer = Pacer(cfg, sleep=sleeps.append)
    pacer.wait("m", 20_000)
    pacer.wait("m", 20_000)  # 20k tokens at 60k TPM needs 20 s; RPM needs 6 s
    assert len(sleeps) == 1 and 19.0 < sleeps[0] <= 20.0
    pacer.wait("unknown-model", 1)
    assert len(sleeps) == 1


def test_summarize_reports_percentiles_and_routes():
    recs = [
        {
            "latency_s": x,
            "llm_latency_s": x / 2,
            "route": r,
            "usage": {
                "requests": 1,
                "input_tokens": 100,
                "output_tokens": 10,
                "thinking_tokens": 0,
                "cost_usd": 0.001,
            },
        }
        for x, r in [(10, "ocr_text"), (20, "ocr_text"), (30, "vision")]
    ]
    s = summarize(recs)
    assert s["routes"] == {"ocr_text": 2, "vision": 1}
    assert s["latency_s"]["p50"] == 20
    assert s["usage"]["input_tokens"] == 300


def test_estimate_follows_the_vision_tier(tmp_path):
    e = _entry(tmp_path)
    jobs = [Job(e, "clean"), Job(e, "scan")]
    cfg = _cfg()  # baseline: vision_tier = cheap
    est = estimate(jobs, cfg)
    assert list(est) == ["gemini-3.5-flash-lite"] and est["gemini-3.5-flash-lite"]["requests"] == 2
    cfg.routing.vision_tier = "strong"
    est = estimate(jobs, cfg)
    assert est["gemini-3.8-flash"]["requests"] == 1


def test_part1_columns_config_sends_two_column_schema(tmp_path, canned_ocr):
    from hospital990.schema import PART1_LINES

    cfg = RunConfig.load(ROOT / "configs" / "part1-columns.toml")
    e = _entry(tmp_path)
    ans = _answer()
    for key, _, cols, mapping in PART1_LINES:
        for f in mapping:
            ans.pop(f)
        ans[key] = {cols[0]: 1, cols[1]: 2}
    client = FakeClient([ans])
    _run(tmp_path, [Job(e, "clean")], client, cfg=cfg)
    assert "part1_line12" in client.calls[0]["json_schema"]["properties"]
    assert "print two numbers per line" in client.calls[0]["parts"][0]
    pred = json.loads((tmp_path / "run" / "predictions" / f"{e.filing_id}.json").read_text())
    assert pred["values"]["total_revenue_py"] == 1 and pred["values"]["total_revenue_cy"] == 2
