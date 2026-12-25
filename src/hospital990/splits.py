"""Frozen dev / calibration / test splits, stratified by tax year, size, and variant.

Variant: "clean" pages are the IRS images as published; "scan" pages get synthetic
scan noise (see scans.py). Split files list filing IDs, one per line, and are
committed with their sha256 so any later run can prove which split it used.
The test split is locked: load_split refuses it unless final=True.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from hospital990.data.manifest import ManifestEntry

SPLITS = ("dev", "calibration", "test")


class LockedSplitError(PermissionError):
    pass


@dataclass(frozen=True)
class SplitConfig:
    sizes: tuple[int, int, int] = (150, 50, 100)  # dev, calibration, test
    scan_fraction: float = 0.3
    seed: int = 20261218


def revenue_band(revenue: int | None) -> str:
    if revenue is None:
        return "unknown"
    if revenue < 100_000_000:
        return "<100M"
    if revenue < 500_000_000:
        return "100M-500M"
    return ">=500M"


def assign_variants(ids: Sequence[str], fraction: float, seed: int) -> dict[str, str]:
    order = sorted(ids)
    random.Random(seed).shuffle(order)
    n_scan = round(len(order) * fraction)
    return {fid: ("scan" if i < n_scan else "clean") for i, fid in enumerate(order)}


def make_splits(entries: Sequence[ManifestEntry], cfg: SplitConfig) -> dict[str, list[dict]]:
    """Deal filings into splits stratum by stratum so each split mirrors the mix."""
    total = sum(cfg.sizes)
    if len(entries) < total:
        raise ValueError(f"need {total} filings, have {len(entries)}")
    variants = assign_variants([e.filing_id for e in entries], cfg.scan_fraction, cfg.seed)
    strata: dict[tuple, list[ManifestEntry]] = defaultdict(list)
    for e in entries:
        strata[(e.tax_year, revenue_band(e.cy_total_revenue), variants[e.filing_id])].append(e)

    rng = random.Random(cfg.seed + 1)
    # One interleaved order: each stratum's filings spread evenly through the sequence.
    keyed = []
    for key in sorted(strata):
        group = sorted(strata[key], key=lambda e: e.filing_id)
        rng.shuffle(group)
        keyed += [((i + rng.random()) / len(group), e) for i, e in enumerate(group)]
    ordered = [e for _, e in sorted(keyed, key=lambda t: t[0])]

    out: dict[str, list[dict]] = {s: [] for s in SPLITS}
    # Round-robin with quotas proportional to the target sizes.
    targets = dict(zip(SPLITS, cfg.sizes, strict=True))
    for e in ordered:
        need = {s: targets[s] - len(out[s]) for s in SPLITS if len(out[s]) < targets[s]}
        if not need:
            break
        split = max(need, key=lambda s: need[s] / targets[s])
        out[split].append(
            {
                "filing_id": e.filing_id,
                "variant": variants[e.filing_id],
                "tax_year": e.tax_year,
                "revenue_band": revenue_band(e.cy_total_revenue),
            }
        )
    return out


def split_text(rows: list[dict]) -> str:
    return "".join(
        f"{r['filing_id']}\t{r['variant']}\n" for r in sorted(rows, key=lambda r: r["filing_id"])
    )


def write_splits(splits: dict[str, list[dict]], out_dir: Path, cfg: SplitConfig) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    meta: dict = {"config": cfg.__dict__ | {"sizes": list(cfg.sizes)}, "splits": {}}
    for name, rows in splits.items():
        text = split_text(rows)
        (out_dir / f"{name}.tsv").write_text(text)
        counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for r in rows:
            for k in ("variant", "tax_year", "revenue_band"):
                counts[k][str(r[k])] += 1
        meta["splits"][name] = {
            "n": len(rows),
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "counts": {k: dict(sorted(v.items())) for k, v in counts.items()},
        }
    (out_dir / "splits.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def load_split(name: str, split_dir: Path, *, final: bool = False) -> list[tuple[str, str]]:
    """(filing_id, variant) pairs of a split. The test split needs final=True."""
    if name not in SPLITS:
        raise ValueError(f"unknown split {name!r}")
    if name == "test" and not final:
        raise LockedSplitError("the test split is locked; pass --final to use it")
    text = (split_dir / f"{name}.tsv").read_text()
    meta = json.loads((split_dir / "splits.json").read_text())
    if hashlib.sha256(text.encode()).hexdigest() != meta["splits"][name]["sha256"]:
        raise ValueError(f"{name}.tsv does not match its recorded sha256")
    return [tuple(line.split("\t")) for line in text.splitlines()]  # type: ignore[misc]


FINAL_LOG = Path("results") / "final_runs.jsonl"


def log_final_use(root: Path, command: str, **fields: object) -> dict:
    """Append one line to results/final_runs.jsonl each time a command touches the test
    split. The file is committed, so every use of the locked split is on record."""
    import datetime as dt

    rec = {
        "logged_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "command": command,
        **fields,
    }
    path = root / FINAL_LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
    return rec
