from pathlib import Path

import pytest

from hospital990.data.sources import (
    HospitalSignal,
    irs_pdf_url,
    iter_990_rows,
    load_hospital_signals,
    month_prefix,
    pdf_file_for_period,
    zip_url,
)


def test_signal_groups() -> None:
    assert HospitalSignal("E22", "12").group == "both"
    assert HospitalSignal("E21", "15").group == "ntee_only"
    assert HospitalSignal("", "12").group == "foundation_only"


def test_load_hospital_signals_keeps_only_hospital_codes(tmp_path: Path) -> None:
    bmf = tmp_path / "eo1.csv"
    bmf.write_text(
        "EIN,NAME,FOUNDATION,NTEE_CD\n"
        "141348692,ST PETERS HOSPITAL,12,E22\n"
        "000019818,PALMER CHURCH,10,X21\n"
        "12345678,SHORT EIN CLINIC,12,\n",
        encoding="latin-1",
    )
    signals = load_hospital_signals([bmf])
    assert set(signals) == {"141348692", "012345678"}
    assert signals["141348692"].group == "both"


def test_iter_990_rows_handles_missing_batch_column(tmp_path: Path) -> None:
    idx = tmp_path / "index_2023.csv"
    idx.write_text(
        "RETURN_ID,FILING_TYPE,EIN,TAX_PERIOD,SUB_DATE,TAXPAYER_NAME,RETURN_TYPE,DLN,OBJECT_ID\n"
        "1,EFILE,141348692,202206,2023,ST PETERS HOSPITAL,990,9349,202300000000000001\n"
        "2,EFILE,141348692,202206,2023,ST PETERS HOSPITAL,990EZ,9349,202300000000000002\n"
    )
    rows = list(iter_990_rows(idx, 2023))
    assert len(rows) == 1
    assert rows[0].batch == ""
    assert rows[0].object_id == "202300000000000001"


def test_zip_url_uppercases_suffix() -> None:
    assert zip_url(2024, "2024_TEOS_XML_04a").endswith("/2024/2024_TEOS_XML_04A.zip")
    with pytest.raises(ValueError):
        zip_url(2024, "")


def test_month_prefix() -> None:
    assert month_prefix("https://x/2025/2025_TEOS_XML_05B.zip") == "2025_TEOS_XML_05"


def test_pdf_file_for_period_reads_path_parameter() -> None:
    org = {
        "filings_with_data": [
            {"tax_prd": 202206, "pdf_url": None},
            {
                "tax_prd": 202306,
                "pdf_url": "https://projects.propublica.org/nonprofits/download-filing"
                "?path=IRS%2F141348692_202306_990_2024062422573834.pdf",
            },
        ],
        "filings_without_data": [
            {
                "tax_prd": 202106,
                "pdf_url": "https://projects.propublica.org/nonprofits/download-filing"
                "?path=download990pdf_05_2022_prefixes_14-16%2F141348692_202106_990_1.pdf",
            }
        ],
    }
    assert pdf_file_for_period(org, "202306") == "141348692_202306_990_2024062422573834.pdf"
    assert pdf_file_for_period(org, "202106") == "141348692_202106_990_1.pdf"
    assert pdf_file_for_period(org, "202206") is None
    assert pdf_file_for_period(org, "201906") is None


def test_irs_pdf_url() -> None:
    assert irs_pdf_url("a_b.pdf") == "https://apps.irs.gov/pub/epostcard/cor/a_b.pdf"
