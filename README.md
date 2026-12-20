# hospital990

Extracts about 25 financial fields from nonprofit hospital tax filings (IRS Form 990 with Schedule H) and measures the extractor against the IRS e-file XML for the same filing.

## Results

No results yet. This section will hold the held-out test numbers with 95% confidence intervals, the accuracy-versus-coverage chart, and the cost cascade comparison.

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
3. Use error analysis, an evidence check, calibrated confidence, and a cheap-to-strong model cascade to improve accuracy and cost, measuring each change on a fixed dev split.

The plan and its amendments are in [docs/PLAN.md](docs/PLAN.md).

## License

MIT
