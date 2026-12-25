"""Baseline extractor: parse, find pages, OCR, route, extract, one trace per document.

Routes (recorded per document):
- pdf_text: the PDF has a text layer; its text goes to the cheap model.
- ocr_text: Tesseract text of the five pages is clean enough; it goes to the cheap model.
- vision:   OCR confidence is low; page images plus OCR text go to the strong model.

Results are written per document, atomically, under results/runs/<run_id>/. A rerun
with the same config skips documents that already have a prediction.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import statistics
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from hospital990.config import RunConfig, Tier
from hospital990.data.manifest import ManifestEntry
from hospital990.llm import DailyQuotaExhausted, ImagePart, LLMClient, LLMError, Part
from hospital990.pages import (
    PAGE_KEYS,
    PAGE_TITLES,
    Document,
    OcrResult,
    PageMap,
    locate_pages,
    ocr_image,
    strip_text,
)
from hospital990.scans import NoiseConfig
from hospital990.schema import schema_for
from hospital990.trace import Tracer

PACIFIC = ZoneInfo("America/Los_Angeles")  # free-tier daily quotas reset at midnight Pacific

# Pre-run token estimates per request, before any OCR has run. Refined from measured runs.
EST_PROMPT_TOKENS = 3_000  # instructions plus the JSON schema
EST_OCR_TOKENS_PER_PAGE = 1_500
EST_IMAGE_TOKENS_PER_PAGE = 1_548  # 6 tiles x 258 for a 150 dpi form page
EST_OUTPUT_TOKENS = {"cheap": 2_000, "strong": 3_000}  # answer plus thinking


@dataclass(frozen=True)
class Job:
    entry: ManifestEntry
    variant: str


# ---------------------------------------------------------------- run identity


def git_state(root: Path) -> dict[str, Any]:
    def run(*args: str) -> str:
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
        return r.stdout.strip()

    return {"commit": run("rev-parse", "HEAD"), "dirty": bool(run("status", "--porcelain"))}


def run_id(cfg: RunConfig, split: str, repeat: int) -> str:
    rid = f"{cfg.name}-{cfg.config_hash()[:8]}-{split}"
    return rid if repeat == 1 else f"{rid}-r{repeat}"


# ---------------------------------------------------------------- quota ledger


class UsageLedger:
    """Requests and tokens per model per Pacific day, kept across runs."""

    def __init__(self, directory: Path, now: Callable[[], dt.datetime] | None = None):
        self.directory = directory
        self._now = now or (lambda: dt.datetime.now(PACIFIC))

    @property
    def path(self) -> Path:
        return self.directory / f"{self._now().date().isoformat()}.json"

    def today(self) -> dict[str, dict[str, int]]:
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def add(self, model: str, input_tokens: int, output_tokens: int, requests: int = 1) -> None:
        """requests counts every attempt, failed ones too, so the guard errs on the safe side."""
        data = self.today()
        m = data.setdefault(model, {"requests": 0, "input_tokens": 0, "output_tokens": 0})
        m["requests"] += requests
        m["input_tokens"] += input_tokens
        m["output_tokens"] += output_tokens
        self.directory.mkdir(parents=True, exist_ok=True)
        _atomic_write(self.path, json.dumps(data, indent=2))


# ---------------------------------------------------------------- estimate and guard


def expected_tier(variant: str, cfg: RunConfig) -> Tier:
    """Before OCR runs, assume clean pages take the text route and scans the vision route."""
    return "cheap" if variant == "clean" else cfg.routing.vision_tier


def estimate(jobs: Sequence[Job], cfg: RunConfig) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    pages = len(PAGE_KEYS)
    for j in jobs:
        tier = expected_tier(j.variant, cfg)
        model = cfg.model_id(tier)
        inp = EST_PROMPT_TOKENS + pages * EST_OCR_TOKENS_PER_PAGE
        if j.variant == "scan":
            inp += pages * EST_IMAGE_TOKENS_PER_PAGE
        m = out.setdefault(
            model, {"requests": 0, "input_tokens": 0, "output_tokens": 0, "max_request": 0}
        )
        m["requests"] += 1
        m["input_tokens"] += inp
        out_tokens = EST_OUTPUT_TOKENS[tier]
        m["output_tokens"] += out_tokens
        m["max_request"] = max(m["max_request"], inp + out_tokens)
    return out


def check_quota(
    est: dict[str, dict[str, int]],
    cfg: RunConfig,
    used_today: dict[str, dict[str, int]],
    *,
    allow_over_half: bool,
) -> tuple[list[str], list[str]]:
    """Return (report lines, blocking problems)."""
    lines, problems = [], []
    for model, e in est.items():
        lim = cfg.limits.get(model)
        used = used_today.get(model, {}).get("requests", 0)
        lines.append(
            f"{model}: {e['requests']} requests, ~{e['input_tokens']:,} input and "
            f"~{e['output_tokens']:,} output tokens (largest request ~{e['max_request']:,})"
        )
        if lim is None or not lim.known:
            problems.append(
                f"{model}: free-tier limits unknown; set rpm, tpm and rpd under "
                f'[limits."{model}"] in the config (from aistudio.google.com/rate-limit)'
            )
            continue
        total = used + e["requests"]
        lines.append(
            f"  limits {lim.rpm} RPM, {lim.tpm:,} TPM, {lim.rpd} RPD; used today {used}; "
            f"after this run {total} of {lim.rpd} ({total / lim.rpd:.0%})"
        )
        if e["max_request"] > lim.tpm:
            problems.append(f"{model}: one request (~{e['max_request']:,} tokens) exceeds TPM")
        if total > lim.rpd:
            problems.append(f"{model}: run would exceed the daily request limit")
        elif total > lim.rpd / 2 and not allow_over_half:
            problems.append(
                f"{model}: run would use more than half of today's requests; "
                "ask Rohan, then rerun with --allow-over-half"
            )
    return lines, problems


class Pacer:
    """Spaces requests per model to stay under RPM and TPM."""

    def __init__(self, cfg: RunConfig, sleep: Callable[[float], None] = time.sleep):
        self.cfg = cfg
        self.sleep = sleep
        self._last: dict[str, float] = {}

    def wait(self, model: str, est_tokens: int) -> None:
        lim = self.cfg.limits.get(model)
        if lim is None or not lim.known:
            return
        interval = max(60.0 / lim.rpm, 60.0 * est_tokens / lim.tpm)
        last = self._last.get(model)
        if last is not None:
            gap = time.monotonic() - last
            if gap < interval:
                self.sleep(interval - gap)
        self._last[model] = time.monotonic()


# ---------------------------------------------------------------- OCR cache


class OcrCache:
    """OCR is the slow local step (about 1 s per strip, 9 s per page), so cache it."""

    def __init__(self, directory: Path, noise: NoiseConfig):
        self.directory = directory
        self.noise_key = hashlib.sha256(noise.model_dump_json().encode()).hexdigest()[:8]

    def _dir(self, doc: Document) -> Path:
        sub = doc.variant if doc.variant == "clean" else f"scan-{self.noise_key}"
        return self.directory / doc.filing_id / sub

    def strip(self, doc: Document, page: int, dpi: int, height: float) -> str:
        if doc.variant == "scan":
            dpi = max(dpi, doc.noise.dpi)  # downscaling a noisy page loses the header text
        path = self._dir(doc) / f"strip-{dpi}-{height}-{page}.txt"
        if path.exists():
            return path.read_text()
        text = strip_text(doc, page, dpi, height)
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(path, text)
        return text

    def page(self, doc: Document, page: int, dpi: int) -> OcrResult:
        path = self._dir(doc) / f"page-{dpi}-{page}.json"
        if path.exists():
            d = json.loads(path.read_text())
            return OcrResult(d["text"], d["mean_conf"], d["words"])
        r = ocr_image(doc.page_image(page, dpi))
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(
            path, json.dumps({"text": r.text, "mean_conf": r.mean_conf, "words": r.words})
        )
        return r


# ---------------------------------------------------------------- the pipeline


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def _png(img: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def choose_route(text_layer_chars: int, ocr_conf: float, cfg: RunConfig) -> tuple[str, Tier]:
    if text_layer_chars >= cfg.routing.min_text_layer_chars:
        return "pdf_text", "cheap"
    if ocr_conf >= cfg.routing.min_ocr_conf:
        return "ocr_text", "cheap"
    return "vision", cfg.routing.vision_tier


def build_parts(
    page_map: PageMap,
    texts: dict[str, str],
    images: dict[str, bytes] | None,
    prompt: str | None = None,
) -> list[Part]:
    parts: list[Part] = [prompt if prompt is not None else schema_for(False)[0]]
    for key in PAGE_KEYS:
        idx = page_map.pages.get(key)
        if idx is None:
            parts.append(f"=== {PAGE_TITLES[key]}: not found in this filing ===")
            continue
        header = f"=== {PAGE_TITLES[key]}, PDF page {idx + 1} ==="
        if images is not None:
            parts.append(header + " (image, then its OCR text)")
            parts.append(ImagePart(images[key], "image/png"))
            parts.append(f"OCR text:\n{texts[key]}")
        else:
            parts.append(f"{header}\n{texts[key]}")
    parts.append("Return the JSON object now.")
    return parts


def process(
    job: Job,
    *,
    cfg: RunConfig,
    client: LLMClient,
    raw_dir: Path,
    run_dir: Path,
    rid: str,
    ocr_cache: OcrCache,
    noise: NoiseConfig,
    ledger: UsageLedger | None = None,
    pacer: Pacer | None = None,
) -> dict[str, Any]:
    """Run one document. Returns the prediction record; raises on failure (trace kept)."""
    fid = job.entry.filing_id
    with Tracer(run_dir / "traces" / f"{fid}.jsonl", run_id=rid, filing_id=fid) as tr:
        t_start = time.monotonic()
        with tr.span("parse", pdf=job.entry.pdf_file, variant=job.variant) as s:
            doc = Document(fid, job.entry.pdf_path(raw_dir), job.variant, noise)
            layer = len(doc.text_layer(0).strip())
            s.set(output={"pages": len(doc), "text_layer_chars_page1": layer})
        try:
            with tr.span("find_pages", strip_dpi=cfg.render.strip_dpi) as s:
                pm, read = locate_pages(
                    lambda i: ocr_cache.strip(
                        doc, i, cfg.render.strip_dpi, cfg.render.strip_height
                    ),
                    len(doc),
                )
                s.set(
                    output={
                        "pages": pm.pages,
                        "notes": pm.notes,
                        "missing": pm.missing,
                        "strips_read": read,
                    }
                )
            with tr.span("ocr", dpi=cfg.render.ocr_dpi) as s:
                ocr = {
                    k: ocr_cache.page(doc, i, cfg.render.ocr_dpi)
                    for k, i in pm.pages.items()
                    if i is not None
                }
                words = sum(r.words for r in ocr.values())
                conf = sum(r.mean_conf * r.words for r in ocr.values()) / words if words else 0.0
                s.set(
                    output={
                        "mean_conf": round(conf, 2),
                        "words": words,
                        "per_page_conf": {k: round(r.mean_conf, 1) for k, r in ocr.items()},
                    }
                )
            with tr.span("route", text_layer_chars=layer, ocr_conf=round(conf, 2)) as s:
                route, tier = choose_route(layer, conf, cfg)
                model = cfg.model_id(tier)
                s.set(output={"route": route, "tier": tier, "model": model})
            if route == "pdf_text":
                texts = {k: doc.text_layer(i) for k, i in pm.pages.items() if i is not None}
            else:
                texts = {k: r.text for k, r in ocr.items()}
            images = None
            if route == "vision":
                images = {
                    k: _png(doc.page_image(i, cfg.render.image_dpi))
                    for k, i in pm.pages.items()
                    if i is not None
                }
        finally:
            doc.close()

        prompt, model_cls, schema, convert = schema_for(cfg.schema_.part1_both_columns)
        parts = build_parts(pm, texts, images, prompt)
        with tr.span(
            "extract",
            model=model,
            thinking_level=cfg.thinking_level(tier),
            prompt_chars=sum(len(p) for p in parts if isinstance(p, str)),
            images=len(images or {}),
            ocr_text={k: v for k, v in texts.items()},
        ) as s:
            if pacer is not None:
                est_in = EST_PROMPT_TOKENS + sum(len(p) for p in parts if isinstance(p, str)) // 4
                pacer.wait(model, est_in + len(images or {}) * EST_IMAGE_TOKENS_PER_PAGE)
            try:
                resp = client.generate(
                    model=model,
                    parts=parts,
                    json_schema=schema,
                    thinking_level=cfg.thinking_level(tier),
                    max_output_tokens=cfg.llm.max_output_tokens,
                )
            except LLMError as e:
                s.set(attempts=e.attempts)
                if ledger is not None:
                    ledger.add(model, 0, 0, e.attempts)
                raise
            u = resp.usage
            if ledger is not None:
                ledger.add(model, u.input_tokens, u.billed_output_tokens, resp.attempts)
            cost = cfg.cost_usd(model, u.input_tokens, u.billed_output_tokens)
            s.set(
                output={"text": resp.text, "finish_reason": resp.finish_reason},
                tokens={
                    "input": u.input_tokens,
                    "output": u.output_tokens,
                    "thinking": u.thinking_tokens,
                },
                cost_usd=round(cost, 6),
                attempts=resp.attempts,
                retried_errors=resp.errors,
                llm_latency_s=round(resp.latency_s, 3),
            )
        with tr.span("postprocess") as s:
            ext = model_cls.model_validate_json(resp.text)
            values = convert(ext)
            s.set(output={"non_null": sum(v is not None for v in values.values())})

        record = {
            "filing_id": fid,
            "variant": job.variant,
            "route": route,
            "model": model,
            "pages": pm.pages,
            "page_notes": pm.notes,
            "ocr_conf": round(conf, 2),
            "values": values,
            "usage": {
                "requests": resp.attempts,
                "input_tokens": u.input_tokens,
                "output_tokens": u.output_tokens,
                "thinking_tokens": u.thinking_tokens,
                "cost_usd": round(cost, 6),
            },
            "latency_s": round(time.monotonic() - t_start, 2),
            "llm_latency_s": round(resp.latency_s, 3),
        }
        pred = run_dir / "predictions" / f"{fid}.json"
        pred.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(pred, json.dumps(record, indent=2, default=str))
        return record


def summarize(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        return {"documents": 0}
    lat = sorted(r["latency_s"] for r in records)
    llm_lat = sorted(r["llm_latency_s"] for r in records)

    def pct(xs: list[float], q: float) -> float:
        if len(xs) == 1:
            return xs[0]
        return round(statistics.quantiles(xs, n=100, method="inclusive")[int(q) - 1], 2)

    tot = {
        k: sum(r["usage"][k] for r in records)
        for k in ("requests", "input_tokens", "output_tokens", "thinking_tokens")
    }
    routes: dict[str, int] = {}
    for r in records:
        routes[r["route"]] = routes.get(r["route"], 0) + 1
    return {
        "documents": len(records),
        "routes": routes,
        "usage": tot,
        "cost_usd_list_price": round(sum(r["usage"]["cost_usd"] for r in records), 6),
        "per_document": {
            "input_tokens_mean": round(tot["input_tokens"] / len(records)),
            "output_tokens_mean": round(
                (tot["output_tokens"] + tot["thinking_tokens"]) / len(records)
            ),
        },
        "latency_s": {"p50": pct(lat, 50), "p95": pct(lat, 95)},
        "llm_latency_s": {"p50": pct(llm_lat, 50), "p95": pct(llm_lat, 95)},
    }


def run(
    jobs: Sequence[Job],
    *,
    cfg: RunConfig,
    client: LLMClient,
    raw_dir: Path,
    run_dir: Path,
    rid: str,
    cache_dir: Path,
    meta: dict[str, Any],
    ledger: UsageLedger | None = None,
    pacer: Pacer | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    noise = NoiseConfig()
    cache = OcrCache(cache_dir / "ocr", noise)
    done, skipped, failed = [], [], []
    for n, job in enumerate(jobs, 1):
        fid = job.entry.filing_id
        pred = run_dir / "predictions" / f"{fid}.json"
        if pred.exists():
            skipped.append(fid)
            done.append(json.loads(pred.read_text()))
            log(f"[{n}/{len(jobs)}] {fid}: already done, skipped")
            continue
        try:
            rec = process(
                job,
                cfg=cfg,
                client=client,
                raw_dir=raw_dir,
                run_dir=run_dir,
                rid=rid,
                ocr_cache=cache,
                noise=noise,
                ledger=ledger,
                pacer=pacer,
            )
        except DailyQuotaExhausted as e:
            failed.append({"filing_id": fid, "error": f"daily quota: {e}"})
            log(f"[{n}/{len(jobs)}] {fid}: daily quota exhausted; stopping. Rerun tomorrow.")
            break
        except Exception as e:
            failed.append({"filing_id": fid, "error": f"{type(e).__name__}: {e}"})
            log(f"[{n}/{len(jobs)}] {fid}: FAILED {type(e).__name__}: {e}")
            continue
        done.append(rec)
        log(
            f"[{n}/{len(jobs)}] {fid}: {rec['route']} via {rec['model']}, "
            f"{rec['usage']['input_tokens']:,} in / "
            f"{rec['usage']['output_tokens'] + rec['usage']['thinking_tokens']:,} out tokens, "
            f"{rec['latency_s']} s"
        )
    summary = {
        **meta,
        "finished_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "skipped_existing": len(skipped),
        "failed": failed,
        "summary": summarize(done),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write(run_dir / "run.json", json.dumps(summary, indent=2))
    return summary


def prepare_one(args: tuple[ManifestEntry, str, Path, Path, RunConfig]) -> dict[str, Any]:
    """Local, free step: find pages and OCR them into the cache. Runs in a worker process."""
    entry, variant, raw_dir, cache_dir, cfg = args
    noise = NoiseConfig()
    cache = OcrCache(cache_dir / "ocr", noise)
    t0 = time.monotonic()
    doc = Document(entry.filing_id, entry.pdf_path(raw_dir), variant, noise)
    try:
        pm, read = locate_pages(
            lambda i: cache.strip(doc, i, cfg.render.strip_dpi, cfg.render.strip_height),
            len(doc),
        )
        ocr = [cache.page(doc, i, cfg.render.ocr_dpi) for i in pm.found]
    finally:
        doc.close()
    words = sum(r.words for r in ocr)
    conf = sum(r.mean_conf * r.words for r in ocr) / words if words else 0.0
    return {
        "filing_id": entry.filing_id,
        "variant": variant,
        "pages": pm.pages,
        "notes": pm.notes,
        "strips_read": read,
        "ocr_conf": round(conf, 2),
        "seconds": round(time.monotonic() - t0, 1),
    }


def prepare(
    jobs: Sequence[Job],
    *,
    cfg: RunConfig,
    raw_dir: Path,
    cache_dir: Path,
    workers: int,
    log: Callable[[str], None] = print,
) -> list[dict[str, Any]]:
    """Fill the OCR cache for many filings in parallel (Tesseract limited to one thread each)."""
    from concurrent.futures import ProcessPoolExecutor, as_completed

    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    out = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(prepare_one, (j.entry, j.variant, raw_dir, cache_dir, cfg)): j for j in jobs
        }
        for n, fut in enumerate(as_completed(futs), 1):
            j = futs[fut]
            try:
                r = fut.result()
            except Exception as e:
                r = {"filing_id": j.entry.filing_id, "error": f"{type(e).__name__}: {e}"}
            out.append(r)
            log(f"[{n}/{len(jobs)}] {json.dumps(r)}")
    return out
