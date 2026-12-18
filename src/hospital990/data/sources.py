"""Where filings come from: IRS Business Master File, IRS e-file index and zips,
ProPublica API (PDF file names), and the IRS server (PDF files)."""

from __future__ import annotations

import csv
import urllib.parse
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

XML_BASE = "https://apps.irs.gov/pub/epostcard/990/xml"
IRS_PDF_BASE = "https://apps.irs.gov/pub/epostcard/cor"
XML_MIRROR = (
    "https://gt990datalake-rawdata.s3.amazonaws.com/EfileData/XmlFiles/{object_id}_public.xml"
)
PROPUBLICA_ORG = "https://projects.propublica.org/nonprofits/api/v2/organizations/{ein}.json"
DOWNLOADS_PAGE = "https://www.irs.gov/charities-non-profits/form-990-series-downloads"
BMF_URL = "https://www.irs.gov/pub/irs-soi/eo{region}.csv"
INDEX_URL = XML_BASE + "/{year}/index_{year}.csv"


@dataclass(frozen=True)
class HospitalSignal:
    """Hospital signals from the IRS Business Master File for one EIN."""

    ntee: str
    foundation: str

    @property
    def group(self) -> str:
        ntee = self.ntee.startswith("E2")
        fnd = self.foundation == "12"
        if ntee and fnd:
            return "both"
        return "ntee_only" if ntee else "foundation_only"


@dataclass(frozen=True)
class IndexRow:
    """One Form 990 return listed in an IRS e-file index."""

    index_year: int
    ein: str
    tax_period: str
    object_id: str
    batch: str
    name: str


def load_hospital_signals(bmf_files: Iterable[Path]) -> dict[str, HospitalSignal]:
    """EINs with NTEE code E20-E24 or foundation code 12 (hospital, 170(b)(1)(A)(iii))."""
    out: dict[str, HospitalSignal] = {}
    for path in bmf_files:
        with open(path, newline="", encoding="latin-1") as f:
            for row in csv.DictReader(f):
                ntee = (row.get("NTEE_CD") or "").strip()
                fnd = (row.get("FOUNDATION") or "").strip()
                if ntee.startswith("E2") or fnd == "12":
                    out[row["EIN"].strip().zfill(9)] = HospitalSignal(ntee, fnd)
    return out


def iter_990_rows(index_file: Path, index_year: int) -> Iterator[IndexRow]:
    """Form 990 rows of an IRS index file. The 2023 index has no XML_BATCH_ID column."""
    with open(index_file, newline="", encoding="latin-1") as f:
        for row in csv.DictReader(f):
            if row["RETURN_TYPE"].strip() != "990":
                continue
            yield IndexRow(
                index_year=index_year,
                ein=row["EIN"].strip().zfill(9),
                tax_period=row["TAX_PERIOD"].strip(),
                object_id=row["OBJECT_ID"].strip(),
                batch=(row.get("XML_BATCH_ID") or "").strip(),
                name=row["TAXPAYER_NAME"].strip(),
            )


def zip_url(index_year: int, batch: str) -> str:
    """URL of an IRS zip. Some index rows use a lowercase suffix (2024_TEOS_XML_04a)."""
    if not batch:
        raise ValueError("empty batch id")
    return f"{XML_BASE}/{index_year}/{batch[:-1]}{batch[-1].upper()}.zip"


def month_prefix(zip_name: str) -> str:
    """'2025_TEOS_XML_05A.zip' -> '2025_TEOS_XML_05'. Siblings share this prefix."""
    stem = zip_name.rsplit("/", 1)[-1].removesuffix(".zip")
    return stem[:-1]


def pdf_file_for_period(org: dict[str, Any], tax_period: str) -> str | None:
    """PDF file name for one tax period from a ProPublica organization response."""
    filings = list(org.get("filings_with_data", [])) + list(org.get("filings_without_data", []))
    for filing in filings:
        if str(filing.get("tax_prd")) != tax_period or not filing.get("pdf_url"):
            continue
        query = urllib.parse.urlparse(filing["pdf_url"]).query
        path = urllib.parse.parse_qs(query).get("path", [""])[0]
        name = path.rsplit("/", 1)[-1]
        if name.lower().endswith(".pdf"):
            return name
    return None


def irs_pdf_url(pdf_file: str) -> str:
    return f"{IRS_PDF_BASE}/{urllib.parse.quote(pdf_file)}"


def mirror_xml_url(object_id: str) -> str:
    """IRS e-file XML for one return, from the GivingTuesday 990 data lake mirror."""
    return XML_MIRROR.format(object_id=object_id)
