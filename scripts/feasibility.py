"""Phase 1 feasibility check: how many hospital filings have both an e-file XML and a PDF.

Inputs (downloaded beforehand into data/raw, git-ignored):
  data/raw/irs_index/index_<year>.csv  from https://apps.irs.gov/pub/epostcard/990/xml/<year>/
  data/raw/bmf/eo1.csv .. eo4.csv      from https://www.irs.gov/pub/irs-soi/eo<n>.csv

Steps, for a fixed random sample of Form 990 filings by likely hospitals:
  1. Hospital candidates from the IRS Business Master File: NTEE code E20-E24 or
     foundation code 12 (hospital, section 170(b)(1)(A)(iii)).
  2. Read each sampled XML out of the remote IRS zip and check for IRS990ScheduleH.
  3. Ask the ProPublica API whether a PDF exists for that EIN and tax period.
  4. Confirm the PDF file exists on the IRS server (HEAD request only).
  5. Download a few PDFs and check whether they have a text layer.

Usage: uv run python scripts/feasibility.py --per-year 50 --seed 7
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import random
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from hospital990.remote_zip import USER_AGENT, member_index, open_remote_zip, read_member

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "results" / "feasibility"
XML_BASE = "https://apps.irs.gov/pub/epostcard/990/xml"
IRS_PDF_BASE = "https://apps.irs.gov/pub/epostcard/cor"
PROPUBLICA = "https://projects.propublica.org/nonprofits/api/v2/organizations/{ein}.json"
DOWNLOADS_PAGE = "https://www.irs.gov/charities-non-profits/form-990-series-downloads"


def get(url: str, method: str = "GET", timeout: float = 60) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read() if method == "GET" else b""
    except urllib.error.HTTPError as e:
        return e.code, b""


def load_hospital_candidates() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for region in (1, 2, 3, 4):
        with open(RAW / "bmf" / f"eo{region}.csv", newline="", encoding="latin-1") as f:
            for row in csv.DictReader(f):
                ntee = (row["NTEE_CD"] or "").strip()
                foundation = (row["FOUNDATION"] or "").strip()
                if ntee.startswith("E2") or foundation == "12":
                    out[row["EIN"].zfill(9)] = {"ntee": ntee, "foundation": foundation}
    return out


def signal_group(info: dict[str, str]) -> str:
    ntee = info["ntee"].startswith("E2")
    fnd = info["foundation"] == "12"
    return "both" if ntee and fnd else ("ntee_only" if ntee else "foundation_only")


def load_index(year: int, hospitals: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    rows = []
    with open(RAW / "irs_index" / f"index_{year}.csv", newline="", encoding="latin-1") as f:
        for row in csv.DictReader(f):
            ein = row["EIN"].zfill(9)
            if row["RETURN_TYPE"] == "990" and ein in hospitals:
                rows.append(
                    {
                        "index_year": str(year),
                        "ein": ein,
                        "tax_period": row["TAX_PERIOD"],
                        "object_id": row["OBJECT_ID"],
                        "batch": (row.get("XML_BATCH_ID") or "").strip(),
                        "name": row["TAXPAYER_NAME"],
                        "group": signal_group(hospitals[ein]),
                    }
                )
    return rows


def zip_url(year: str, batch: str) -> str:
    # Some index rows give batch IDs with a lowercase suffix (2024_TEOS_XML_04a);
    # the published zip names are uppercase.
    return f"{XML_BASE}/{year}/{batch[:-1] + batch[-1].upper()}.zip"


def published_zips(year: str) -> list[str]:
    _, html = get(DOWNLOADS_PAGE)
    pattern = rf"https?://apps\.irs\.gov/pub/epostcard/990/xml/{year}/[^\"]+\.zip"
    return sorted(set(re.findall(pattern, html.decode("utf-8", "replace"))))


def first(xml: str, tag: str) -> str | None:
    m = re.search(rf"<{tag}>([^<]*)</{tag}>", xml)
    return m.group(1) if m else None


def check_xml(sample: list[dict]) -> None:
    """Fill has_sched_h, revenue, and XML stats for each sampled filing, in place."""
    by_zip: dict[str, list[dict]] = collections.defaultdict(list)
    no_batch: list[dict] = []
    for r in sample:
        (by_zip[zip_url(r["index_year"], r["batch"])] if r["batch"] else no_batch).append(r)
    if no_batch:  # the 2023 index has no XML_BATCH_ID column: scan each zip's directory
        wanted = {r["object_id"]: r for r in no_batch}
        for year in sorted({r["index_year"] for r in no_batch}):
            for url in published_zips(year):
                zf, _ = open_remote_zip(url)
                for oid in member_index(zf).keys() & wanted.keys():
                    by_zip[url].append(wanted.pop(oid))
    missing: list[tuple[str, dict]] = []
    for url, items in by_zip.items():
        missing += [(url, r) for r in read_from_zip(url, items)]
    # The index can name one zip for a month the server splits into several
    # (2025_TEOS_XML_05A in the index; 05A and 05B on the server). Search siblings.
    for url, r in missing:
        month = url.rsplit("/", 1)[-1][: len("2025_TEOS_XML_05")]
        for sibling in published_zips(r["index_year"]):
            name = sibling.rsplit("/", 1)[-1]
            if name.startswith(month) and sibling != url and not read_from_zip(sibling, [r]):
                break


def read_from_zip(url: str, items: list[dict]) -> list[dict]:
    """Fill XML facts for items found in the zip at url. Returns the items not found."""
    zf, reader = open_remote_zip(url)
    index = member_index(zf)
    not_found = []
    for r in items:
        member = index.get(r["object_id"])
        r["xml_found"] = member is not None
        if member is None:
            not_found.append(r)
            continue
        r["xml_zip"] = url.rsplit("/", 1)[-1]
        xml = read_member(zf, member).decode("utf-8-sig", "replace")
        r["xml_kb"] = len(xml) // 1024
        r["has_sched_h"] = "<IRS990ScheduleH" in xml
        rev = first(xml, "CYTotalRevenueAmt")
        r["cy_total_revenue"] = int(rev) if rev and rev.lstrip("-").isdigit() else None
    found = len(items) - len(not_found)
    print(f"  {url.rsplit('/', 1)[-1]}: {found}/{len(items)} found, {reader.requests} requests")
    return not_found


def check_propublica(sample: list[dict], pause: float) -> None:
    for r in sample:
        if not r.get("has_sched_h"):
            continue
        status, body = get(PROPUBLICA.format(ein=int(r["ein"])))
        time.sleep(pause)
        r["pp_status"] = status
        if status != 200:
            continue
        data = json.loads(body)
        filings = data.get("filings_with_data", []) + data.get("filings_without_data", [])
        match = [f for f in filings if str(f.get("tax_prd")) == r["tax_period"]]
        r["pp_has_period"] = bool(match)
        pdf = next((f.get("pdf_url") for f in match if f.get("pdf_url")), None)
        if pdf:
            path = urllib.parse.parse_qs(urllib.parse.urlparse(pdf).query).get("path", [""])[0]
            r["pdf_file"] = path.rsplit("/", 1)[-1]
            r["pdf_source_style"] = "bulk" if path.startswith("download990pdf") else "IRS"


def check_irs_pdf(sample: list[dict], pause: float) -> None:
    for r in sample:
        if r.get("pdf_file"):
            status, _ = get(f"{IRS_PDF_BASE}/{r['pdf_file']}", method="HEAD")
            r["irs_pdf_status"] = status
            time.sleep(pause)


def check_text_layer(sample: list[dict], per_year: int, dest: Path) -> None:
    import pypdfium2 as pdfium

    dest.mkdir(parents=True, exist_ok=True)
    seen: collections.Counter[str] = collections.Counter()
    for r in sample:
        if r.get("irs_pdf_status") != 200 or seen[r["index_year"]] >= per_year:
            continue
        seen[r["index_year"]] += 1
        path = dest / r["pdf_file"]
        if not path.exists():
            status, body = get(f"{IRS_PDF_BASE}/{r['pdf_file']}", timeout=300)
            if status != 200:
                continue
            path.write_bytes(body)
        doc = pdfium.PdfDocument(str(path))
        pages = len(doc)
        text_pages = sum(
            len(doc[i].get_textpage().get_text_range().strip()) > 50 for i in range(pages)
        )
        r["pdf_pages"] = pages
        r["pdf_text_pages"] = text_pages
        r["pdf_title"] = doc.get_metadata_dict().get("Title", "")
        r["pdf_mb"] = round(path.stat().st_size / 1e6, 1)
        doc.close()


def revenue_bucket(rev: int | None) -> str:
    if rev is None:
        return "unknown"
    for limit, label in [(100e6, "<100M"), (500e6, "100M-500M"), (1e9, "500M-1B")]:
        if rev < limit:
            return label
    return ">=1B"


def summarize(population: dict[str, collections.Counter], sample: list[dict]) -> dict:
    def rate(rows: list[dict], key: str) -> str:
        n = sum(1 for r in rows if r.get(key))
        return f"{n}/{len(rows)}"

    years = sorted(population)
    summary: dict = {"by_index_year": {}, "by_signal_group": {}, "by_revenue": {}}
    for y in years:
        rows = [r for r in sample if r["index_year"] == y]
        h = [r for r in rows if r.get("has_sched_h")]
        n_h = len(h)
        n_pdf = sum(r.get("irs_pdf_status") == 200 for r in h)
        cand = sum(population[y].values())
        summary["by_index_year"][y] = {
            "candidate_990s": cand,
            "sampled": len(rows),
            "xml_found": rate(rows, "xml_found"),
            "has_schedule_h": f"{n_h}/{len(rows)}",
            "schedule_h_with_irs_pdf": f"{n_pdf}/{n_h}",
            "est_hospital_filings": round(cand * n_h / max(1, len(rows))),
            "est_pairs": round(cand * n_pdf / max(1, len(rows))),
        }
    for g in ("both", "ntee_only", "foundation_only"):
        rows = [r for r in sample if r["group"] == g]
        summary["by_signal_group"][g] = {
            "candidates_all_years": sum(population[y][g] for y in years),
            "has_schedule_h": rate(rows, "has_sched_h"),
        }
    h = [r for r in sample if r.get("has_sched_h")]
    for b in ("<100M", "100M-500M", "500M-1B", ">=1B", "unknown"):
        rows = [r for r in h if revenue_bucket(r.get("cy_total_revenue")) == b]
        if rows:
            ok = sum(r.get("irs_pdf_status") == 200 for r in rows)
            summary["by_revenue"][b] = {"schedule_h": len(rows), "with_irs_pdf": ok}
    checked = [r for r in sample if "pdf_pages" in r]
    summary["pdf_text_layer"] = {
        "pdfs_checked": len(checked),
        "pdfs_with_any_text_page": sum(r["pdf_text_pages"] > 0 for r in checked),
        "titles": dict(collections.Counter(r["pdf_title"] for r in checked)),
        "pages_min_max": [
            min((r["pdf_pages"] for r in checked), default=0),
            max((r["pdf_pages"] for r in checked), default=0),
        ],
    }
    summary["pdf_source_style"] = dict(
        collections.Counter(r["pdf_source_style"] for r in h if r.get("pdf_source_style"))
    )
    summary["propublica_errors"] = sum(r.get("pp_status", 200) != 200 for r in h)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--years", default="2023,2024,2025")
    ap.add_argument("--per-year", type=int, default=50)
    ap.add_argument("--pdf-text-checks-per-year", type=int, default=4)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--pause", type=float, default=1.5, help="seconds between API requests")
    args = ap.parse_args()

    hospitals = load_hospital_candidates()
    rng = random.Random(args.seed)
    population: dict[str, collections.Counter] = {}
    sample: list[dict] = []
    for year in map(int, args.years.split(",")):
        rows = load_index(year, hospitals)
        population[str(year)] = collections.Counter(r["group"] for r in rows)
        sample += rng.sample(rows, min(args.per_year, len(rows)))
        print(f"index {year}: {len(rows)} candidate 990s, sampled {args.per_year}")

    print("Reading XML from IRS zips...")
    check_xml(sample)
    print("Querying ProPublica for PDFs...")
    check_propublica(sample, args.pause)
    print("Checking PDFs on the IRS server...")
    check_irs_pdf(sample, args.pause / 3)
    print("Checking PDF text layers...")
    check_text_layer(sample, args.pdf_text_checks_per_year, RAW / "pdf_probe")

    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    ).stdout.strip()
    result = {
        "date": dt.date.today().isoformat(),
        "git_commit": commit,
        "git_dirty": bool(
            subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=no"],
                capture_output=True,
                text=True,
                cwd=ROOT,
            ).stdout.strip()
        ),
        "args": vars(args),
        "bmf_hospital_candidates": len(hospitals),
        "summary": summarize(population, sample),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "feasibility_summary.json").write_text(json.dumps(result, indent=2) + "\n")
    fields = [
        "index_year",
        "ein",
        "tax_period",
        "object_id",
        "name",
        "group",
        "xml_found",
        "xml_zip",
        "has_sched_h",
        "cy_total_revenue",
        "pp_has_period",
        "pdf_file",
        "pdf_source_style",
        "irs_pdf_status",
        "pdf_pages",
        "pdf_text_pages",
        "pdf_title",
    ]
    with open(OUT / "feasibility_sample.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(sample)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
