"""Filing manifest: what was selected, where each file comes from, and its sha256.

The manifest is committed; the files are not. `fetch_manifest` rebuilds data/raw
from the manifest alone and refuses files whose hash does not match.
"""

from __future__ import annotations

import csv
import hashlib
import os
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path

from pydantic import BaseModel

from hospital990.remote_zip import USER_AGENT, member_index, open_remote_zip, read_member


class ManifestEntry(BaseModel):
    filing_id: str  # IRS object ID
    ein: str
    name: str
    tax_year: int
    tax_period: str  # YYYYMM of the tax period end
    index_year: int
    return_version: str
    xml_zip_url: str
    xml_member: str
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


def _zip_reader(url: str) -> Callable[[str], bytes]:
    zf, _ = open_remote_zip(url)
    names = set(member_index(zf).values())

    def read(member: str) -> bytes:
        if member not in names:
            raise KeyError(f"{member} not in {url}")
        return read_member(zf, member)

    return read


def fetch_manifest(
    entries: list[ManifestEntry],
    raw: Path,
    *,
    http_get: Callable[[str], bytes] = _http_get,
    zip_reader: Callable[[str], Callable[[str], bytes]] = _zip_reader,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Download every file in the manifest into raw/, skipping files already verified."""
    stats = {"xml_ok": 0, "xml_fetched": 0, "pdf_ok": 0, "pdf_fetched": 0}
    need_xml: dict[str, list[ManifestEntry]] = defaultdict(list)
    for e in entries:
        p = e.xml_path(raw)
        if p.exists() and sha256_file(p) == e.xml_sha256:
            stats["xml_ok"] += 1
        else:
            need_xml[e.xml_zip_url].append(e)
    for url, group in need_xml.items():
        read = zip_reader(url)
        for e in group:
            write_verified(e.xml_path(raw), read(e.xml_member), e.xml_sha256)
            stats["xml_fetched"] += 1
        log(f"xml: {len(group)} from {url.rsplit('/', 1)[-1]}")
    for e in entries:
        p = e.pdf_path(raw)
        if p.exists() and sha256_file(p) == e.pdf_sha256:
            stats["pdf_ok"] += 1
            continue
        write_verified(p, http_get(e.pdf_url), e.pdf_sha256)
        stats["pdf_fetched"] += 1
        log(f"pdf: {e.pdf_file}")
    return stats
