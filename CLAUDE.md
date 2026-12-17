# CLAUDE.md

Standing rules for this repo. They apply in every session. The full project plan is in [docs/PLAN.md](docs/PLAN.md); read it before starting a phase.

## Project

Eval-driven extraction of about 25 financial fields from nonprofit hospital tax filings (IRS Form 990 with Schedule H) as PDFs. The IRS e-file XML for the same filing is the ground truth. The eval suite is the real product; the extractor is what it measures.

Not in scope: web UI, vector database, agent.

## Working mode

- Work in phases (see docs/PLAN.md). Do not start a phase until Rohan approves the previous one.
- At the end of each phase: open a PR with `gh pr create`, then STOP and report. Rohan merges.
- When asking Rohan to run a command other than git, say what it does, why it is needed, and what output to expect.

## Git

- Remote: github.com/ROHANSRIVATSA/eval-driven-doc-extraction (existing `origin`).
- Each phase gets a branch (`phase-0-setup`, `phase-1-data`, ...) created from up-to-date `main`.
- Commit after every small working unit: a module with passing tests, a script that runs, a results file, a doc update. Never batch a whole phase into one commit.
- Push after every commit.
- Conventional commit messages: `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `ci:`, `eval:` (`eval:` is for committed result files). The body says what changed and, for `eval:` commits, the headline numbers.
- Run `git status` and look at the diff before every commit. Never commit `.env`, API keys, raw PDFs, downloaded XML, images, or anything over 1 MB.
- Never commit the personal planning notes (`AI engineer portfolio projects build spec*.md`); they are excluded in `.git/info/exclude`.
- Never force push, never rewrite history, never use `--no-verify`.

## Data and honesty

- Ground truth comes from IRS XML only. Never invent field values, element names, or numbers. Verify XML element names against real downloaded filings before writing parsers.
- Three fixed splits: dev, calibration, held-out test (sizes set in Phase 1 to fit free-tier rate limits; original target 150 / 50 / 100). The test split is locked: code refuses to run on it unless `--final` is passed, and every final run is logged with timestamp and config hash. Tune only on dev; pick thresholds only on calibration.
- Commit manifests (EIN, tax year, object ID, source URLs, sha256 of each file) and split files with their hashes, not the data itself. One script must rebuild the dataset from the manifests.
- Every results file records: git commit, config hash, model IDs, split hash, date, token usage and request count (and dollar cost at list price, for reference), and latency.
- No content from Rohan's employer or any client goes in this repo: no documents, code, or numbers.

## LLM calls

- Budget is $0. Use free tiers only. Never enable billing or call a paid endpoint.
- Provider: Google Gemini API free tier through the official `google-genai` Python SDK (docs now live at aistudio.google.com/docs). The provider sits behind one small interface in the package so it can be swapped.
- Before writing any call, check the current provider docs for model IDs, structured outputs, caching, rate limits, and which request parameters current models accept. Current Gemini models ignore temperature and other sampling parameters, so measure variance with repeated runs. Do not design anything that depends on token logprobs.
- Free-tier prompts and responses may be used by Google to improve its products. Only public IRS data goes to the API.
- Model IDs live in config, never hardcoded. Two tiers: a cheap model and a strong model.
- Before any run that calls an API, print the estimated request and token count and compare it to the free-tier daily limits. Ask Rohan before any run expected to use more than half of a day's free quota for any model.
- API keys come from the environment (`.env`, git-ignored). `.env.example` is committed.

## Code

- Python 3.12, uv for packaging (`pyproject.toml`), ruff, pytest, type hints, Pydantic.
- uv is installed at `~/.local/bin/uv` (not Homebrew; this Mac is Intel and Homebrew has no bottles for it).
- Mock LLM calls in unit tests so tests run free and offline.
- Every phase ends with tests passing and CI green.

## Writing (README, docs, PR text)

- Plain, specific language. No hype words, no em dashes. Numbers instead of adjectives.
