# hospital990

Extracts 33 fields (31 scored) from nonprofit hospital tax filings (IRS Form 990 with Schedule H) and measures the extractor against the IRS e-file XML for the same filing.

## Results

One run on the held-out test split (100 filings, 31 scored fields each), with the configuration chosen on the dev split. The test split was not used before this run; every use of it is logged in [results/final_runs.jsonl](results/final_runs.jsonl).

| Metric | Test split | 95% CI |
|---|---|---|
| Field accuracy | **96.9%** | 96.1 to 97.5 |
| Clean filings (66), OCR text to the model | 95.9% | |
| Scanned filings (34), page images to the model | 98.8% | |
| Hallucination rate (a value where the form is blank, 33 such fields) | 30.3% | 12.8 to 50.0 |
| Requests per filing | 1.08 | |
| Tokens per filing | 7,224 in, 889 out | |
| Cost per filing | $0 on the free tier; $0.0044 at list price | |
| Latency per filing | p50 4.2 s, p95 8.4 s | |

Model: `gemini-3.5-flash-lite`. Confidence intervals come from a bootstrap that resamples filings, not fields, because fields from one filing share the same pages and OCR. Full per-field table: [results/eval/final-test.md](results/eval/final-test.md).

### What changed the numbers (dev split, 150 filings)

| Step | Accuracy | Notes |
|---|---|---|
| Baseline (2 runs) | 95.0% (CI 93.9 to 96.0) | Runs differ by 0.03 points: errors are systematic. |
| Error analysis | | 258 failures categorized; the largest group (61) was the model taking the prior-year column of Form 990 Part I instead of the current-year one. |
| Fix, first version | 95.7% | Ask for both columns in printed order, pick in code. Rejected: on 29 filings the model put line 8 into the line 9 slot. |
| Fix, second version (chosen) | 96.1% (CI 95.5 to 96.7) | Paired change +1.1 points (CI +0.3 to +2.1). Errors on the 9 targeted fields: 58 and 60 per run before, 5 after. |

Details: [docs/ERROR_ANALYSIS.md](docs/ERROR_ANALYSIS.md), [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md), [results/eval/compare_baseline_vs_part1-columns-v2-dev.md](results/eval/compare_baseline_vs_part1-columns-v2-dev.md).

## Reproduce

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ROHANSRIVATSA/eval-driven-doc-extraction.git
cd eval-driven-doc-extraction
uv sync
uv run pytest
```

**Re-score the committed predictions (no API key, about 65 MB download).** Every run's per-filing predictions are committed under `results/runs/<run_id>/predictions/`. Fetch the IRS XML labels and score them:

```bash
uv run hospital990 data fetch --xml-only
uv run hospital990 eval --runs part1-columns-8f5c26bb-test --name final-test --final
uv run hospital990 eval --runs baseline-09e8d49f-dev baseline-09e8d49f-dev-r2 --name baseline-dev
uv run hospital990 eval --runs part1-columns-8f5c26bb-dev --name part1-columns-v2-dev
uv run hospital990 compare baseline-dev part1-columns-v2-dev --name compare_baseline_vs_part1-columns-v2-dev
```

This rewrites the files in `results/eval/` with the same numbers (only the `created_at` lines change). Running eval or extract on the test split appends a line to `results/final_runs.jsonl`.

**Rerun the extractor (free Gemini API key, about 1.6 GB download, Tesseract installed).** Model outputs vary from run to run, so expect numbers within the confidence intervals, not identical ones.

```bash
cp .env.example .env                       # add GEMINI_API_KEY from aistudio.google.com/apikey
uv run hospital990 data rebuild            # downloads PDFs and XML, checks every sha256 and split hash
uv run hospital990 prepare --config configs/part1-columns.toml --split dev
uv run hospital990 extract --config configs/part1-columns.toml --split dev --dry-run
uv run hospital990 extract --config configs/part1-columns.toml --split dev
```

`--dry-run` prints the request and token estimate against the free-tier daily limits. A full dev run is about 160 of Flash-Lite's 500 daily requests. Runs resume where they stopped.

## Data

All inputs are public IRS Form 990 filings from nonprofit hospitals. They contain no patient information.

- 330 hospital returns (Form 990 with Schedule H), tax years 2021 to 2024.
- Labels: the IRS Form 990 e-file XML. Documents: the IRS PDF of the same return (page images, 42 to 377 pages, no text layer).
- Splits: dev 150, calibration 50 (unused after the scope was trimmed), test 100. About 30% of each split gets synthetic scan noise (blur, rotation, speckle) to stand in for paper filings.
- The repo stores manifests (EIN, tax year, object ID, source URLs, sha256) and split files with their hashes, not the files themselves.

Details: [docs/DATASET.md](docs/DATASET.md).

## Method

1. **Find pages.** OCR a strip at the top of each page to find Form 990 pages 1 and 2 and Schedule H pages 1 to 3, which hold all 33 fields.
2. **Route.** Tesseract confidence on those pages decides the input: at or above 76, OCR text; below, page images plus OCR text.
3. **Extract.** One call per filing with a JSON schema (structured output). Form 990 Part I lines are read as both printed columns, and code picks the one each field needs.
4. **Score.** Each field is compared with the XML by type: exact for IDs, dates, counts and yes/no; within $1 for amounts; within half the print precision for percents; names after lowercasing and removing punctuation. Outcomes separate wrong, missed (null where the form has a value) and hallucinated (a value where the form is blank).
5. **Improve on dev only.** Categorize every dev failure, fix the largest category, and measure it with a paired bootstrap on the same filings. Then run once on the test split.

The plan and its amendments are in [docs/PLAN.md](docs/PLAN.md).

## Limitations

- **One run on test.** The free tier allows 500 requests a day, and Gemini ignores temperature, so run-to-run variation is measured on dev (2 baseline runs, 0.03 points apart), not on test.
- **Weakest fields.** Schedule H total community benefit, net (70.0% on test) and percent (90.0%): the model often takes a neighboring cell of the table. Organization name (86.0%): the model sometimes returns a doing-business-as name or a shortened name.
- **Hallucination rate is wide.** Only 33 test fields are blank on the form, so the interval runs from 12.8% to 50.0%.
- **OCR errors pass through.** The second-largest dev failure category (47 of 258) is a Tesseract digit error that the model copies. This was not fixed.
- **Scans are synthetic.** Scan noise is added to IRS page images; real paper filings may be harder.
- **Narrative fields are not scored.** The mission statement fields are extracted but have no comparator.

## License

MIT
