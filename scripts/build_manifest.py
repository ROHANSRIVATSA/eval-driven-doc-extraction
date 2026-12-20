"""Select hospital filings that have both an IRS XML with Schedule H and an IRS PDF,
download both, and write the committed manifest data/manifests/filings.csv.

Selection: Form 990 returns from the IRS e-file indexes whose filer has both hospital
signals in the IRS Business Master File (NTEE E20-E24 and foundation code 12), in a
seeded random order, a fixed number per index year, at most one filing per EIN.
Returns are skipped when the EIN has more than one Form 990 for the same tax period
(an original and an amendment), because the listed PDF may belong to the other one.

XML comes from the GivingTuesday mirror of IRS e-file XML (byte-identical to the IRS
zips on 17 of 17 checked returns); PDFs come from the IRS server.

Inputs (git-ignored, downloaded with --download-inputs):
  data/raw/bmf/eo1.csv .. eo4.csv, data/raw/irs_index/index_<year>.csv

Progress is logged to data/cache/selection_attempts.jsonl, so a rerun resumes.
Rebuilding the dataset later does not need this script: use `hospital990 data fetch`.

Usage: uv run python scripts/build_manifest.py --per-year 110 --seed 20261218
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import pypdfium2 as pdfium

from hospital990.data.manifest import ManifestEntry, sha256_bytes, write_manifest
from hospital990.data.sources import (
    BMF_URL,
    INDEX_URL,
    PROPUBLICA_ORG,
    IndexRow,
    irs_pdf_url,
    iter_990_rows,
    load_hospital_signals,
    mirror_xml_url,
    pdf_file_for_period,
)
from hospital990.labels import parse_labels
from hospital990.remote_zip import USER_AGENT

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CACHE = ROOT / "data" / "cache"
MANIFEST = ROOT / "data" / "manifests" / "filings.csv"
ATTEMPTS = CACHE / "selection_attempts.jsonl"


def http_get(url: str, timeout: float = 300) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def download_inputs(years: list[int]) -> None:
    targets = [(BMF_URL.format(region=r), RAW / "bmf" / f"eo{r}.csv") for r in (1, 2, 3, 4)]
    targets += [(INDEX_URL.format(year=y), RAW / "irs_index" / f"index_{y}.csv") for y in years]
    for url, path in targets:
        if path.exists():
            continue
        status, body = http_get(url)
        if status != 200:
            raise SystemExit(f"download failed ({status}): {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        print(f"downloaded {path.relative_to(ROOT)} ({len(body) / 1e6:.0f} MB)")


def try_filing(row: IndexRow, pause: float) -> dict:
    """Return an attempt record: status 'ok' with manifest fields, or a rejection reason."""
    rec: dict = {"filing_id": row.object_id, "ein": row.ein, "index_year": row.index_year}
    xml_url = mirror_xml_url(row.object_id)
    status, xml_bytes = http_get(xml_url, timeout=60)
    if status != 200 or b"<Return" not in xml_bytes[:2000]:
        return rec | {"status": f"xml_http_{status}"}
    xml = xml_bytes.decode("utf-8-sig", "replace")
    if "<IRS990ScheduleH" not in xml:
        return rec | {"status": "no_schedule_h"}
    labels = parse_labels(xml_bytes)
    if labels["ein"] != row.ein:
        return rec | {"status": "xml_ein_mismatch"}
    status, body = http_get(PROPUBLICA_ORG.format(ein=int(row.ein)), timeout=60)
    time.sleep(pause)
    if status != 200:
        return rec | {"status": f"propublica_http_{status}"}
    pdf_file = pdf_file_for_period(json.loads(body), row.tax_period)
    if not pdf_file:
        return rec | {"status": "no_pdf_listed"}
    pdf_url = irs_pdf_url(pdf_file)
    status, pdf = http_get(pdf_url)
    time.sleep(pause / 2)
    if status != 200 or not pdf.startswith(b"%PDF"):
        return rec | {"status": f"pdf_http_{status}"}
    try:
        pages = len(pdfium.PdfDocument(pdf))
    except pdfium.PdfiumError:
        return rec | {"status": "pdf_unreadable"}
    pdf_path = RAW / "pdf" / pdf_file
    xml_path = RAW / "xml" / f"{row.object_id}.xml"
    for path, data in ((pdf_path, pdf), (xml_path, xml_bytes)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    version = re.search(r'returnVersion="([^"]+)"', xml)
    revenue = labels["total_revenue_cy"]
    entry = ManifestEntry(
        filing_id=row.object_id,
        ein=row.ein,
        name=str(labels["org_name"] or row.name),
        tax_year=int(labels["tax_year"] or 0),
        tax_period=row.tax_period,
        index_year=row.index_year,
        return_version=version.group(1) if version else "",
        irs_batch=row.batch,
        xml_url=xml_url,
        xml_sha256=sha256_bytes(xml_bytes),
        xml_bytes=len(xml_bytes),
        pdf_url=pdf_url,
        pdf_file=pdf_file,
        pdf_sha256=sha256_bytes(pdf),
        pdf_bytes=len(pdf),
        pdf_pages=pages,
        cy_total_revenue=revenue if isinstance(revenue, int) else None,
    )
    return rec | {"status": "ok", "entry": entry.model_dump()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--years", default="2023,2024,2025")
    ap.add_argument("--per-year", type=int, default=110)
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--pause", type=float, default=1.5, help="seconds between API requests")
    ap.add_argument("--download-inputs", action="store_true")
    args = ap.parse_args()
    years = [int(y) for y in args.years.split(",")]

    if args.download_inputs:
        download_inputs(years)
    signals = load_hospital_signals(sorted((RAW / "bmf").glob("eo*.csv")))
    both = {ein for ein, s in signals.items() if s.group == "both"}

    rng = random.Random(args.seed)
    queues: dict[int, list[IndexRow]] = {}
    for y in years:
        all_rows = [
            r for r in iter_990_rows(RAW / "irs_index" / f"index_{y}.csv", y) if r.ein in both
        ]
        per_period = collections.Counter((r.ein, r.tax_period) for r in all_rows)
        rows = [r for r in all_rows if per_period[(r.ein, r.tax_period)] == 1]
        rows.sort(key=lambda r: r.object_id)  # deterministic before shuffling
        rng.shuffle(rows)
        queues[y] = rows
        print(
            f"index {y}: {len(all_rows)} Form 990 returns from filers with both hospital "
            f"signals; {len(all_rows) - len(rows)} skipped (more than one return per period)"
        )

    done: dict[str, dict] = {}
    if ATTEMPTS.exists():
        for line in ATTEMPTS.read_text().splitlines():
            rec = json.loads(line)
            done[rec["filing_id"]] = rec
        print(f"resuming: {len(done)} attempts already logged")
    CACHE.mkdir(parents=True, exist_ok=True)

    selected: list[ManifestEntry] = []
    used_eins: set[str] = set()
    counts: collections.Counter[str] = collections.Counter()
    pos = dict.fromkeys(years, 0)
    with open(ATTEMPTS, "a") as log:
        # Round-robin over years so a partial run stays balanced.
        while any(sum(e.index_year == y for e in selected) < args.per_year for y in years):
            progressed = False
            for y in years:
                if sum(e.index_year == y for e in selected) >= args.per_year:
                    continue
                while pos[y] < len(queues[y]):
                    row = queues[y][pos[y]]
                    pos[y] += 1
                    if row.ein in used_eins:
                        continue
                    rec = done.get(row.object_id)
                    if rec is None:
                        rec = try_filing(row, args.pause)
                        log.write(json.dumps(rec) + "\n")
                        log.flush()
                    counts[rec["status"]] += 1
                    if rec["status"] == "ok":
                        used_eins.add(row.ein)
                        selected.append(ManifestEntry.model_validate(rec["entry"]))
                        n = sum(e.index_year == y for e in selected)
                        print(f"  {y}: {n}/{args.per_year} {row.ein} {rec['entry']['name']}")
                    progressed = True
                    break
            if not progressed:
                print("ran out of candidates")
                break

    write_manifest(selected, MANIFEST)
    summary = {
        "args": vars(args),
        "selected": len(selected),
        "selected_by_index_year": dict(collections.Counter(e.index_year for e in selected)),
        "attempt_outcomes": dict(counts),
    }
    out = ROOT / "results" / "dataset" / "selection_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
