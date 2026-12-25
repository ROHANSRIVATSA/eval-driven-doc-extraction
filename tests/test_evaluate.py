import datetime as dt
import json

import numpy as np
import pytest

from hospital990.evaluate import (
    SCORED,
    bootstrap,
    doc_matrix,
    evaluate,
    normalize_name,
    outcome,
    report_markdown,
    score_run,
)
from hospital990.fields import FIELDS_BY_NAME as F


@pytest.mark.parametrize(
    ("field", "truth", "pred", "expected"),
    [
        ("total_revenue_cy", 736485460, 736485460, "correct"),
        ("total_revenue_cy", 736485460, 736485461, "correct"),  # $1 rounding tolerance
        ("total_revenue_cy", 736485460, 736485462, "wrong"),
        ("medicare_surplus_shortfall", -1200, -1200, "correct"),
        ("medicare_surplus_shortfall", -1200, 1200, "wrong"),
        ("total_revenue_cy", 5, None, "missed"),
        ("bad_debt_expense", None, None, "correct_null"),
        ("bad_debt_expense", None, 0, "hallucinated"),
        ("total_community_benefit_pct", 0.0803, 0.0803, "correct"),
        ("total_community_benefit_pct", 0.08035, 0.0804, "correct"),  # printed as 8.04
        ("total_community_benefit_pct", 0.0803, 0.0804, "wrong"),
        ("total_community_benefit_pct", 0.0803, 0.0805, "wrong"),
        ("fa_policy", True, True, "correct"),
        ("fa_policy", True, False, "wrong"),
        ("tax_period_end", dt.date(2023, 6, 30), "2023-06-30", "correct"),
        ("ein", "141348692", "141348692", "correct"),
        ("state", "NY", "ny", "correct"),
        ("org_name", "ST PETER'S HOSPITAL", "St. Peter's Hospital", "correct"),
        ("org_name", "ST PETER'S HOSPITAL", "St. Paul's Hospital", "wrong"),
        ("org_name", "ST PETERS HOSPITAL INC", "St Peters Hospital, Inc.", "correct"),
        ("employee_count", 4200, 4201, "wrong"),
    ],
)
def test_outcome_by_type(field, truth, pred, expected):
    assert outcome(F[field], truth, pred) == expected


def test_normalize_name():
    assert normalize_name("A & B Health,  Inc.") == "a and b health inc"


def _labels(fid, **over):
    base = {f.name: None for f in SCORED}
    base.update({"ein": "141348692", "total_revenue_cy": 100, "fa_policy": True})
    base.update(over)
    return base


def _write_run(tmp_path, name, preds, filings, config_hash="c1"):
    d = tmp_path / name
    (d / "predictions").mkdir(parents=True)
    for fid, values in preds.items():
        (d / "predictions" / f"{fid}.json").write_text(
            json.dumps(
                {"filing_id": fid, "variant": "clean", "route": "ocr_text", "values": values}
            )
        )
    meta = {
        "run_id": name,
        "filings": filings,
        "config_hash": config_hash,
        "models": {"cheap": "m"},
        "split": "dev",
        "split_sha256": "s" * 64,
        "git": {"commit": "abc1234def", "dirty": False},
        "failed": [],
        "summary": {
            "usage": {
                "requests": 2,
                "input_tokens": 1000,
                "output_tokens": 50,
                "thinking_tokens": 0,
            },
            "cost_usd_list_price": 0.001,
            "latency_s": {"p50": 1.0, "p95": 2.0},
            "routes": {"ocr_text": 2},
        },
    }
    (d / "run.json").write_text(json.dumps(meta))
    return d


def test_score_run_counts_missing_prediction_as_errors(tmp_path):
    labels = {"a": _labels("a"), "b": _labels("b")}
    d = _write_run(tmp_path, "r1", {"a": _labels("a")}, ["a", "b"])
    rows = score_run(d, labels, ["a", "b"])
    assert len(rows) == 2 * len(SCORED)
    assert {r.outcome for r in rows if r.filing_id == "b"} == {"no_prediction"}
    assert all(r.outcome in ("correct", "correct_null") for r in rows if r.filing_id == "a")


def test_evaluate_averages_runs_and_reports_spread(tmp_path):
    labels = {"a": _labels("a"), "b": _labels("b")}
    good = {"a": _labels("a"), "b": _labels("b")}
    bad = {"a": _labels("a", total_revenue_cy=999, bad_debt_expense=5), "b": _labels("b")}
    r1 = _write_run(tmp_path, "r1", good, ["a", "b"])
    r2 = _write_run(tmp_path, "r2", bad, ["a", "b"])
    res, _ = evaluate([r1, r2], labels, iters=200)
    n = len(SCORED)
    assert res["spread_across_runs"]["accuracy_per_run"] == [1.0, round((2 * n - 2) / (2 * n), 4)]
    assert res["overall"]["outcomes"]["wrong"] == 1
    assert res["overall"]["outcomes"]["hallucinated"] == 1
    rev = next(f for f in res["per_field"] if f["field"] == "total_revenue_cy")
    assert rev["accuracy"] == 0.75  # doc a averages 0.5 over runs, doc b 1.0
    assert res["cost"]["requests_per_document"] == 1.0
    md = report_markdown(res)
    assert "| total_revenue_cy | amount | 75.0% |" in md and "**Overall**" in md


def test_evaluate_refuses_mixed_configs(tmp_path):
    labels = {"a": _labels("a")}
    r1 = _write_run(tmp_path, "r1", {"a": _labels("a")}, ["a"], "c1")
    r2 = _write_run(tmp_path, "r2", {"a": _labels("a")}, ["a"], "c2")
    with pytest.raises(ValueError, match="different configs"):
        evaluate([r1, r2], labels)


def test_bootstrap_resamples_documents_not_fields():
    # Doc 0 all wrong, docs 1-3 all right, 10 fields each. Field-level resampling would give a
    # very tight interval; document-level resampling must reflect only 4 independent units.
    correct = np.array([[0.0] * 10, [1.0] * 10, [1.0] * 10, [1.0] * 10])
    m = {"correct": correct, "null_truth": np.zeros_like(correct), "halluc": np.zeros_like(correct)}
    b = bootstrap(m, iters=2000)
    assert b["accuracy"] == 0.75
    lo, hi = b["accuracy_ci95"]
    assert lo <= 0.5 and hi == 1.0


def test_doc_matrix_marks_null_truth():
    from hospital990.evaluate import Row

    rows = [
        Row("r", "a", "clean", "ocr_text", "f1", "correct_null", None, None),
        Row("r", "a", "clean", "ocr_text", "f2", "hallucinated", None, 3),
    ]
    m = doc_matrix(rows, ["a"], ["f1", "f2"])
    assert m["null_truth"].tolist() == [[1.0, 1.0]]
    assert m["halluc"].tolist() == [[0.0, 1.0]]


def test_compare_is_paired_and_counts_changes(tmp_path):
    from hospital990.evaluate import compare, compare_markdown

    docs = ["a", "b", "c", "d"]
    labels = {d: _labels(d) for d in docs}
    base_preds = {d: _labels(d, total_revenue_cy=999) for d in docs}  # revenue wrong everywhere
    new_preds = {d: _labels(d) for d in docs}
    new_preds["d"] = _labels("d", fa_policy=False)  # new breaks one other field
    base = score_run(_write_run(tmp_path, "b1", base_preds, docs), labels, docs)
    new = score_run(_write_run(tmp_path, "n1", new_preds, docs, "c2"), labels, docs)
    res = compare(base, new, docs, iters=500)
    assert res["improved"] == 4 and res["worse"] == 1
    n = len(SCORED)
    assert res["delta"] == round(3 / (4 * n), 4)
    rev = next(f for f in res["per_field"] if f["field"] == "total_revenue_cy")
    assert rev["delta"] == 1.0 and rev["delta_ci95"] == [1.0, 1.0]  # paired: no resample noise
    fa = next(f for f in res["per_field"] if f["field"] == "fa_policy")
    assert fa["delta"] == -0.25 and fa["worse"] == 1
    res |= {
        "created_at": "t",
        "split": "dev",
        "split_sha256": "s" * 64,
        "base": {"name": "b", "runs": ["b1"], "config_hash": "c1", "hallucination_rate": 0.0},
        "new": {"name": "n", "runs": ["n1"], "config_hash": "c2", "hallucination_rate": 0.0},
    }
    md = compare_markdown(res)
    assert "| total_revenue_cy | 0.0% | 100.0% | +100.0 |" in md
    assert "| ein |" not in md  # unchanged fields are left out
