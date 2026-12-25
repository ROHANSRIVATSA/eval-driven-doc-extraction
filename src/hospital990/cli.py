"""Command-line entry point.

hospital990 data fetch     download every manifest file into data/raw, checking sha256
hospital990 data align     check each PDF matches its XML; writes data/manifests/alignment.csv
hospital990 data splits    freeze dev/calibration/test splits into data/splits/
hospital990 data rebuild   fetch, rebuild splits from scratch, compare with committed hashes
hospital990 prepare        find pages and OCR them into the cache, in parallel (local, free)
hospital990 extract        run the extractor on a split; writes predictions and traces
hospital990 eval           score one or more runs of a config against the XML labels
hospital990 report         print and save the per-field table of an eval
hospital990 compare        paired before/after of two evals on the same filings
hospital990 failures       export every failed field of an eval as a CSV to annotate
hospital990 categories     count hand-assigned categories; writes docs/ERROR_ANALYSIS.md
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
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
    kinds = ("xml",) if getattr(args, "xml_only", False) else ("xml", "pdf")
    stats = fetch_manifest(entries, p["raw"], kinds=kinds)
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


def select_jobs(pairs: list[tuple[str, str]], limit: int | None, ids: list[str] | None, seed: int):
    """Filings to run. --limit takes the first N of a seeded shuffle, so a larger N
    always contains the smaller runs."""
    import random

    if ids:
        wanted = set(ids)
        chosen = [p for p in pairs if p[0] in wanted]
        missing = wanted - {p[0] for p in chosen}
        if missing:
            raise SystemExit(f"not in this split: {', '.join(sorted(missing))}")
        return chosen
    order = sorted(pairs)
    random.Random(seed).shuffle(order)
    return order[:limit] if limit else order


def cmd_extract(args: argparse.Namespace) -> int:
    import datetime as dt

    from hospital990.config import RunConfig
    from hospital990.data.manifest import read_manifest
    from hospital990.extract import (
        Job,
        Pacer,
        UsageLedger,
        check_quota,
        estimate,
        git_state,
        run,
        run_id,
    )
    from hospital990.splits import load_split

    p = _paths(args)
    root = Path(args.root)
    cfg = RunConfig.load(Path(args.config))
    pairs = load_split(args.split, p["splits"], final=args.final)
    selected = select_jobs(pairs, args.limit, args.ids, args.seed)
    entries = {e.filing_id: e for e in read_manifest(p["manifest"])}
    jobs = [Job(entries[fid], variant) for fid, variant in selected]
    rid = run_id(cfg, args.split, args.repeat)
    run_dir = root / "results" / "runs" / rid
    todo = [j for j in jobs if not (run_dir / "predictions" / f"{j.entry.filing_id}.json").exists()]

    ledger = UsageLedger(root / "data" / "cache" / "usage")
    print(f"run {rid}: {len(jobs)} filings, {len(jobs) - len(todo)} already done")
    lines, problems = check_quota(
        estimate(todo, cfg), cfg, ledger.today(), allow_over_half=args.allow_over_half
    )
    print("estimate before any API call:")
    for line in lines:
        print("  " + line)
    if args.dry_run:
        for msg in problems:
            print("  would block: " + msg)
        return 0
    if problems and todo:
        for msg in problems:
            print("  BLOCKED: " + msg)
        return 2
    if args.split == "test":
        import subprocess

        from hospital990.splits import log_final_use

        changed = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=root,
            capture_output=True,
            text=True,
        ).stdout.strip()
        if changed:
            print("  BLOCKED: uncommitted changes to tracked files; commit before a final run")
            return 2
        log_final_use(
            root,
            "extract",
            run_id=rid,
            config_path=args.config,
            config_hash=cfg.config_hash(),
            git=git_state(root),
            filings=len(jobs),
            to_do=len(todo),
        )

    from dotenv import load_dotenv

    from hospital990.llm import GeminiClient

    load_dotenv(root / ".env")
    client = GeminiClient(
        timeout_s=cfg.llm.timeout_s,
        max_attempts=cfg.llm.max_attempts,
        backoff_base_s=cfg.llm.backoff_base_s,
        backoff_max_s=cfg.llm.backoff_max_s,
    )
    splits_meta = json.loads((p["splits"] / "splits.json").read_text())
    meta = {
        "run_id": rid,
        "started_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "git": git_state(root),
        "config_path": args.config,
        "config_hash": cfg.config_hash(),
        "models": cfg.models.model_dump(),
        "thinking": cfg.thinking.model_dump(),
        "split": args.split,
        "split_sha256": splits_meta["splits"][args.split]["sha256"],
        "selection": {"limit": args.limit, "ids": args.ids, "seed": args.seed},
        "filings": [j.entry.filing_id for j in jobs],
        "final": args.final,
    }
    out = run(
        jobs,
        cfg=cfg,
        client=client,
        raw_dir=p["raw"],
        run_dir=run_dir,
        rid=rid,
        cache_dir=root / "data" / "cache",
        meta=meta,
        ledger=ledger,
        pacer=Pacer(cfg),
    )
    print(json.dumps(out["summary"], indent=2))
    print(f"failed: {len(out['failed'])}; results in {run_dir}")
    return 1 if out["failed"] else 0


def cmd_prepare(args: argparse.Namespace) -> int:
    from hospital990.config import RunConfig
    from hospital990.data.manifest import read_manifest
    from hospital990.extract import Job, prepare
    from hospital990.splits import load_split

    p = _paths(args)
    root = Path(args.root)
    cfg = RunConfig.load(Path(args.config))
    pairs = select_jobs(
        load_split(args.split, p["splits"], final=args.final), args.limit, args.ids, args.seed
    )
    entries = {e.filing_id: e for e in read_manifest(p["manifest"])}
    jobs = [Job(entries[fid], variant) for fid, variant in pairs]
    out = prepare(
        jobs, cfg=cfg, raw_dir=p["raw"], cache_dir=root / "data" / "cache", workers=args.workers
    )
    errors = [r for r in out if "error" in r]
    missing = [r for r in out if "pages" in r and None in r["pages"].values()]
    print(
        f"prepared {len(out) - len(errors)}/{len(out)}; errors {len(errors)}; "
        f"filings with a page not found {len(missing)}"
    )
    return 1 if errors else 0


def cmd_eval(args: argparse.Namespace) -> int:
    from dataclasses import asdict

    from hospital990.data.manifest import read_manifest
    from hospital990.evaluate import evaluate, report_markdown
    from hospital990.labels import parse_labels

    p = _paths(args)
    root = Path(args.root)
    runs = [root / "results" / "runs" / r for r in args.runs]
    for r in runs:
        if not (r / "run.json").exists():
            raise SystemExit(f"no run.json in {r}")
    first = json.loads((runs[0] / "run.json").read_text())
    if first["split"] == "test" and not args.final:
        raise SystemExit("these runs are on the locked test split; pass --final")
    entries = {e.filing_id: e for e in read_manifest(p["manifest"])}
    labels = {
        fid: parse_labels(entries[fid].xml_path(p["raw"]).read_bytes()) for fid in first["filings"]
    }
    result, rows = evaluate(runs, labels, iters=args.iterations)
    if first["split"] == "test":
        from hospital990.extract import git_state
        from hospital990.splits import log_final_use

        log_final_use(
            root,
            "eval",
            runs=args.runs,
            config_hash=result["config_hash"],
            git=git_state(root),
            accuracy=result["overall"]["accuracy"],
        )
    name = args.name or args.runs[0]
    out = root / "results" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
    with open(out / f"{name}.rows.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(asdict(r), default=str) + "\n")
    md = report_markdown(result)
    (out / f"{name}.md").write_text(md)
    o = result["overall"]
    print(
        f"{name}: accuracy {o['accuracy']:.4f} (95% CI {o['accuracy_ci95']}), "
        f"hallucination rate {o['hallucination_rate']} (95% CI {o['hallucination_ci95']}); "
        f"wrote {out / name}.json and .md"
    )
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from hospital990.evaluate import report_markdown

    root = Path(args.root)
    path = root / "results" / "eval" / f"{args.name}.json"
    md = report_markdown(json.loads(path.read_text()))
    path.with_suffix(".md").write_text(md)
    print(md)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from hospital990.evaluate import Row, compare, compare_markdown

    root = Path(args.root)
    ev_dir = root / "results" / "eval"
    evs, rows = [], []
    for name in (args.base, args.new):
        ev = json.loads((ev_dir / f"{name}.json").read_text())
        if ev["split"] == "test" and not args.final:
            raise SystemExit(f"{name} is on the locked test split; pass --final")
        evs.append(ev)
        lines = (ev_dir / f"{name}.rows.jsonl").read_text().splitlines()
        rows.append([Row(**json.loads(line)) for line in lines if line])
    if evs[0]["split_sha256"] != evs[1]["split_sha256"]:
        raise SystemExit("the two evals use different splits; compare like with like")
    docs = sorted({r.filing_id for r in rows[0]})
    if docs != sorted({r.filing_id for r in rows[1]}):
        raise SystemExit("the two evals cover different filings; compare like with like")
    res = compare(rows[0], rows[1], docs, iters=args.iterations)
    res = {
        "created_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "split": evs[0]["split"],
        "split_sha256": evs[0]["split_sha256"],
        **{
            side: {
                "name": name,
                "runs": ev["runs"],
                "config_hash": ev["config_hash"],
                "models": ev["models"],
                "accuracy": ev["overall"]["accuracy"],
                "hallucination_rate": ev["overall"]["hallucination_rate"],
            }
            for side, name, ev in (("base", args.base, evs[0]), ("new", args.new, evs[1]))
        },
        **res,
    }
    name = args.name or f"compare_{args.base}_vs_{args.new}"
    (ev_dir / f"{name}.json").write_text(json.dumps(res, indent=2) + "\n")
    md = compare_markdown(res)
    (ev_dir / f"{name}.md").write_text(md)
    print(md)
    return 0


def cmd_failures(args: argparse.Namespace) -> int:
    from hospital990.config import RunConfig
    from hospital990.data.manifest import read_manifest
    from hospital990.failures import build_failures, write_csv

    p = _paths(args)
    root = Path(args.root)
    ev = json.loads((root / "results" / "eval" / f"{args.eval}.json").read_text())
    if ev["split"] == "test":
        raise SystemExit("error analysis runs on dev only; the test split stays locked")
    rows_path = root / "results" / "eval" / f"{args.eval}.rows.jsonl"
    rows = [json.loads(line) for line in rows_path.read_text().splitlines() if line]
    cfg = RunConfig.load(Path(args.config))
    raw_rel = {
        e.filing_id: str(e.pdf_path(Path("data") / "raw")) for e in read_manifest(p["manifest"])
    }
    out = build_failures(
        rows,
        runs_dir=root / "results" / "runs",
        cache_dir=root / "data" / "cache",
        raw_rel=raw_rel,
        ocr_dpi=cfg.render.ocr_dpi,
    )
    dest = (
        Path(args.out)
        if args.out
        else root / "results" / "error_analysis" / (f"failures_{args.eval}.csv")
    )
    write_csv(out, dest)
    found = {}
    for r in out:
        found[r["snippet_found_by"]] = found.get(r["snippet_found_by"], 0) + 1
    print(f"{len(out)} failed (filing, field) pairs written to {dest}; snippet found by {found}")
    return 0


def cmd_categories(args: argparse.Namespace) -> int:
    from hospital990.failures import categories_markdown, count_categories

    root = Path(args.root)
    src = Path(args.csv)
    counts, annotated, total, annotators = count_categories(src)
    md = categories_markdown(counts, annotated, total, str(src), annotators)
    dest = root / "docs" / "ERROR_ANALYSIS.md"
    dest.write_text(md)
    print(md)
    return 0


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
    fe = dsub.add_parser("fetch", help="download manifest files, checking sha256")
    fe.add_argument(
        "--xml-only", action="store_true", help="labels only (about 65 MB), to re-score results"
    )
    fe.set_defaults(func=cmd_fetch)
    dsub.add_parser("align", help="check each PDF matches its XML").set_defaults(func=cmd_align)
    sp = dsub.add_parser("splits", help="freeze dev/calibration/test splits")
    sp.add_argument("--sizes", type=int, nargs=3, default=[150, 50, 100])
    sp.add_argument("--scan-fraction", type=float, default=0.3)
    sp.add_argument("--seed", type=int, default=20261218)
    sp.set_defaults(func=cmd_splits)
    rb = dsub.add_parser("rebuild", help="fetch and rebuild splits; compare hashes")
    rb.add_argument("--skip-fetch", action="store_true")
    rb.set_defaults(func=cmd_rebuild)

    pr = sub.add_parser("prepare", help="find pages and OCR them into the cache (local)")
    pr.add_argument("--split", default="dev", choices=["dev", "calibration", "test"])
    pr.add_argument("--config", default="configs/baseline.toml")
    pr.add_argument("--limit", type=int)
    pr.add_argument("--ids", nargs="+")
    pr.add_argument("--seed", type=int, default=20261219)
    pr.add_argument("--workers", type=int, default=4)
    pr.add_argument("--final", action="store_true")
    pr.set_defaults(func=cmd_prepare)

    ex = sub.add_parser("extract", help="run the extractor on a split")
    ex.add_argument("--split", default="dev", choices=["dev", "calibration", "test"])
    ex.add_argument("--config", default="configs/baseline.toml")
    ex.add_argument("--limit", type=int, help="first N filings of a seeded shuffle")
    ex.add_argument("--ids", nargs="+", help="run only these filing IDs")
    ex.add_argument("--seed", type=int, default=20261219, help="seed for --limit")
    ex.add_argument("--repeat", type=int, default=1, help="repeat number (separate run dir)")
    ex.add_argument("--dry-run", action="store_true", help="print the estimate; call nothing")
    ex.add_argument(
        "--allow-over-half",
        action="store_true",
        help="allow a run using more than half of a day's quota (ask Rohan first)",
    )
    ex.add_argument("--final", action="store_true", help="required to use the test split")
    ex.set_defaults(func=cmd_extract)

    ev = sub.add_parser("eval", help="score runs of one config against the XML labels")
    ev.add_argument("--runs", nargs="+", required=True, help="run IDs under results/runs/")
    ev.add_argument("--name", help="output name under results/eval/ (default: first run ID)")
    ev.add_argument("--iterations", type=int, default=2000, help="bootstrap iterations")
    ev.add_argument("--final", action="store_true", help="required for test-split runs")
    ev.set_defaults(func=cmd_eval)

    rp = sub.add_parser("report", help="print and save the per-field table of an eval")
    rp.add_argument("name", help="eval name under results/eval/")
    rp.set_defaults(func=cmd_report)

    cp = sub.add_parser("compare", help="paired before/after of two evals on the same filings")
    cp.add_argument("base", help="eval name of the baseline under results/eval/")
    cp.add_argument("new", help="eval name of the change under results/eval/")
    cp.add_argument("--name", help="output name (default compare_<base>_vs_<new>)")
    cp.add_argument("--iterations", type=int, default=2000, help="bootstrap iterations")
    cp.add_argument("--final", action="store_true", help="required for test-split evals")
    cp.set_defaults(func=cmd_compare)

    fl = sub.add_parser("failures", help="export failed fields of an eval as a CSV")
    fl.add_argument("--eval", required=True, help="eval name under results/eval/")
    fl.add_argument("--config", default="configs/baseline.toml")
    fl.add_argument("--out", help="CSV path (default results/error_analysis/failures_<eval>.csv)")
    fl.set_defaults(func=cmd_failures)

    ct = sub.add_parser("categories", help="count categories in an annotated failures CSV")
    ct.add_argument("csv", help="the annotated CSV")
    ct.set_defaults(func=cmd_categories)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)
