# hospital990

Extracts about 25 financial fields from nonprofit hospital tax filings (IRS Form 990 with Schedule H) and measures the extractor against the IRS e-file XML for the same filing.

## Results

Held-out test numbers come at release (Phase 10). Current numbers on the dev split (150 filings, 31 scored fields each):

| Metric | Baseline (2 runs) | After the Phase 4 fix (1 run) |
|---|---|---|
| Field accuracy | 95.0% (95% CI 93.9 to 96.0) | 96.1% (95% CI 95.5 to 96.7) |
| Errors on the 9 Form 990 Part I fields the fix targets | 58 and 60 per run | 5 |
| Hallucination rate (value where the form is blank) | 38.2% (95% CI 24.2 to 54.4) | 41.2% (95% CI 25.0 to 58.7) |
| Clean filings, OCR text route | 93.9% | 95.3% |
| Scanned filings, page image route | 97.9% | 98.2% |
| Tokens per filing | 6,790 in, 629 out | 6,854 in, 883 out |
| Cost per filing | $0 (free tier); $0.0036 at list price | $0 (free tier); $0.0043 at list price |

Paired change in accuracy: +1.1 points (95% CI +0.3 to +2.1). Confidence intervals come from a bootstrap over filings. Model: gemini-3.5-flash-lite. Sources: [baseline](results/eval/baseline-dev.md), [after the fix](results/eval/part1-columns-v2-dev.md), [comparison](results/eval/compare_baseline_vs_part1-columns-v2-dev.md), [error analysis](docs/ERROR_ANALYSIS.md).

## Setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ROHANSRIVATSA/eval-driven-doc-extraction.git
cd eval-driven-doc-extraction
uv sync
cp .env.example .env   # then add your GEMINI_API_KEY
uv run pytest
```

## Data

All inputs are public IRS Form 990 filings from nonprofit hospitals. They contain no patient information.

- 330 hospital returns (Form 990 with Schedule H), tax years 2021 to 2024.
- Labels: IRS Form 990 e-file XML. Documents: the IRS PDF of the same return (page images, 42 to 377 pages).
- Splits: dev 150, calibration 50, test 100. The test split is locked until the final run.
- The repo stores manifests (EIN, tax year, object ID, source URLs, sha256) and split files with their hashes, not the files themselves.

```bash
uv run hospital990 data rebuild   # downloads about 1.6 GB, checks every sha256 and split hash
```

Details: [docs/DATASET.md](docs/DATASET.md).

## Method

1. Extract fields from each filing's PDF with an LLM through structured outputs (text path for PDFs with a text layer; OCR plus a vision model for scans).
2. Score each field against the XML with a comparator for its type (exact IDs, numeric tolerance for dollar amounts, normalized strings).
3. Categorize every failure on the dev split, fix the largest category, and measure the change with a paired comparison on the same filings.
4. Run once on the locked test split at release.

The plan and its amendments are in [docs/PLAN.md](docs/PLAN.md).

## License

MIT
