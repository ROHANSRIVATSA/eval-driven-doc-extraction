from pathlib import Path

import pytest

from hospital990.data.manifest import (
    ManifestEntry,
    fetch_manifest,
    read_manifest,
    sha256_bytes,
    write_manifest,
)

XML = b"<Return><EIN>141348692</EIN></Return>"
PDF = b"%PDF-1.2 fake"
XML_URL = "https://gt990datalake-rawdata.s3.amazonaws.com/EfileData/XmlFiles/202431369349304843_public.xml"
PDF_URL = "https://apps.irs.gov/pub/epostcard/cor/141348692_202306_990_1.pdf"


def _entry(**overrides: object) -> ManifestEntry:
    base = {
        "filing_id": "202431369349304843",
        "ein": "141348692",
        "name": "ST PETER'S HOSPITAL",
        "tax_year": 2022,
        "tax_period": "202306",
        "index_year": 2024,
        "return_version": "2022v5.0",
        "irs_batch": "2024_TEOS_XML_05A",
        "xml_url": XML_URL,
        "xml_sha256": sha256_bytes(XML),
        "xml_bytes": len(XML),
        "pdf_url": PDF_URL,
        "pdf_file": "141348692_202306_990_1.pdf",
        "pdf_sha256": sha256_bytes(PDF),
        "pdf_bytes": len(PDF),
        "pdf_pages": 119,
        "cy_total_revenue": 736485460,
    }
    return ManifestEntry.model_validate(base | overrides)


class FakeSources:
    def __init__(self, xml: bytes = XML, pdf: bytes = PDF) -> None:
        self.files = {XML_URL: xml, PDF_URL: pdf}
        self.calls: list[str] = []

    def http_get(self, url: str) -> bytes:
        self.calls.append(url)
        return self.files[url]


def test_manifest_round_trip_keeps_none_and_order(tmp_path: Path) -> None:
    entries = [_entry(filing_id="2"), _entry(filing_id="1", cy_total_revenue=None, irs_batch=None)]
    path = tmp_path / "filings.csv"
    write_manifest(entries, path)
    back = read_manifest(path)
    assert [e.filing_id for e in back] == ["1", "2"]
    assert back[0].cy_total_revenue is None
    assert back[0].irs_batch is None  # the 2023 index has no batch column
    assert back[1] == entries[0]


def test_fetch_writes_files_then_skips_on_rerun(tmp_path: Path) -> None:
    src = FakeSources()
    entries = [_entry()]
    stats = fetch_manifest(entries, tmp_path, http_get=src.http_get)
    assert stats == {"xml_ok": 0, "xml_fetched": 1, "pdf_ok": 0, "pdf_fetched": 1}
    assert entries[0].xml_path(tmp_path).read_bytes() == XML
    assert entries[0].pdf_path(tmp_path).read_bytes() == PDF

    src.calls.clear()
    stats = fetch_manifest(entries, tmp_path, http_get=src.http_get)
    assert stats == {"xml_ok": 1, "xml_fetched": 0, "pdf_ok": 1, "pdf_fetched": 0}
    assert src.calls == []


def test_fetch_refuses_hash_mismatch(tmp_path: Path) -> None:
    src = FakeSources(pdf=b"%PDF changed upstream")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        fetch_manifest([_entry()], tmp_path, http_get=src.http_get)
    assert not _entry().pdf_path(tmp_path).exists()


def test_fetch_replaces_corrupted_local_file(tmp_path: Path) -> None:
    src = FakeSources()
    e = _entry()
    e.pdf_path(tmp_path).parent.mkdir(parents=True)
    e.pdf_path(tmp_path).write_bytes(b"truncated")
    stats = fetch_manifest([e], tmp_path, http_get=src.http_get)
    assert stats["pdf_fetched"] == 1
    assert e.pdf_path(tmp_path).read_bytes() == PDF


def test_fetch_xml_only_skips_pdfs(tmp_path: Path) -> None:
    src = FakeSources()
    entries = [_entry()]
    stats = fetch_manifest(entries, tmp_path, http_get=src.http_get, kinds=("xml",))
    assert stats == {"xml_ok": 0, "xml_fetched": 1}
    assert entries[0].xml_path(tmp_path).exists()
    assert not entries[0].pdf_path(tmp_path).exists()
