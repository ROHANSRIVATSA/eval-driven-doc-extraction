# Dataset

330 nonprofit hospital Form 990 returns with Schedule H. Each return has two files: the IRS e-file XML (the labels) and the IRS PDF of the same return (the model input). The repo stores the manifest and split files, not the XML or PDFs.

## Files in the repo

| File | What it holds |
|---|---|
| `data/manifests/filings.csv` | One row per return: EIN, name, tax year and period, IRS object ID, XML and PDF URLs, sha256, size, page count, current-year total revenue |
| `data/manifests/alignment.csv` | Result of the PDF/XML alignment check for each return |
| `data/splits/{dev,calibration,test}.tsv` | Filing ID and input variant (`clean` or `scan`) per split |
| `data/splits/splits.json` | Split config, sha256 of each split file, counts by stratum |
| `results/dataset/selection_summary.json` | Selection settings and outcome counts |

## How returns were selected

`scripts/build_manifest.py`, seed 20261218:

1. Candidates: organizations in the IRS Business Master File with NTEE codes E20 to E24 (hospitals) and foundation code 12 (hospital).
2. For each IRS index year 2023, 2024 and 2025, draw candidates at random and keep a return when it is a Form 990, includes Schedule H, has a PDF listed for the same tax period, and is the only return its EIN filed for that period.
3. Stop at 110 returns per index year.

Outcomes over all attempts: 330 kept, 65 dropped for having no Schedule H, 40 dropped for having no PDF listed.

Sources:
- XML: the GivingTuesday mirror of IRS e-file data, because the IRS zip downloads have redirected to a 404 page since 2026-12-18. 17 of 17 returns checked were byte-identical to the IRS copies.
- PDF: `apps.irs.gov/pub/epostcard/cor/`, with file names from the ProPublica API.

## What the 330 returns look like

- Tax years (by period end): 2021: 66, 2022: 102, 2023: 121, 2024: 41.
- Current-year total revenue: minimum $283,423, median $141,071,143, maximum $11,265,480,050.
- PDF pages: minimum 42, median 91, maximum 377.
- Files on disk after `data fetch`: 660 files, 1.6 GB.

## Alignment check

`hospital990 data align` checks that each PDF and its XML are the same return:

1. The EIN and tax period in the IRS PDF file name equal the XML values.
2. Tesseract OCR of page 1 contains the XML's EIN and current-year total revenue.

Result: 330 of 330 aligned, 0 warnings, 0 dropped. The check was tested the other way as well: pairing one return's PDF with another return's XML produced 3 problems and the filing was dropped.

## Splits

`hospital990 data splits` freezes three splits from the aligned returns. They are stratified by tax year, revenue band (under $100M, $100M to $500M, $500M and over) and input variant. About 30% of the filings in each split are assigned the `scan` variant, which adds synthetic scan noise to the page images (the IRS PDFs are clean renders of the e-filed data).

| Split | Filings | Clean | Scan | sha256 (first 16) |
|---|---|---|---|---|
| dev | 150 | 108 | 42 | `da9fcdbbf4e0594d` |
| calibration | 50 | 34 | 16 | `675e1b44e700b128` |
| test | 100 | 66 | 34 | `17f2362f64422222` |

No filing is in more than one split. 30 aligned returns are in no split.

The test split is locked: `load_split("test")` raises unless `final=True`, which only the Phase 10 `--final` run passes.

## Rebuilding

```bash
uv run hospital990 data rebuild
```

This downloads any missing file, checks every file against its sha256, rebuilds the splits in a temporary folder and compares their hashes with `splits.json`. It exits 1 if any hash differs. On 2026-12-19 all three hashes matched.
