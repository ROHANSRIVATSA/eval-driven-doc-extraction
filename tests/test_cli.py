import pytest

from hospital990 import __version__
from hospital990.cli import main


def test_version_flag_prints_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"hospital990 {__version__}"


def test_no_arguments_prints_help_and_succeeds(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: hospital990" in capsys.readouterr().out


def test_rebuild_reports_matching_hashes(tmp_path, capsys) -> None:
    from hospital990.data.manifest import write_manifest
    from tests.test_splits import _entries

    manifests = tmp_path / "data" / "manifests"
    entries = _entries(130)
    write_manifest(entries, manifests / "filings.csv")
    rows = "filing_id,ok,problems,warnings\n" + "".join(
        f"{e.filing_id},{i != 0},,\n" for i, e in enumerate(entries)
    )
    (manifests / "alignment.csv").write_text(rows)
    root = ["--root", str(tmp_path)]
    assert main([*root, "data", "splits", "--sizes", "60", "20", "40", "--seed", "3"]) == 0
    assert main([*root, "data", "rebuild", "--skip-fetch"]) == 0
    assert "all split hashes match" in capsys.readouterr().out

    dev = tmp_path / "data" / "splits" / "dev.tsv"
    dev.write_text(dev.read_text() + "x\tclean\n")
    import json

    meta_path = tmp_path / "data" / "splits" / "splits.json"
    meta = json.loads(meta_path.read_text())
    meta["splits"]["dev"]["sha256"] = "0" * 64
    meta_path.write_text(json.dumps(meta))
    assert main([*root, "data", "rebuild", "--skip-fetch"]) == 1
