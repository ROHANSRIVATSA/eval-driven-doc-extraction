"""Page access, OCR, and page finding.

Every IRS PDF is page images with no text layer, so pages are found by OCR of a thin
strip at the top of each page, where the form prints headers such as
"Schedule H (Form 990) 2021 Page 2". All 33 fields sit on five pages:
Form 990 pages 1 and 2, and Schedule H pages 1 to 3.

For the "scan" variant every page gets synthetic scan noise before anything reads it,
including page finding, so the pipeline never sees the clean page.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from hospital990.scans import NoiseConfig, add_scan_noise, page_seed

PAGE_KEYS = ("f990_p1", "f990_p2", "sch_h_p1", "sch_h_p2", "sch_h_p3")
PAGE_TITLES = {
    "f990_p1": "Form 990 page 1 (header, Part I summary)",
    "f990_p2": "Form 990 page 2 (Part III program service accomplishments)",
    "sch_h_p1": "Schedule H page 1 (Part I financial assistance and community benefit)",
    "sch_h_p2": "Schedule H page 2 (Parts II and III, bad debt and Medicare)",
    "sch_h_p3": "Schedule H page 3 (Part V Section A, hospital facilities)",
}


class Document:
    """Pages of one filing, clean or with deterministic synthetic scan noise."""

    def __init__(self, filing_id: str, pdf_path: Path, variant: str, noise: NoiseConfig):
        import pypdfium2 as pdfium

        if variant not in ("clean", "scan"):
            raise ValueError(f"unknown variant {variant!r}")
        self.filing_id = filing_id
        self.variant = variant
        self.noise = noise
        self._pdf = pdfium.PdfDocument(str(pdf_path))

    def __len__(self) -> int:
        return len(self._pdf)

    def close(self) -> None:
        self._pdf.close()

    def text_layer(self, page: int) -> str:
        tp = self._pdf[page].get_textpage()
        try:
            return tp.get_text_range()
        finally:
            tp.close()

    def page_image(self, page: int, dpi: int) -> Image.Image:
        """Grayscale page. Scan noise is drawn at the noise config's dpi, then resized."""
        if self.variant == "clean":
            return self._pdf[page].render(scale=dpi / 72).to_pil().convert("L")
        base = self._pdf[page].render(scale=self.noise.dpi / 72).to_pil()
        noisy, _ = add_scan_noise(base, self.noise, page_seed(self.filing_id, page))
        if dpi == self.noise.dpi:
            return noisy
        w, h = noisy.size
        size = (round(w * dpi / self.noise.dpi), round(h * dpi / self.noise.dpi))
        return noisy.resize(size, Image.Resampling.LANCZOS)


@dataclass
class OcrResult:
    text: str
    mean_conf: float  # mean Tesseract word confidence, 0 to 100
    words: int


def ocr_image(img: Image.Image, psm: int = 6) -> OcrResult:
    """Tesseract OCR via its command-line program; returns text and word confidence."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "page.png"
        img.save(png)
        out = subprocess.run(
            ["tesseract", str(png), "stdout", "--psm", str(psm), "tsv"],
            capture_output=True,
            text=True,
            check=True,
            timeout=300,
        ).stdout
    return parse_tsv(out)


def parse_tsv(tsv: str) -> OcrResult:
    rows = list(csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE))
    lines: dict[tuple[str, str, str], list[str]] = {}
    confs: list[float] = []
    for r in rows:
        word = (r.get("text") or "").strip()
        if not word:
            continue
        conf = float(r.get("conf") or -1)
        if conf >= 0:
            confs.append(conf)
        lines.setdefault((r["block_num"], r["par_num"], r["line_num"]), []).append(word)
    text = "\n".join(" ".join(ws) for ws in lines.values())
    mean = sum(confs) / len(confs) if confs else 0.0
    return OcrResult(text=text, mean_conf=mean, words=len(confs))


def strip_text(doc: Document, page: int, dpi: int, height: float) -> str:
    img = doc.page_image(page, dpi)
    w, h = img.size
    return " ".join(ocr_image(img.crop((0, 0, w, max(1, int(h * height))))).text.split())


# Scan noise often drops the first letter ("CHEDULEH Hospitals"), so "s" is optional.
_SCH_H_PAGE = re.compile(r"s?chedule\s*h\s*\(form\s*990\).{0,20}?page\s*([0-9])", re.I)
_SCH_H_FIRST = re.compile(r"s?chedule\s*h.{0,40}hospitals", re.I)
# Section titles printed at the top of Schedule H pages 2 and 3, for when "Page N" is unreadable.
_SCH_H_TITLES = {
    2: re.compile(r"community\s*building\s*activities", re.I),
    3: re.compile(r"facility\s*[a-z]{0,3}nformation(?!\s*\(cont)", re.I),
}
_F990_PAGE = re.compile(r"form\s*990\s*\(\d{4}\)\s*page\s*([0-9]+)", re.I)


@dataclass
class PageMap:
    pages: dict[str, int | None]  # 0-based page index per PAGE_KEYS entry
    notes: list[str] = field(default_factory=list)

    @property
    def found(self) -> list[int]:
        return sorted({p for p in self.pages.values() if p is not None})

    @property
    def missing(self) -> list[str]:
        return [k for k in PAGE_KEYS if self.pages.get(k) is None]


def find_pages(strips: list[str]) -> PageMap:
    """Locate the five pages from the top-strip OCR text of every page."""
    notes: list[str] = []
    pages: dict[str, int | None] = dict.fromkeys(PAGE_KEYS)
    pages["f990_p1"] = 0
    f990_p2 = [i for i, s in enumerate(strips) if (m := _F990_PAGE.search(s)) and m.group(1) == "2"]
    pages["f990_p2"] = f990_p2[0] if f990_p2 else 1
    if not f990_p2:
        notes.append("Form 990 page 2 header not read; assumed PDF page 2")

    sch: dict[int, int] = {}
    for i, s in enumerate(strips):
        m = _SCH_H_PAGE.search(s)
        if m and int(m.group(1)) in (2, 3) and int(m.group(1)) not in sch:
            sch[int(m.group(1))] = i
    for n, title in _SCH_H_TITLES.items():
        if n not in sch:
            hits = [i for i, s in enumerate(strips) if title.search(s)]
            if hits:
                sch[n] = hits[0]
                notes.append(f"Schedule H page {n} found by its section title")
    first = [i for i, s in enumerate(strips) if _SCH_H_FIRST.search(s)]
    if first:
        pages["sch_h_p1"] = first[0]
    elif 2 in sch:
        pages["sch_h_p1"] = sch[2] - 1
        notes.append("Schedule H page 1 title not read; used the page before page 2")
    elif 3 in sch:
        pages["sch_h_p1"] = sch[3] - 2
        notes.append("Schedule H page 1 title not read; used two pages before page 3")
    p1 = pages["sch_h_p1"]
    for n in (2, 3):
        key = f"sch_h_p{n}"
        if n in sch:
            pages[key] = sch[n]
        elif p1 is not None and p1 + n - 1 < len(strips):
            pages[key] = p1 + n - 1
            notes.append(f"Schedule H page {n} header not read; used page 1 + {n - 1}")
    if p1 is None:
        notes.append("Schedule H not found")
    return PageMap(pages=pages, notes=notes)


def locate_pages(read_strip: Callable[[int], str], n_pages: int) -> tuple[PageMap, int]:
    """Read page-top strips in order and stop once Schedule H page 3 has been read.

    Schedule H sits a third of the way into a filing, so this reads about 40% of the
    strips. Unread strips count as blank. Returns the page map and the strips read.
    """
    strips = [""] * n_pages
    for i in range(n_pages):
        strips[i] = read_strip(i)
        if i < 2:
            continue
        pm = find_pages(strips[: i + 1])
        p3 = pm.pages["sch_h_p3"]
        if p3 is not None and i >= p3:
            return find_pages(strips), i + 1
    return find_pages(strips), n_pages
