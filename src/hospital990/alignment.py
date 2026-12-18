"""Check that a PDF and its XML are the same return.

1. Identity: EIN and tax period in the IRS PDF file name match the XML.
2. Spot values: page 1 OCR text contains the EIN (12-3456789) and the current-year
   total revenue (1,234,567). OCR can misread a digit, so one missing spot value is
   a warning; both missing, or an identity mismatch, drops the filing.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from hospital990.data.manifest import ManifestEntry
from hospital990.labels import Value


@dataclass
class AlignmentResult:
    filing_id: str
    ok: bool
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def format_ein(ein: str) -> str:
    return f"{ein[:2]}-{ein[2:]}"


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _hamming(a: str, b: str) -> int:
    return sum(x != y for x, y in zip(a, b, strict=False)) + abs(len(a) - len(b))


def check_alignment(
    entry: ManifestEntry, labels: dict[str, Value], page1_text: str
) -> AlignmentResult:
    res = AlignmentResult(entry.filing_id, ok=True)
    m = re.match(r"(\d{9})_(\d{6})_", entry.pdf_file)
    if not m:
        res.problems.append(f"unexpected PDF file name: {entry.pdf_file}")
    else:
        if m.group(1) != labels.get("ein"):
            res.problems.append(f"EIN differs: pdf {m.group(1)} xml {labels.get('ein')}")
        end = labels.get("tax_period_end")
        xml_period = end.strftime("%Y%m") if hasattr(end, "strftime") else None
        if m.group(2) != xml_period:
            res.problems.append(f"tax period differs: pdf {m.group(2)} xml {xml_period}")

    text = page1_text
    flat = _digits(text)
    ein = str(labels.get("ein") or "")
    found_ein = bool(ein) and (format_ein(ein) in text or ein in flat)
    if ein and not found_ein:
        # OCR often misreads one digit (692 -> 602). One differing digit still counts.
        near = [c for c in re.findall(r"\d{2}-\d{7}", text) if _hamming(_digits(c), ein) == 1]
        if near:
            found_ein = True
            res.warnings.append(f"EIN found with one OCR digit difference: {near[0]}")
    revenue = labels.get("total_revenue_cy")
    found_rev = isinstance(revenue, int) and f"{abs(revenue):,}" in text
    if not found_ein:
        res.warnings.append("EIN not found in page 1 OCR text")
    if revenue is None:
        res.warnings.append("no total revenue in XML to spot-check")
    elif not found_rev:
        res.warnings.append("total revenue not found in page 1 OCR text")
    if not found_ein and not found_rev:
        res.problems.append("no spot value found on page 1")
    res.ok = not res.problems
    return res


def ocr_page1(pdf_path: Path, dpi: int = 200) -> str:
    """Tesseract OCR of page 1, via the tesseract command-line program."""
    from hospital990.scans import render_page

    img = render_page(pdf_path, 0, dpi)
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "p1.png"
        img.save(png)
        out = subprocess.run(
            ["tesseract", str(png), "stdout", "--psm", "6"],
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
    return out.stdout
