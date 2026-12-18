"""Command-line entry point.

hospital990 data fetch     download every manifest file into data/raw, checking sha256
hospital990 data align     check each PDF matches its XML; writes data/manifests/alignment.csv
hospital990 data splits    freeze dev/calibration/test splits into data/splits/
hospital990 data rebuild   fetch, rebuild splits from scratch, compare with committed hashes
"""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from collections.abc import Sequence
from pathlib import Path

from hospital990 import __version__

ROOT = Path.cwd()


def _paths(args: argparse.Namespace) -> dict[str, Path]:
    root = Path(args.root)
    return {
        "raw": root / "data" / "raw",
        "manifest": root / "data" / "manifests" / "filings.csv",
        "alignment": root / "data" / "manifests" / "alignment.csv",
        "splits": root / "data" / "splits",
    }


def cmd_fetch(args: argparse.Namespace) -> int:
    from hospital990.data.manifest import fetch_manifest, read_manifest

    p = _paths(args)
    entries = read_manifest(p["manifest"])
    stats = fetch_manifest(entries, p["raw"])
    print(json.dumps(stats))
    return 0


def cmd_align(args: argparse.Namespace) -> int:
    from hospital990.alignment import check_alignment, ocr_page1
    from hospital990.data.manifest import read_manifest
    from hospital990.labels import parse_labels

    p = _paths(args)
    rows = []
    for e in read_manifest(p["manifest"]):
        labels = parse_labels(e.xml_path(p["raw"]).read_bytes())
        res = check_alignment(e, labels, ocr_page1(e.pdf_path(p["raw"])))
        rows.append(
            {
                "filing_id": e.filing_id,
                "ok": res.ok,
                "problems": "; ".join(res.problems),
                "warnings": "; ".join(res.warnings),
            }
        )
        if not res.ok:
            print(f"drop {e.filing_id}: {'; '.join(res.problems)}")
    with open(p["alignment"], "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    ok = sum(r["ok"] for r in rows)
    print(f"aligned {ok}/{len(rows)}; warnings on {sum(bool(r['warnings']) for r in rows)}")
    return 0


def _aligned_entries(p: dict[str, Path]) -> list:
    from hospital990.data.manifest import read_manifest

    with open(p["alignment"], newline="") as f:
        keep = {r["filing_id"] for r in csv.DictReader(f) if r["ok"] == "True"}
    return [e for e in read_manifest(p["manifest"]) if e.filing_id in keep]


def _split_config(args: argparse.Namespace):
    from hospital990.splits import SplitConfig

    return SplitConfig(sizes=tuple(args.sizes), scan_fraction=args.scan_fraction, seed=args.seed)


def cmd_splits(args: argparse.Namespace) -> int:
    from hospital990.splits import make_splits, write_splits

    p = _paths(args)
    cfg = _split_config(args)
    meta = write_splits(make_splits(_aligned_entries(p), cfg), p["splits"], cfg)
    for name, s in meta["splits"].items():
        print(f"{name}: {s['n']} filings, sha256 {s['sha256'][:16]}...")
    return 0


def cmd_rebuild(args: argparse.Namespace) -> int:
    from hospital990.splits import make_splits, write_splits

    p = _paths(args)
    if not args.skip_fetch:
        cmd_fetch(args)
    committed = json.loads((p["splits"] / "splits.json").read_text())
    cfg_dict = committed["config"]
    args.sizes, args.scan_fraction, args.seed = (
        cfg_dict["sizes"],
        cfg_dict["scan_fraction"],
        cfg_dict["seed"],
    )
    cfg = _split_config(args)
    with tempfile.TemporaryDirectory() as tmp:
        meta = write_splits(make_splits(_aligned_entries(p), cfg), Path(tmp), cfg)
    match = True
    for name, s in meta["splits"].items():
        same = s["sha256"] == committed["splits"][name]["sha256"]
        match &= same
        print(f"{name}: rebuilt {s['sha256'][:16]}... {'matches' if same else 'DIFFERS'}")
    print("all split hashes match" if match else "split hashes differ")
    return 0 if match else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hospital990",
        description="Extract and evaluate fields from hospital Form 990 filings.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--root", default=str(ROOT), help="repository root (default: cwd)")
    sub = parser.add_subparsers(dest="command")

    data = sub.add_parser("data", help="build and check the dataset")
    dsub = data.add_subparsers(dest="data_command", required=True)
    dsub.add_parser("fetch", help="download manifest files, checking sha256").set_defaults(
        func=cmd_fetch
    )
    dsub.add_parser("align", help="check each PDF matches its XML").set_defaults(func=cmd_align)
    sp = dsub.add_parser("splits", help="freeze dev/calibration/test splits")
    sp.add_argument("--sizes", type=int, nargs=3, default=[150, 50, 100])
    sp.add_argument("--scan-fraction", type=float, default=0.3)
    sp.add_argument("--seed", type=int, default=20261218)
    sp.set_defaults(func=cmd_splits)
    rb = dsub.add_parser("rebuild", help="fetch and rebuild splits; compare hashes")
    rb.add_argument("--skip-fetch", action="store_true")
    rb.set_defaults(func=cmd_rebuild)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)
