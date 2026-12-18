import datetime as dt

from hospital990.alignment import check_alignment
from hospital990.data.manifest import ManifestEntry

LABELS = {
    "ein": "141348692",
    "tax_period_end": dt.date(2023, 6, 30),
    "total_revenue_cy": 736485460,
}
PAGE1 = "D Employer identification number 14-1348692 ... 12 Total revenue 713,213,196 736,485,460"


def _entry(pdf_file: str = "141348692_202306_990_2024062422573834.pdf") -> ManifestEntry:
    return ManifestEntry(
        filing_id="202431369349304843",
        ein="141348692",
        name="ST PETER'S HOSPITAL",
        tax_year=2022,
        tax_period="202306",
        index_year=2024,
        return_version="2022v5.0",
        xml_zip_url="u",
        xml_member="m",
        xml_sha256="x",
        xml_bytes=1,
        pdf_url="p",
        pdf_file=pdf_file,
        pdf_sha256="y",
        pdf_bytes=1,
        pdf_pages=119,
        cy_total_revenue=736485460,
    )


def test_matching_return_passes_cleanly() -> None:
    res = check_alignment(_entry(), LABELS, PAGE1)
    assert res.ok and not res.problems and not res.warnings


def test_wrong_ein_in_file_name_fails() -> None:
    res = check_alignment(_entry("999999999_202306_990_1.pdf"), LABELS, PAGE1)
    assert not res.ok
    assert any("EIN differs" in p for p in res.problems)


def test_wrong_period_fails() -> None:
    res = check_alignment(_entry("141348692_202206_990_1.pdf"), LABELS, PAGE1)
    assert not res.ok
    assert any("tax period differs" in p for p in res.problems)


def test_one_ocr_miss_is_a_warning_only() -> None:
    res = check_alignment(_entry(), LABELS, PAGE1.replace("736,485,460", "736,485,46O"))
    assert res.ok
    assert res.warnings == ["total revenue not found in page 1 OCR text"]


def test_no_spot_values_fails() -> None:
    res = check_alignment(_entry(), LABELS, "blank page")
    assert not res.ok
    assert "no spot value found on page 1" in res.problems


def test_ein_with_one_ocr_digit_error_counts_with_warning() -> None:
    # Real Tesseract output for this page read 14-1348692 as 14-1348602.
    res = check_alignment(_entry(), LABELS, PAGE1.replace("14-1348692", "14-1348602"))
    assert res.ok
    assert res.warnings == ["EIN found with one OCR digit difference: 14-1348602"]


def test_ein_with_two_digit_errors_is_not_found() -> None:
    res = check_alignment(_entry(), LABELS, PAGE1.replace("14-1348692", "14-1340602"))
    assert "EIN not found in page 1 OCR text" in res.warnings
