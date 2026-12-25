import random
from pathlib import Path

import pytest

from hospital990.data.manifest import ManifestEntry
from hospital990.splits import (
    LockedSplitError,
    SplitConfig,
    load_split,
    make_splits,
    write_splits,
)


def _entries(n: int) -> list[ManifestEntry]:
    rng = random.Random(0)
    out = []
    for i in range(n):
        out.append(
            ManifestEntry(
                filing_id=f"2024{i:014d}",
                ein=f"{i:09d}",
                name=f"HOSPITAL {i}",
                tax_year=2021 + i % 3,
                tax_period="202306",
                index_year=2024,
                return_version="2022v5.0",
                irs_batch="b",
                xml_url="u",
                xml_sha256="x",
                xml_bytes=1,
                pdf_url="p",
                pdf_file=f"{i}.pdf",
                pdf_sha256="y",
                pdf_bytes=1,
                pdf_pages=100,
                cy_total_revenue=rng.choice([20_000_000, 200_000_000, 900_000_000, None]),
            )
        )
    return out


CFG = SplitConfig(sizes=(60, 20, 40), scan_fraction=0.3, seed=1)


def test_sizes_disjoint_and_deterministic() -> None:
    entries = _entries(130)
    a = make_splits(entries, CFG)
    b = make_splits(list(reversed(entries)), CFG)
    assert {k: len(v) for k, v in a.items()} == {"dev": 60, "calibration": 20, "test": 40}
    ids = [r["filing_id"] for rows in a.values() for r in rows]
    assert len(ids) == len(set(ids))
    assert a == b


def test_strata_are_spread_across_splits() -> None:
    splits = make_splits(_entries(130), CFG)
    for rows in splits.values():
        share_scan = sum(r["variant"] == "scan" for r in rows) / len(rows)
        assert 0.2 <= share_scan <= 0.4
        assert len({r["tax_year"] for r in rows}) == 3


def test_too_few_filings_raises() -> None:
    with pytest.raises(ValueError, match="need 120"):
        make_splits(_entries(100), CFG)


def test_test_split_is_locked_and_hashes_checked(tmp_path: Path) -> None:
    meta = write_splits(make_splits(_entries(130), CFG), tmp_path, CFG)
    assert meta["splits"]["dev"]["n"] == 60
    assert len(load_split("dev", tmp_path)) == 60
    with pytest.raises(LockedSplitError):
        load_split("test", tmp_path)
    assert len(load_split("test", tmp_path, final=True)) == 40

    (tmp_path / "dev.tsv").write_text("tampered\tclean\n")
    with pytest.raises(ValueError, match="sha256"):
        load_split("dev", tmp_path)


def test_log_final_use_appends_one_line_per_use(tmp_path: Path) -> None:
    import json

    from hospital990.splits import FINAL_LOG, log_final_use

    log_final_use(tmp_path, "extract", run_id="r-test", config_hash="abc")
    log_final_use(tmp_path, "eval", runs=["r-test"], accuracy=0.9)
    lines = (tmp_path / FINAL_LOG).read_text().splitlines()
    assert len(lines) == 2
    first, second = (json.loads(x) for x in lines)
    assert first["command"] == "extract" and first["config_hash"] == "abc"
    assert second["command"] == "eval" and "logged_at" in second
