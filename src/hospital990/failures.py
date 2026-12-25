"""Failures export for hand annotation (Phase 4). This module does not categorize.

One row per (filing, field) that was not correct in at least one run, with what each run
predicted, the PDF page that holds the field, an OCR snippet from that page, and the
trace path. "note" and "category" are left empty for the annotator.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from hospital990.evaluate import CORRECT
from hospital990.fields import FIELDS_BY_NAME, FieldSpec, FieldType

COLUMNS = [
    "filing_id",
    "field",
    "field_type",
    "form_line",
    "variant",
    "route",
    "expected",
    "predicted",
    "outcomes",
    "runs_failed",
    "pdf_path",
    "pdf_page",
    "snippet_found_by",
    "snippet",
    "trace",
    "note",
    "category",
]


def page_key(spec: FieldSpec) -> str:
    """Which of the five selected pages holds a field, from its form line."""
    line = spec.form_line
    if line.startswith("Sch H Part V"):
        return "sch_h_p3"
    if line.startswith(("Sch H Part III", "Sch H Part II")):
        return "sch_h_p2"
    if line.startswith("Sch H"):
        return "sch_h_p1"
    if line.startswith("Part III"):
        return "f990_p2"
    return "f990_p1"


def _value_forms(spec: FieldSpec, value: Any) -> list[str]:
    """How a value may be printed on the form."""
    if value is None or isinstance(value, bool):
        return []
    if spec.type == FieldType.AMOUNT and isinstance(value, int):
        s = f"{abs(value):,}"
        return [s, f"({s})"] if value < 0 else [s]
    if spec.type == FieldType.PERCENT:
        return [f"{100 * float(value):.2f}"]
    if spec.type in (FieldType.COUNT, FieldType.YEAR):
        return [str(value)]
    if spec.type == FieldType.ID:
        d = re.sub(r"\D", "", str(value))
        return [f"{d[:2]}-{d[2:]}", d] if len(d) == 9 else [d]
    if spec.type == FieldType.DATE:
        return [str(value)]
    return [str(value)] if len(str(value)) >= 2 else []


# Printed label text for fields whose form line has no line number.
_LABEL_TEXT = {
    "org_name": r"name of organization",
    "state": r"city or town",
    "hospital_facilities_count": r"how many hospital facilities",
    "gross_receipts": r"gross receipts",
}


def _line_label(spec: FieldSpec) -> re.Pattern[str] | None:
    if spec.name in _LABEL_TEXT:
        return re.compile(_LABEL_TEXT[spec.name], re.I)
    m = re.search(r"line (\d+)([a-z]?)", spec.form_line)
    if not m:
        return None
    num, letter = m.groups()
    pats = [rf"(^|\s){num}{letter}(\s|\b)"]
    if letter:  # table rows print only the letter: "k Total, add lines 7d and 7j"
        pats.append(rf"^\W*{letter}[\s_.]")
    return re.compile("|".join(pats), re.I)


def find_snippet(spec: FieldSpec, text: str, expected: Any, predicted: Any) -> tuple[str, str]:
    """(how it was found, snippet). Tries the expected value, then the predicted value,
    then the form line number."""
    lines = text.splitlines()
    for how, value in (("expected_value", expected), ("predicted_value", predicted)):
        for form in _value_forms(spec, value):
            if len(form) < 3:  # "0" or "12" would match almost any line
                continue
            pat = re.compile(rf"(?<![\d,.]){re.escape(form)}(?![\d,])")
            for i, ln in enumerate(lines):
                if pat.search(ln):
                    return how, " | ".join(lines[max(0, i - 1) : i + 2])
    label = _line_label(spec)
    if label is not None:
        for i, ln in enumerate(lines):
            if label.search(ln):
                return "line_label", " | ".join(lines[i : i + 2])
    return "none", ""


def _ocr_text(cache_dir: Path, filing_id: str, variant: str, page: int, dpi: int) -> str:
    sub = "clean" if variant == "clean" else "scan-*"
    for path in sorted((cache_dir / "ocr" / filing_id).glob(f"{sub}/page-{dpi}-{page}.json")):
        return json.loads(path.read_text())["text"]
    return ""


def build_failures(
    rows: Iterable[dict[str, Any]],
    *,
    runs_dir: Path,
    cache_dir: Path,
    raw_rel: dict[str, str],
    ocr_dpi: int,
) -> list[dict[str, Any]]:
    """rows: per-run outcome rows from `hospital990 eval` (the .rows.jsonl file)."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        grouped[(r["filing_id"], r["field"])].append(r)
    out = []
    pred_cache: dict[tuple[str, str], dict[str, Any]] = {}
    for (fid, field), rs in sorted(grouped.items()):
        failed = [r for r in rs if r["outcome"] not in CORRECT]
        if not failed:
            continue
        spec = FIELDS_BY_NAME[field]
        run = failed[0]["run"]
        key = (run, fid)
        if key not in pred_cache:
            p = runs_dir / run / "predictions" / f"{fid}.json"
            pred_cache[key] = json.loads(p.read_text()) if p.exists() else {}
        rec = pred_cache[key]
        pk = page_key(spec)
        page = (rec.get("pages") or {}).get(pk)
        variant = failed[0]["variant"]
        text = "" if page is None else _ocr_text(cache_dir, fid, variant, page, ocr_dpi)
        how, snippet = find_snippet(spec, text, failed[0]["truth"], failed[0]["pred"])
        preds = []
        for r in rs:
            preds.append(f"{r['run']}: {r['outcome']} {json.dumps(r['pred'], default=str)}")
        out.append(
            {
                "filing_id": fid,
                "field": field,
                "field_type": spec.type.value,
                "form_line": spec.form_line,
                "variant": variant,
                "route": failed[0]["route"],
                "expected": json.dumps(failed[0]["truth"], default=str),
                "predicted": json.dumps(failed[0]["pred"], default=str),
                "outcomes": " ; ".join(preds),
                "runs_failed": f"{len(failed)}/{len(rs)}",
                "pdf_path": raw_rel.get(fid, ""),
                "pdf_page": "" if page is None else page + 1,
                "snippet_found_by": how,
                "snippet": snippet[:400],
                "trace": f"results/runs/{run}/traces/{fid}.jsonl",
                "note": "",
                "category": "",
            }
        )
    return out


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- after annotation


def count_categories(path: Path) -> tuple[list[tuple[str, int]], int, int, list[str]]:
    """(category counts, annotated rows, total rows, annotators) from an annotated failures
    CSV. A row may list several categories separated by ';'. The optional "annotator"
    column records who assigned them."""
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    counts: Counter[str] = Counter()
    annotated = 0
    for r in rows:
        cats = [c.strip() for c in (r.get("category") or "").split(";") if c.strip()]
        if cats:
            annotated += 1
        counts.update(cats)
    annotators = sorted({(r.get("annotator") or "").strip() for r in rows} - {""})
    return counts.most_common(), annotated, len(rows), annotators


def categories_markdown(
    counts: list[tuple[str, int]],
    annotated: int,
    total: int,
    source: str,
    annotators: list[str] | None = None,
) -> str:
    who = "; ".join(annotators) if annotators else "not recorded"
    lines = [
        "# Error analysis",
        "",
        f"Source: `{source}`. {annotated} of {total} failures annotated. Annotator: {who}.",
        f"A failure can carry more than one category, so counts can sum to more than {annotated}.",
        "",
        "| Category | Failures | Share of annotated |",
        "|---|---|---|",
    ]
    for cat, n in counts:
        share = f"{100 * n / annotated:.1f}%" if annotated else "n/a"
        lines.append(f"| {cat} | {n} | {share} |")
    return "\n".join(lines) + "\n"
