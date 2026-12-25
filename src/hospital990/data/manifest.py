"""Filing manifest: what was selected, where each file comes from, and its sha256.

The manifest is committed; the files are not. `fetch_manifest` rebuilds data/raw
from the manifest alone and refuses files whose hash does not match.

XML comes from the GivingTuesday 990 data lake, a mirror of the IRS e-file XML keyed
by IRS object ID. On 2026-12-18, 17 of 17 returns read from IRS zips were
byte-identical to the mirror copies. irs_batch records the IRS zip named in the index.
"""

from __future__ import annotations

import csv
import hashlib
import os
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path

from pydantic import BaseModel

from hospital990.remote_zip import USER_AGENT


class ManifestEntry(BaseModel):
    filing_id: str  # IRS object ID
    ein: str
    name: str
    tax_year: int
    tax_period: str  # YYYYMM of the tax period end
    index_year: int
    return_version: str
    irs_batch: str | None = None  # XML_BATCH_ID from the IRS index; None for the 2023 index
    xml_url: str
    xml_sha256: str
    xml_bytes: int
    pdf_url: str
    pdf_file: str
    pdf_sha256: str
    pdf_bytes: int
    pdf_pages: int
    cy_total_revenue: int | None

    def xml_path(self, raw: Path) -> Path:
        return raw / "xml" / f"{self.filing_id}.xml"

    def pdf_path(self, raw: Path) -> Path:
        return raw / "pdf" / self.pdf_file


FIELDS = list(ManifestEntry.model_fields)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(entries: Iterable[ManifestEntry], path: Path) -> None:
    rows = sorted(entries, key=lambda e: e.filing_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for e in rows:
            w.writerow(e.model_dump())


def read_manifest(path: Path) -> list[ManifestEntry]:
    with open(path, newline="") as f:
        return [
            ManifestEntry.model_validate({k: (v if v != "" else None) for k, v in row.items()})
            for row in csv.DictReader(f)
        ]


def write_verified(path: Path, data: bytes, expected_sha256: str) -> None:
    """Write data atomically, only if it matches the expected hash."""
    actual = sha256_bytes(data)
    if actual != expected_sha256:
        raise ValueError(f"sha256 mismatch for {path.name}: {actual} != {expected_sha256}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as resp:
        return resp.read()


def fetch_manifest(
    entries: list[ManifestEntry],
    raw: Path,
    *,
    http_get: Callable[[str], bytes] = _http_get,
    log: Callable[[str], None] = print,
    kinds: tuple[str, ...] = ("xml", "pdf"),
) -> dict[str, int]:
    """Download every file in the manifest into raw/, skipping files already verified.
    kinds=("xml",) fetches only the labels, enough to re-score committed predictions."""
    stats = {f"{k}_{s}": 0 for k in kinds for s in ("ok", "fetched")}
    for e in entries:
        for kind, path, url, sha in (
            ("xml", e.xml_path(raw), e.xml_url, e.xml_sha256),
            ("pdf", e.pdf_path(raw), e.pdf_url, e.pdf_sha256),
        ):
            if kind not in kinds:
                continue
            if path.exists() and sha256_file(path) == sha:
                stats[f"{kind}_ok"] += 1
                continue
            write_verified(path, http_get(url), sha)
            stats[f"{kind}_fetched"] += 1
            log(f"{kind}: {path.name}")
    return stats
