# Project plan

This file holds the original project prompt (below, unchanged) and the amendments agreed since. Where they conflict, the amendments win.

## Amendments

### 2026-12-17: $0 budget, Gemini free tier

- **Budget is $0.** Only free tiers are used. The Anthropic API has no free tier, so it is replaced.
- **Extractor LLM:** Google Gemini API free tier, called through the official `google-genai` Python SDK. Cheap and strong tiers are both Gemini models; IDs live in config.
- **CI gate LLM (Phase 8):** GitHub Models, called from GitHub Actions with the built-in `GITHUB_TOKEN`, so no paid secret is needed.
- **Provider interface:** LLM calls go through one small interface so the provider can be swapped without touching the eval code.
- **Cost reporting:** measured as tokens and requests per document. Dollar cost at the provider's list price is reported alongside for reference only.
- **Cost guard:** before any API run, print the estimated requests and tokens against the free-tier daily limits, and ask before any run that would use more than half of a day's quota for a model.
- **Scope:** split sizes and the number of repeats per configuration will be set in Phase 1 to fit free-tier rate limits (expected around 60 / 30 / 50 filings and 2 repeats instead of 150 / 50 / 100 and 3).
- **Phase 7:** "prompt caching" and "Message Batches API" become Gemini's caching and batch features, if the free tier offers them; otherwise they are dropped and the cascade comparison stands on its own.
- **Local model:** this laptop (8 GB RAM, no usable GPU) cannot run a useful local model at speed. Phase 11 stays a stretch goal, possibly run on a free cloud GPU (Kaggle or Colab).

### 2026-12-17: corrections from checking current docs

These replace the matching points above where they conflict. Model IDs and limits are rechecked against the docs at the start of Phase 2.

- **GitHub Models was retired on 2026-07-30** ([GitHub changelog](https://github.blog/changelog/2026-07-01-github-models-is-being-fully-retired-on-july-30-2026)). It is no longer the CI gate provider. Proposed replacement, to confirm in Phase 8: the Gemini free tier with the key in a GitHub secret, plus a response cache keyed by prompt hash so unchanged prompts make no API calls. The full dev suite may run weekly instead of nightly to stay inside the daily quota.
- **IRS XML source:** the AWS S3 bucket `irs-form-990` is empty. Use the zip files and `index_YYYY.csv` files from [irs.gov Form 990 Series Downloads](https://www.irs.gov/charities-non-profits/form-990-series-downloads) (years 2019 onward). The server accepts HTTP range requests, so single XML files can be read out of a remote zip without downloading the whole zip.
- **Gemini free tier:** no Batch API on the free tier, so the Phase 7 batch mode is dropped. Context caching is free on some models but not on Flash-Lite models. Per-model rate limits are shown only in the AI Studio dashboard and are read from there once the key exists.
- **Sampling:** current Gemini models ignore temperature, top_p, and top_k.

### 2026-12-18: decisions after the Phase 1 feasibility check

See [FEASIBILITY.md](FEASIBILITY.md) for the numbers.

- **Data source:** build the dataset from IRS files. XML comes from the irs.gov zip files. PDFs come from `apps.irs.gov/pub/epostcard/cor/`, with file names from the ProPublica API.
- **Input paths:** the IRS PDFs have no text layer, so the two Phase 2 paths become (a) Tesseract OCR text into the cheap model and (b) page images into a vision model. Synthetic scan noise applies to both.
- **Real paper filings:** dropped. Every input is already a page image, so the hand-labeled paper set from Phase 1 is not needed.
- **XML source changed to a mirror.** From 2026-12-18 the IRS server redirects most XML zip downloads to its 404 page. XML now comes from the GivingTuesday 990 data lake (`gt990datalake-rawdata.s3.amazonaws.com/EfileData/XmlFiles/<object_id>_public.xml`), which mirrors the IRS files: 17 of 17 returns read from IRS zips were byte-identical to the mirror copies. Every file is still checked against the sha256 in the manifest.
- **One return per filing period.** EINs with more than one Form 990 for the same tax period (an original and an amendment) are skipped, because the PDF listed for that period may belong to the other return.

### 2026-12-19: dataset built

See [DATASET.md](DATASET.md).

- **Split sizes stay at the original 150 / 50 / 100.** Building the dataset cost nothing, so the splits were frozen at full size. How many dev filings each LLM run covers, and how many repeats, is set in Phase 2 once the free-tier limits are read from AI Studio. Any subset is drawn from the frozen dev split with a fixed seed.
- **330 returns aligned, 0 dropped.** Both the EIN and the total revenue were found by OCR on page 1 of every PDF.

### 2026-12-22: Phase 2 baseline decisions

- **Models:** cheap tier `gemini-3.5-flash-lite`, strong tier `gemini-3.8-flash`, both checked against the live models list. Thinking level: minimal for the cheap model, low for the strong one (its lowest setting).
- **Free-tier limits** (AI Studio, 2026-12-22): 3.5 Flash-Lite 15 RPM, 250K TPM, 500 RPD; 3.8 Flash 5 RPM, 250K TPM, 20 RPD.
- **Routing:** the IRS PDFs have no text layer, so routing uses Tesseract confidence on the five selected pages. At or above 76: OCR text to the cheap model. Below: page images plus OCR text to the strong model. On the first 5 dev filings, clean pages scored 80.9 to 81.5 and scan pages 62.4 to 63.3.
- **Page finding:** OCR of a strip at the top of each page finds Form 990 pages 1 and 2 and Schedule H pages 1 to 3, which hold all 33 fields. The model sees five pages, about 5,000 input tokens on the text route and 11,000 on the vision route.
- **Open for Phase 3:** the strong model allows 20 requests a day, and about 30% of dev filings (42 of 150) take the vision route. A full dev run on the current routing needs 42 strong-model requests, more than two days of quota per repeat.

### 2026-12-22: Phase 3 eval decisions

- **Vision route on Flash-Lite.** Scans go to `gemini-3.5-flash-lite` with page images (config `routing.vision_tier = "cheap"`), because 3.8 Flash allows 20 requests a day and dev has 42 scans. The full dev split runs 3 times in one day: about 450 of Flash-Lite's 500 daily requests, approved by Rohan.
- **Routing check on all 150 dev filings:** clean filings score 80.3 to 85.1 Tesseract confidence, scans 56.8 to 67.3. The threshold of 76 sends every clean filing to the text route and every scan to the vision route.
- **Comparators:** amounts within $1; percents within 0.005 percentage points (half the form's print precision); names compared after lowercasing and removing punctuation; IDs, codes, dates, counts and yes/no exact.
- **Labels:** organization names that continue on a second XML line (43 of 330 filings) are joined, as the form prints them.
- **Repeats:** 3 runs of the same config. Per document and field, outcomes are averaged over runs before the bootstrap; the per-run accuracies give the spread.

### 2026-12-22: scope trimmed; Phase 4 annotation by Claude

- **Scope.** Rohan judged the full plan larger than a portfolio project needs. Remaining work: finish Phase 4 (error categories, one fix, before and after on dev), then Phase 10 (one locked test-split run with `--final`, README with the numbers). Phase 8 shrinks to an optional CI regression gate. Dropped: Phase 5 (evidence check), Phase 6 (calibrated confidence), Phase 7 (cost cascade), Phase 9 (narrative judge and prompt injection set), Phase 11 (local model), Langfuse and the Dockerfile.
- **Annotation.** Rohan asked Claude to annotate the dev failures instead of doing it by hand. The annotated file has an annotator column, and docs/ERROR_ANALYSIS.md says who assigned the categories and how.
- **Fix.** The largest category was the model taking the wrong column of Form 990 Part I (61 of 258 failures). Fix: `configs/part1-columns.toml` asks for both columns of each Part I line in printed order and picks the column in code.

### 2026-12-24: release

- **Final run.** One run of `configs/part1-columns.toml` (config hash 8f5c26bb, chosen on dev) on the 100 test filings, at commit 68efbc6, approved by Rohan with `--allow-over-half` (340 of 500 Flash-Lite requests that day). Accuracy 96.9% (95% CI 96.1 to 97.5). Every use of the test split is logged in `results/final_runs.jsonl`.
- **Predictions are committed** (about 4 KB per filing) so the results tables can be re-scored from the XML labels alone with `data fetch --xml-only`. Checked in a clean clone: all evals reproduced exactly.
- **Not done from the original Phase 10:** Dockerfile (dropped with the scope trim), accuracy-coverage chart and cascade comparison (their phases were dropped).

---

## Original prompt (2026-12-17)

# Project: eval-driven extraction from nonprofit hospital tax filings

You are building a portfolio project with me (Rohan, MS CS student, targeting new-grad AI engineer roles). The goal is NOT a demo. The project must prove three things a reviewer can check: the system works on real inputs, it is measured, and measurements drove changes with before/after numbers attached.

Work in phases. Do not start a phase until I approve the previous one. Commit and push constantly (rules below).

## What we are building

A Python system that extracts about 25 financial fields from nonprofit hospital tax filings (IRS Form 990 with Schedule H) as PDFs. The IRS e-file XML for the same filing is the ground truth, so we get labels without hand-labeling. Then an eval suite takes the system from a measured baseline to a version that is more accurate, cheaper, and knows when to send a field to a human.

The eval suite is the real product. The extractor is what it measures.

Not in scope: web UI, vector database, agent.

## Standing rules (put these in CLAUDE.md in Phase 0 so they persist across sessions)

### Git
- Remote: github.com/[YOUR-GITHUB-USERNAME]/[REPO-NAME]. Use the existing origin.
- Each phase gets a branch: phase-0-setup, phase-1-data, and so on, created from up-to-date main.
- Commit after every small working unit: a module with passing tests, a script that runs, a results file, a doc update. Never batch a whole phase into one commit.
- Push after every commit.
- Conventional commit messages: feat:, fix:, test:, docs:, chore:, ci:, eval: (eval: is for committed result files). The message body says what changed and, for eval: commits, the headline numbers.
- Run git status and look at the diff before every commit. Never commit .env, API keys, raw PDFs, downloaded XML, images, or anything over 1 MB.
- Never force push, never rewrite history, never use --no-verify.
- At the end of each phase: open a PR with gh pr create, with a summary that includes what was built, test status, and any numbers measured. Then STOP and report to me. I merge.

### Data and honesty
- Ground truth comes from IRS XML only. Never invent field values, element names, or numbers. Verify XML element names against real downloaded filings before writing parsers.
- Three fixed splits: dev (~150 filings), calibration (~50), held-out test (~100). The test split is locked: the code must refuse to run on it unless a --final flag is passed, and every final run is logged with timestamp and config hash. We tune only on dev and pick thresholds only on calibration.
- Commit manifests (EIN, tax year, object ID, source URLs, sha256 of each file) and split files with their hashes, not the data itself. One script must rebuild the dataset from the manifests.
- Every results file records: git commit, config hash, model IDs, split hash, date, cost, and latency.
- No content from my employer or any client goes in this repo: no documents, code, or numbers.

### LLM calls
- Use the Anthropic Python SDK. Before writing any call, check the current Anthropic docs for model IDs, structured outputs, prompt caching, the Message Batches API, and which request parameters current models accept. Recent models reject sampling parameters such as temperature, and the API gives no token logprobs, so do not design anything that depends on them.
- Model IDs live in config, never hardcoded. Two tiers: a cheap model and a strong model.
- Before any run that calls the API, print the estimated cost. Ask me before any single run estimated over $[BUDGET, e.g. 3]. Total project budget: $[TOTAL, e.g. 60].
- API key comes from the environment (.env, git-ignored). Commit a .env.example.

### Code
- Python 3.12, uv for packaging (pyproject.toml), ruff, pytest, type hints, Pydantic. Mock LLM calls in unit tests so tests run free and offline.
- Every phase ends with tests passing and CI green.
- When you ask me to run a command other than git, tell me what it does, why it's needed, and what output to expect.

### Writing (README, docs, PR text)
- Plain, specific language. No hype words, no em dashes. Numbers instead of adjectives.

## Phases

### Phase 0: repo setup
- pyproject with uv, package layout (src/<package_name>/), ruff, pytest, .gitignore (data/raw, data/scans, .env, results/runs/*.jsonl traces), .env.example, MIT license.
- CLAUDE.md with the standing rules above, and docs/PLAN.md with this full prompt.
- README skeleton: one-line description, "Results" section placeholder at the top, setup, data, method.
- GitHub Actions workflow: ruff and pytest on every push and PR.
- Done when: CI is green on the phase-0 PR.

### Phase 1: data feasibility and dataset (start with a feasibility check, report before building it all)
- Feasibility first: find out how many hospital filings have BOTH a PDF and an e-file XML. Sources: IRS Form 990 e-file XML downloads (irs.gov) and ProPublica Nonprofit Explorer (API and filing PDFs). A hospital filing is one whose XML contains Schedule H. Check across several tax years and hospital sizes. STOP and report counts, sources, and any access problems. If too few pairs exist, we fall back to hand-labeling 40 filings, and I decide.
- Then: download script driven by manifests, an XML label parser for about 25 fields (core 990 financials such as total revenue, total expenses, net assets; Schedule H such as financial assistance at cost, unreimbursed Medicaid, bad debt expense, Medicare surplus/shortfall, plus EIN, name, yes/no checkboxes, and one or two narrative fields). Show me the proposed field list with XML paths before finalizing it.
- Alignment checks: for each filing, confirm the PDF and XML are the same return (EIN, tax period, a few spot values found in the PDF text). Report mismatches and drop them.
- Synthetic scans: rasterize some text-layer PDFs to images and add realistic scan noise (skew, blur, contrast, JPEG artifacts), so their XML labels still apply. Keep the noise settings in config. Also prepare a folder structure for about 20 real paper filings I will hand-label later.
- Freeze splits (stratified by year, size, and text vs scan) and write their hashes.
- Done when: one command rebuilds the splits from scratch and the hashes match.

### Phase 2: baseline extractor with basic tracing
- Pydantic schema for the fields, filled through structured outputs.
- Routing: PDFs with a usable text layer go to the text path (PyMuPDF or pdfplumber text, then cheap model). Scans go through Tesseract OCR plus a vision model with page images. Record which path each document took.
- Page finding: send only relevant pages, not the whole filing, and log tokens per document.
- Basic tracing from day one: one JSONL trace per document with a span per step (parse, route, extract) holding inputs, outputs, tokens, cost, latency, and errors. Langfuse comes later; these traces feed error analysis.
- Retries with backoff and jitter, timeouts, and idempotent result writes, so a rerun does not duplicate work.
- CLI: extract.
- Done when: extract runs on 5 dev filings end to end and writes predictions plus traces.

### Phase 3: eval harness and measured baseline
- Comparators by field type: IDs exact match; dollar amounts numeric with small tolerance (parentheses as negatives, commas, units); yes/no exact; names and addresses normalized string match; narrative fields left for the LLM judge in Phase 9 (mark them "not scored yet").
- Null outcomes: truth empty gives correct null or hallucinated value; truth present gives correct, wrong, or missed. Hallucinations are reported separately.
- Metrics: per-field and overall accuracy, hallucination rate, cost per document, latency p50 and p95. Bootstrap 95% confidence intervals clustered by document (fields in one filing are not independent). Each configuration runs 3 times and the spread is reported.
- CLI: eval and report. report prints a per-field table plus the overall row and saves JSON plus markdown under results/.
- Run the baseline on dev. Commit results with an eval: commit.
- Done when: eval prints per-field accuracy and hallucination rate with confidence intervals for the baseline.

### Phase 4: error analysis tooling (I do the analysis, you build the tools)
- Build a failures export: every failed field on dev with filing ID, field, expected, predicted, outcome, page, the source text snippet, and the trace path. Output as a CSV I can annotate, with empty columns for "note" and "category".
- STOP. I will read at least 100 failures, write notes, and group them into categories. Do not categorize them for me.
- After I hand back the annotated file: a script that counts categories and writes docs/ERROR_ANALYSIS.md with the table. Then fix the largest category I chose, rerun dev, and record before and after.
- Done when: dev shows a before and after for that fix, committed.

### Phase 5: evidence check
- The extractor returns, for every value, a page number and the exact quote it came from.
- Plain code verifies: the quote is found on that page (fuzzy match, tolerant of OCR noise), the quote contains the value after normalization, and the value sits on the expected line. A failed check marks the field.
- Report hallucination rate and accuracy before and after.
- Done when: hallucination rate before and after is in results and the README.

### Phase 6: confidence and review routing
- Per-field signals: evidence check pass, agreement across two cheap runs, OCR confidence for scans, and form arithmetic checks where the form allows them (for example, totals that must equal sums of lines).
- Combine the signals into one score and calibrate it on the calibration split (try isotonic and Platt, and report reliability before and after).
- Choose a threshold on the calibration split that keeps auto-accepted fields under an error budget I set (default 1%). Everything below goes to a review queue file.
- Report auto-accept coverage, accepted-field accuracy, and the accuracy-versus-coverage curve as a chart saved to results/ and shown in the README.
- Done when: the curve is in the README.

### Phase 7: cost cascade
- Cheap model first. Escalate only fields that fail the evidence check or score below threshold, and send only those fields to the strong model.
- Prompt caching for the fixed schema and instructions. Optional: Message Batches API mode for bulk runs.
- Compare cascade vs strong-only on dev: accuracy, cost per document, latency, and escalation rate.
- Done when: the comparison table is committed.

### Phase 8: CI regression gate and Langfuse tracing
- Smoke eval set (about 10 filings, cached where possible) runs on every PR. The full dev suite runs nightly on a schedule. The build fails if any critical field drops below its threshold (thresholds in a config file). The API key comes from GitHub secrets.
- Export traces to Langfuse using the OpenTelemetry GenAI semantic conventions. Keep the JSONL traces too.
- Prove the gate works: open a PR with a deliberately broken prompt and show it fails. Then close that PR.
- Done when: the broken-prompt PR fails CI and a normal PR passes.

### Phase 9: narrative judge and prompt injection set
- LLM judge for narrative fields only: binary pass/fail with a rubric, one dimension, "unknown" allowed, structured verdict. Export about 100 verdicts for me to label (STOP for my labels), then report the judge's TPR and TNR against my labels.
- Injection set: about 20 dev filings with planted instructions in the page text (for example a line telling the model to report revenue as zero). Measure how often the output changes. Add a defense (instructions treating document text as data, the evidence check, and any other mitigation) and report the injection success rate before and after.
- Done when: judge TPR and TNR and the injection success rate are in results.

### Phase 10: release
- One final run on the held-out test split with --final, using the configuration chosen on dev.
- README: the first screen is the results table (test-split numbers with confidence intervals), then the accuracy-coverage chart and the cascade comparison, then how to reproduce, method, error analysis summary, limitations, and a note that all data is public tax filings with no patient information.
- Dockerfile that runs the CLI. EXPERIMENTS.md listing every experiment with date, config, and result, including rejected ideas.
- Done when: someone else could reproduce the results table by following the README alone. Test this yourself in a clean checkout.

### Phase 11 (stretch, only if I say so): local model tier
- A small open model through Hugging Face as the cheapest cascade tier, optionally LoRA fine-tuned on the dev split only. It appears as a row in the cascade comparison.

## How to start

Read this whole prompt. Write CLAUDE.md and docs/PLAN.md first, then do Phase 0. Tell me anything in this plan that is wrong or out of date (APIs, data sources, libraries) before building on it.
