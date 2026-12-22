import csv
import json

from hospital990.failures import (
    build_failures,
    categories_markdown,
    count_categories,
    find_snippet,
    page_key,
    write_csv,
)
from hospital990.fields import FIELDS_BY_NAME as F


def test_page_key_from_form_line():
    assert page_key(F["total_revenue_cy"]) == "f990_p1"
    assert page_key(F["ein"]) == "f990_p1"
    assert page_key(F["total_community_benefit_net"]) == "sch_h_p1"
    assert page_key(F["bad_debt_expense"]) == "sch_h_p2"
    assert page_key(F["hospital_facilities_count"]) == "sch_h_p3"


def test_find_snippet_prefers_expected_then_predicted_then_line():
    text = "header\n12 Total revenue 155,731,638 195,166,853\nfooter"
    how, snip = find_snippet(F["total_revenue_cy"], text, 195166853, 1)
    assert how == "expected_value" and "195,166,853" in snip
    how, _ = find_snippet(F["total_revenue_cy"], text, 999, 155731638)
    assert how == "predicted_value"
    how, snip = find_snippet(F["total_revenue_cy"], text, 999, 998)
    assert how == "line_label" and snip.startswith("12 Total")
    assert find_snippet(F["fa_policy"], "nothing", True, False) == ("none", "")
    # Short values and partial digit matches do not count as finding the value.
    how, _ = find_snippet(F["employee_count"], "DLN: 93493135082553\n5 Total employees", 0, None)
    assert how == "line_label"
    how, _ = find_snippet(F["total_revenue_cy"], "1,195,166,853", 195166853, None)
    assert how != "expected_value"
    # Table rows print only their letter; OCR may keep the label and drop the amounts.
    text = "j Total. Other Benefits 2.620 %\nk_ Total, Add ines 74 ane 7} 10.200 %"
    how, snip = find_snippet(F["total_community_benefit_net"], text, 2093748, None)
    assert how == "line_label" and snip.startswith("k_ Total")
    how, snip = find_snippet(F["state"], "x\nCity or town, state\nST LOUIS, MO 63145", "MO", "MI")
    assert how == "line_label" and "ST LOUIS" in snip


def _row(run, fid, field, outcome, truth, pred):
    return {
        "run": run,
        "filing_id": fid,
        "variant": "clean",
        "route": "ocr_text",
        "field": field,
        "outcome": outcome,
        "truth": truth,
        "pred": pred,
    }


def test_build_failures_one_row_per_failed_pair(tmp_path):
    runs, cache = tmp_path / "runs", tmp_path / "cache"
    pred = {"pages": {"f990_p1": 0, "f990_p2": 1, "sch_h_p1": 4, "sch_h_p2": 5, "sch_h_p3": 6}}
    for run in ("r1", "r2"):
        (runs / run / "predictions").mkdir(parents=True)
        (runs / run / "predictions" / "a.json").write_text(json.dumps(pred))
    (cache / "ocr" / "a" / "clean").mkdir(parents=True)
    (cache / "ocr" / "a" / "clean" / "page-200-0.json").write_text(
        json.dumps({"text": "12 Total revenue 10 169,068,469", "mean_conf": 80, "words": 5})
    )
    rows = [
        _row("r1", "a", "total_revenue_cy", "wrong", 169868469, 169068469),
        _row("r2", "a", "total_revenue_cy", "correct", 169868469, 169868469),
        _row("r1", "a", "ein", "correct", "1", "1"),
        _row("r2", "a", "ein", "correct", "1", "1"),
    ]
    out = build_failures(
        rows, runs_dir=runs, cache_dir=cache, raw_rel={"a": "data/raw/a.pdf"}, ocr_dpi=200
    )
    assert len(out) == 1
    r = out[0]
    assert r["runs_failed"] == "1/2" and r["pdf_page"] == 1 and r["pdf_path"] == "data/raw/a.pdf"
    assert r["snippet_found_by"] == "predicted_value"  # OCR shows the wrong digit
    assert r["note"] == "" and r["category"] == ""
    write_csv(out, tmp_path / "f.csv")
    assert next(csv.DictReader((tmp_path / "f.csv").open()))["field"] == "total_revenue_cy"


def test_count_categories_allows_several_per_row(tmp_path):
    path = tmp_path / "a.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["filing_id", "category"])
        w.writeheader()
        w.writerows(
            [
                {"filing_id": "1", "category": "ocr digit; table"},
                {"filing_id": "2", "category": "ocr digit"},
                {"filing_id": "3", "category": ""},
            ]
        )
    counts, annotated, total, who = count_categories(path)
    assert counts == [("ocr digit", 2), ("table", 1)] and (annotated, total) == (2, 3)
    assert who == []
    md = categories_markdown(counts, annotated, total, "a.csv", ["Rohan"])
    assert "| ocr digit | 2 | 100.0% |" in md and "Annotator: Rohan." in md
