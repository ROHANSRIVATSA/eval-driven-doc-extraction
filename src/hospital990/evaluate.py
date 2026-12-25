"""Score predictions against the IRS XML labels.

Outcomes per field:
- truth empty:   correct_null, or hallucinated (a value where the form is blank)
- truth present: correct, wrong, or missed (null where the form has a value)
- no_prediction: the document failed, so every field counts as an error
Narrative fields are "not scored yet" (Phase 9 judge).

Accuracy = (correct + correct_null) / scored fields. Hallucination rate =
hallucinated / fields whose truth is empty. Confidence intervals come from a bootstrap
that resamples documents, not fields, because fields in one filing are not independent.
With several runs of one configuration, each document-field is first averaged over the
runs, and the run-to-run spread is reported separately.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from hospital990.fields import FIELDS, FieldSpec, FieldType
from hospital990.labels import Value

AMOUNT_TOLERANCE = 1  # dollars, for rounding
PERCENT_TOLERANCE = 0.00005 + 1e-9  # half of the 0.01-point print precision, plus float slack
CORRECT = {"correct", "correct_null"}
OUTCOMES = ("correct", "correct_null", "wrong", "missed", "hallucinated", "no_prediction")
SCORED = [f for f in FIELDS if f.type != FieldType.NARRATIVE]


def normalize_name(s: str) -> str:
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int | float):
        return float(v)
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def values_match(spec: FieldSpec, truth: Value, pred: Any) -> bool:
    """Compare one present truth value with a non-null prediction, by field type."""
    match spec.type:
        case FieldType.AMOUNT | FieldType.COUNT | FieldType.YEAR:
            p = _num(pred)
            tol = AMOUNT_TOLERANCE if spec.type == FieldType.AMOUNT else 0
            return p is not None and abs(p - float(truth)) <= tol  # type: ignore[arg-type]
        case FieldType.PERCENT:
            p = _num(pred)
            return p is not None and math.isclose(p, float(truth), abs_tol=PERCENT_TOLERANCE)  # type: ignore[arg-type]
        case FieldType.BOOL:
            return isinstance(pred, bool) and pred == truth
        case FieldType.DATE:
            t = truth.isoformat() if isinstance(truth, dt.date) else str(truth)
            return str(pred) == t
        case FieldType.ID:
            return re.sub(r"\D", "", str(pred)) == re.sub(r"\D", "", str(truth))
        case FieldType.CODE:
            return str(pred).strip().upper() == str(truth).strip().upper()
        case FieldType.NAME:
            return normalize_name(str(pred)) == normalize_name(str(truth))
        case _:
            raise ValueError(f"{spec.name}: {spec.type} is not scored")


def outcome(spec: FieldSpec, truth: Value, pred: Any) -> str:
    if truth is None:
        return "correct_null" if pred is None else "hallucinated"
    if pred is None:
        return "missed"
    return "correct" if values_match(spec, truth, pred) else "wrong"


@dataclass
class Row:
    run: str
    filing_id: str
    variant: str
    route: str | None
    field: str
    outcome: str
    truth: Any
    pred: Any


def score_run(
    run_dir: Path, labels: dict[str, dict[str, Value]], filings: Sequence[str]
) -> list[Row]:
    """Rows for every scored field of every filing the run was asked to do."""
    rows: list[Row] = []
    name = run_dir.name
    for fid in filings:
        path = run_dir / "predictions" / f"{fid}.json"
        truth = labels[fid]
        if not path.exists():
            for spec in SCORED:
                rows.append(
                    Row(name, fid, "?", None, spec.name, "no_prediction", truth[spec.name], None)
                )
            continue
        rec = json.loads(path.read_text())
        for spec in SCORED:
            pred = rec["values"].get(spec.name)
            rows.append(
                Row(
                    name,
                    fid,
                    rec["variant"],
                    rec["route"],
                    spec.name,
                    outcome(spec, truth[spec.name], pred),
                    truth[spec.name],
                    pred,
                )
            )
    return rows


# ---------------------------------------------------------------- metrics


def _ci(samples: np.ndarray) -> list[float]:
    return [
        round(float(np.percentile(samples, 2.5)), 4),
        round(float(np.percentile(samples, 97.5)), 4),
    ]


def doc_matrix(rows: Sequence[Row], docs: list[str], fields: list[str]) -> dict[str, np.ndarray]:
    """Per document and field, averaged over runs: correct share, null-truth share, and
    hallucinated share. Shape (docs, fields); NaN where a field has no rows."""
    di = {d: i for i, d in enumerate(docs)}
    fi = {f: i for i, f in enumerate(fields)}
    shape = (len(docs), len(fields))
    n = np.zeros(shape)
    correct = np.zeros(shape)
    null_truth = np.zeros(shape)
    halluc = np.zeros(shape)
    for r in rows:
        i, j = di[r.filing_id], fi[r.field]
        n[i, j] += 1
        correct[i, j] += r.outcome in CORRECT
        null_truth[i, j] += r.truth is None
        halluc[i, j] += r.outcome == "hallucinated"
    with np.errstate(invalid="ignore", divide="ignore"):
        return {
            "n": n,
            "correct": correct / n,
            "null_truth": null_truth / n,
            "halluc": halluc / n,
        }


def bootstrap(
    m: dict[str, np.ndarray], *, iters: int = 2000, seed: int = 20261222
) -> dict[str, Any]:
    """Overall and per-field accuracy and hallucination rate with document-clustered CIs."""
    rng = np.random.default_rng(seed)
    n_docs, n_fields = m["correct"].shape

    def stats(idx: np.ndarray) -> tuple[float, np.ndarray, float, np.ndarray]:
        c = m["correct"][idx]
        nt = m["null_truth"][idx]
        h = m["halluc"][idx]
        acc = float(np.nanmean(c))
        acc_f = np.nanmean(c, axis=0)
        h_all = float(np.nansum(h) / np.nansum(nt)) if np.nansum(nt) else float("nan")
        with np.errstate(invalid="ignore", divide="ignore"):
            h_f = np.nansum(h, axis=0) / np.nansum(nt, axis=0)
        return acc, acc_f, h_all, h_f

    base = stats(np.arange(n_docs))
    acc_s = np.empty(iters)
    acc_fs = np.empty((iters, n_fields))
    h_s = np.empty(iters)
    for b in range(iters):
        idx = rng.integers(0, n_docs, n_docs)
        a, af, h, _ = stats(idx)
        acc_s[b], acc_fs[b], h_s[b] = a, af, h
    return {
        "accuracy": round(base[0], 4),
        "accuracy_ci95": _ci(acc_s),
        "hallucination_rate": None if math.isnan(base[2]) else round(base[2], 4),
        "hallucination_ci95": None if np.isnan(h_s).all() else _ci(h_s[~np.isnan(h_s)]),
        "per_field_accuracy": base[1],
        "per_field_ci95": [_ci(acc_fs[:, j][~np.isnan(acc_fs[:, j])]) for j in range(n_fields)],
        "per_field_hallucination": base[3],
        "iterations": iters,
        "seed": seed,
    }


def _round(x: float) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 4)


def evaluate(
    runs: Sequence[Path], labels: dict[str, dict[str, Value]], *, iters: int = 2000
) -> tuple[dict[str, Any], list[Row]]:
    metas = [json.loads((r / "run.json").read_text()) for r in runs]
    filings = metas[0]["filings"]
    for m in metas[1:]:
        if m["filings"] != filings:
            raise ValueError("runs cover different filings; compare like with like")
    if len({m["config_hash"] for m in metas}) != 1:
        raise ValueError("runs use different configs; evaluate them separately")

    rows: list[Row] = []
    for r in runs:
        rows += score_run(r, labels, filings)
    fields = [f.name for f in SCORED]
    m = doc_matrix(rows, filings, fields)
    boot = bootstrap(m, iters=iters)

    per_run = []
    for r, meta in zip(runs, metas, strict=True):
        rr = [x for x in rows if x.run == r.name]
        counts = {o: sum(x.outcome == o for x in rr) for o in OUTCOMES}
        nulls = sum(x.truth is None for x in rr)
        per_run.append(
            {
                "run_id": r.name,
                "accuracy": round((counts["correct"] + counts["correct_null"]) / len(rr), 4),
                "hallucination_rate": round(counts["hallucinated"] / nulls, 4) if nulls else None,
                "outcomes": counts,
                "git": meta["git"],
                "usage": meta["summary"].get("usage"),
                "cost_usd_list_price": meta["summary"].get("cost_usd_list_price"),
                "latency_s": meta["summary"].get("latency_s"),
                "routes": meta["summary"].get("routes"),
                "failed": len(meta["failed"]),
            }
        )
    accs = [p["accuracy"] for p in per_run]
    n_docs = len(filings)

    def outcome_counts(field: str) -> dict[str, int]:
        return {o: sum(x.field == field and x.outcome == o for x in rows) for o in OUTCOMES}

    by_variant = {}
    for variant in sorted({x.variant for x in rows if x.variant != "?"}):
        sub = [x for x in rows if x.variant == variant]
        by_variant[variant] = {
            "documents": len({x.filing_id for x in sub}),
            "accuracy": round(sum(x.outcome in CORRECT for x in sub) / len(sub), 4),
        }

    usage = [p["usage"] or {} for p in per_run]
    total_req = sum(u.get("requests", 0) for u in usage)
    total_in = sum(u.get("input_tokens", 0) for u in usage)
    total_out = sum(u.get("output_tokens", 0) + u.get("thinking_tokens", 0) for u in usage)
    total_cost = sum(p["cost_usd_list_price"] or 0 for p in per_run)
    result = {
        "created_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "runs": [r.name for r in runs],
        "config_hash": metas[0]["config_hash"],
        "models": metas[0]["models"],
        "split": metas[0]["split"],
        "split_sha256": metas[0]["split_sha256"],
        "documents": n_docs,
        "scored_fields": len(fields),
        "not_scored_yet": [f.name for f in FIELDS if f.type == FieldType.NARRATIVE],
        "tolerances": {"amount_dollars": AMOUNT_TOLERANCE, "percent_fraction": PERCENT_TOLERANCE},
        "overall": {
            "accuracy": boot["accuracy"],
            "accuracy_ci95": boot["accuracy_ci95"],
            "hallucination_rate": boot["hallucination_rate"],
            "hallucination_ci95": boot["hallucination_ci95"],
            "outcomes": {o: sum(x.outcome == o for x in rows) for o in OUTCOMES},
        },
        "spread_across_runs": {
            "accuracy_per_run": accs,
            "min": min(accs),
            "max": max(accs),
            "stdev": round(statistics.stdev(accs), 4) if len(accs) > 1 else 0.0,
        },
        "by_variant": by_variant,
        "per_field": [
            {
                "field": f,
                "type": SCORED[j].type.value,
                "accuracy": _round(boot["per_field_accuracy"][j]),
                "accuracy_ci95": boot["per_field_ci95"][j],
                "hallucination_rate": _round(boot["per_field_hallucination"][j]),
                "outcomes": outcome_counts(f),
            }
            for j, f in enumerate(fields)
        ],
        "cost": {
            "requests": total_req,
            "input_tokens": total_in,
            "output_tokens": total_out,
            "requests_per_document": round(total_req / (n_docs * len(runs)), 3),
            "input_tokens_per_document": round(total_in / (n_docs * len(runs))),
            "output_tokens_per_document": round(total_out / (n_docs * len(runs))),
            "usd_list_price_per_document": round(total_cost / (n_docs * len(runs)), 6),
            "usd_free_tier": 0.0,
        },
        "latency_s": {
            "p50_per_run": [p["latency_s"]["p50"] if p["latency_s"] else None for p in per_run],
            "p95_per_run": [p["latency_s"]["p95"] if p["latency_s"] else None for p in per_run],
        },
        "per_run": per_run,
        "bootstrap": {"iterations": boot["iterations"], "seed": boot["seed"], "unit": "document"},
    }
    return result, rows


# ---------------------------------------------------------------- report


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def _ci_str(ci: list[float] | None) -> str:
    return "n/a" if not ci else f"{100 * ci[0]:.1f} to {100 * ci[1]:.1f}"


def report_markdown(res: dict[str, Any]) -> str:
    o = res["overall"]
    sp = res["spread_across_runs"]
    c = res["cost"]
    lines = [
        f"# Eval: {', '.join(res['runs'])}",
        "",
        f"- Split: {res['split']} ({res['documents']} filings, sha256 {res['split_sha256'][:16]})",
        f"- Config hash: {res['config_hash'][:16]}; models: "
        + ", ".join(f"{k} {v}" for k, v in res["models"].items()),
        f"- Runs: {len(res['runs'])}; git commits: "
        + ", ".join(sorted({p["git"]["commit"][:7] for p in res["per_run"]})),
        f"- Scored fields: {res['scored_fields']} per filing; not scored yet: "
        + ", ".join(res["not_scored_yet"]),
        f"- Created: {res['created_at']}",
        "",
        "## Overall",
        "",
        "| Metric | Value | 95% CI (bootstrap over filings) |",
        "|---|---|---|",
        f"| Accuracy | {_pct(o['accuracy'])} | {_ci_str(o['accuracy_ci95'])} |",
        f"| Hallucination rate | {_pct(o['hallucination_rate'])} | "
        f"{_ci_str(o['hallucination_ci95'])} |",
        "",
        f"Accuracy per run: {', '.join(_pct(a) for a in sp['accuracy_per_run'])} "
        f"(range {_pct(sp['min'])} to {_pct(sp['max'])}, stdev {100 * sp['stdev']:.2f} points).",
        "",
        "Outcomes over all runs: " + ", ".join(f"{k} {v}" for k, v in o["outcomes"].items()),
        "",
        "By input variant: "
        + ", ".join(
            f"{k} {_pct(v['accuracy'])} ({v['documents']} filings)"
            for k, v in res["by_variant"].items()
        ),
        "",
        "## Cost and latency",
        "",
        f"- Per filing: {c['requests_per_document']} requests, "
        f"{c['input_tokens_per_document']:,} input and {c['output_tokens_per_document']:,} "
        f"output tokens; ${c['usd_list_price_per_document']:.5f} at list price "
        "($0 on the free tier).",
        f"- Totals over all runs: {c['requests']} requests, {c['input_tokens']:,} input and "
        f"{c['output_tokens']:,} output tokens.",
        "- Latency per filing, p50 by run: "
        + ", ".join(f"{x} s" for x in res["latency_s"]["p50_per_run"])
        + "; p95 by run: "
        + ", ".join(f"{x} s" for x in res["latency_s"]["p95_per_run"]),
        "",
        "## Per field",
        "",
        "| Field | Type | Accuracy | 95% CI | Hallucination | Correct | Null ok | Wrong | Missed "
        "| Halluc. | No pred |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for f in res["per_field"]:
        oc = f["outcomes"]
        lines.append(
            f"| {f['field']} | {f['type']} | {_pct(f['accuracy'])} | {_ci_str(f['accuracy_ci95'])} "
            f"| {_pct(f['hallucination_rate'])} | {oc['correct']} | {oc['correct_null']} "
            f"| {oc['wrong']} | {oc['missed']} | {oc['hallucinated']} | {oc['no_prediction']} |"
        )
    tot = o["outcomes"]
    lines.append(
        f"| **Overall** | | **{_pct(o['accuracy'])}** | {_ci_str(o['accuracy_ci95'])} "
        f"| {_pct(o['hallucination_rate'])} | {tot['correct']} | {tot['correct_null']} "
        f"| {tot['wrong']} | {tot['missed']} | {tot['hallucinated']} | {tot['no_prediction']} |"
    )
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- compare


def compare(
    base: Sequence[Row],
    new: Sequence[Row],
    docs: list[str],
    *,
    iters: int = 2000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Paired comparison of two configurations on the same filings.

    Each document-field is averaged over the runs of its configuration, then the
    difference new minus base is taken per document-field. The bootstrap resamples
    documents and uses the same resample for both sides, so the interval is on the
    difference itself. A document-field counts as improved when its averaged correctness
    went up and as worse when it went down."""
    fields = [f.name for f in SCORED]
    b = doc_matrix(base, docs, fields)
    n = doc_matrix(new, docs, fields)
    cb, cn = b["correct"], n["correct"]
    hb, hn = b["halluc"], n["halluc"]
    nt = b["null_truth"]
    rng = np.random.default_rng(seed)
    n_docs = len(docs)

    def deltas(idx: np.ndarray) -> tuple[float, np.ndarray, float]:
        d_all = float(np.nanmean(cn[idx]) - np.nanmean(cb[idx]))
        d_f = np.nanmean(cn[idx], axis=0) - np.nanmean(cb[idx], axis=0)
        null = np.nansum(nt[idx])
        d_h = float((np.nansum(hn[idx]) - np.nansum(hb[idx])) / null) if null else float("nan")
        return d_all, d_f, d_h

    point = deltas(np.arange(n_docs))
    s_all = np.empty(iters)
    s_f = np.empty((iters, len(fields)))
    s_h = np.empty(iters)
    for i in range(iters):
        idx = rng.integers(0, n_docs, n_docs)
        s_all[i], s_f[i], s_h[i] = deltas(idx)

    diff = cn - cb
    per_field = []
    for j, f in enumerate(fields):
        col = diff[:, j]
        per_field.append(
            {
                "field": f,
                "base_accuracy": _round(np.nanmean(cb[:, j])),
                "new_accuracy": _round(np.nanmean(cn[:, j])),
                "delta": _round(point[1][j]),
                "delta_ci95": _ci(s_f[:, j][~np.isnan(s_f[:, j])]),
                "improved": int(np.sum(col > 0)),
                "worse": int(np.sum(col < 0)),
            }
        )
    return {
        "documents": n_docs,
        "base_accuracy": _round(np.nanmean(cb)),
        "new_accuracy": _round(np.nanmean(cn)),
        "delta": _round(point[0]),
        "delta_ci95": _ci(s_all),
        "hallucination_delta": _round(point[2]),
        "hallucination_delta_ci95": None if np.isnan(s_h).all() else _ci(s_h[~np.isnan(s_h)]),
        "improved": int(np.sum(diff > 0)),
        "worse": int(np.sum(diff < 0)),
        "per_field": per_field,
        "bootstrap": {"iterations": iters, "seed": seed, "unit": "document", "paired": True},
    }


def _pts(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:+.1f}"


def _pts_ci(ci: list[float] | None) -> str:
    return "n/a" if not ci else f"{100 * ci[0]:+.1f} to {100 * ci[1]:+.1f}"


def compare_markdown(res: dict[str, Any]) -> str:
    lines = [
        f"# Compare: {res['base']['name']} (base) vs {res['new']['name']} (new)",
        "",
        f"- Split: {res['split']} ({res['documents']} filings, sha256 {res['split_sha256'][:16]})",
        f"- Base: config {res['base']['config_hash'][:16]}, runs " + ", ".join(res["base"]["runs"]),
        f"- New: config {res['new']['config_hash'][:16]}, runs " + ", ".join(res["new"]["runs"]),
        "- Paired bootstrap over filings: both sides use the same resampled filings, so the "
        "interval is on the difference.",
        f"- Created: {res['created_at']}",
        "",
        "## Overall",
        "",
        "| Metric | Base | New | Change (points) | 95% CI of change |",
        "|---|---|---|---|---|",
        f"| Accuracy | {_pct(res['base_accuracy'])} | {_pct(res['new_accuracy'])} "
        f"| {_pts(res['delta'])} | {_pts_ci(res['delta_ci95'])} |",
        f"| Hallucination rate | {_pct(res['base']['hallucination_rate'])} "
        f"| {_pct(res['new']['hallucination_rate'])} | {_pts(res['hallucination_delta'])} "
        f"| {_pts_ci(res['hallucination_delta_ci95'])} |",
        "",
        f"Filing-fields that got better: {res['improved']}; got worse: {res['worse']} "
        "(correctness averaged over each side's runs).",
        "",
        "## Fields that changed",
        "",
        "| Field | Base | New | Change (points) | 95% CI | Better | Worse |",
        "|---|---|---|---|---|---|---|",
    ]
    for f in sorted(res["per_field"], key=lambda f: f["delta"] or 0, reverse=True):
        if not f["improved"] and not f["worse"]:
            continue
        lines.append(
            f"| {f['field']} | {_pct(f['base_accuracy'])} | {_pct(f['new_accuracy'])} "
            f"| {_pts(f['delta'])} | {_pts_ci(f['delta_ci95'])} | {f['improved']} "
            f"| {f['worse']} |"
        )
    return "\n".join(lines) + "\n"
