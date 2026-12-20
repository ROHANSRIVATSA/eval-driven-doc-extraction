# Phase 1 feasibility: hospital filings with both XML and PDF

Date: 2026-12-17. Script: [scripts/feasibility.py](../scripts/feasibility.py), run from commit `c51ecd3` with `--per-year 50 --seed 7`. Raw results: [results/feasibility/](../results/feasibility/).

## Question

How many nonprofit hospital filings have both an IRS e-file XML (the labels) and a PDF of the same return (the input)?

## Method

1. **Hospital candidates.** The IRS Business Master File (`eo1.csv` to `eo4.csv`) lists 8,522 organizations with an NTEE code from E20 to E24 (hospitals) or foundation code 12 (hospital under section 170(b)(1)(A)(iii)).
2. **Filings.** The IRS e-file indexes for 2023, 2024, and 2025 list 5,631, 5,688, and 5,778 Form 990 returns from those organizations.
3. **Sample.** 50 random returns per index year, 150 in total.
4. **XML check.** Each XML was read out of the remote IRS zip with HTTP range requests. A filing counts as a hospital filing if its XML contains `IRS990ScheduleH`.
5. **PDF check.** The ProPublica Nonprofit Explorer API gives the PDF file name for each EIN and tax period. The file itself was confirmed on the IRS server at `https://apps.irs.gov/pub/epostcard/cor/<file name>`.
6. **Text layer.** 12 PDFs (4 per index year) were downloaded and checked for extractable text.

## Results

| Index year | Candidate 990s | Sampled | Schedule H | Schedule H with IRS PDF | Est. hospital filings | Est. XML+PDF pairs |
|---|---|---|---|---|---|---|
| 2023 | 5,631 | 50 | 20 | 18 | 2,252 | 2,027 |
| 2024 | 5,688 | 50 | 25 | 21 | 2,844 | 2,389 |
| 2025 | 5,778 | 50 | 20 | 20 | 2,311 | 2,311 |
| **Total** | **17,097** | **150** | **65** | **59** | | |

- All 150 XMLs were found.
- 59 of the 65 Schedule H filings (91%) have a PDF on the IRS server.
- The estimates are candidate count × sample rate, from 50 filings per year, so they are rough. They are still about 20 times the roughly 300 filings the plan needs.

**Which hospital signal predicts Schedule H**

| BMF signal | Candidates (3 years) | Schedule H in sample |
|---|---|---|
| NTEE E20-E24 and foundation code 12 | 6,693 | 52/61 |
| NTEE E20-E24 only | 4,454 | 7/42 |
| Foundation code 12 only | 5,950 | 6/47 |

**Hospital size** (current-year total revenue, Schedule H filings only)

| Revenue | Schedule H | With IRS PDF |
|---|---|---|
| under $100M | 26 | 23 |
| $100M to $500M | 27 | 24 |
| $500M to $1B | 6 | 6 |
| $1B and over | 6 | 6 |

## Findings that change the plan

1. **The PDFs have no text layer.** None of the 12 PDFs checked has extractable text. Each one is a "PDF TIFF Wrapper" holding one image per page, 62 to 333 pages per return. The text path in Phase 2 (PDF text, then a cheap model) has nothing to read. Every document needs OCR, a vision model, or both.
2. **The PDF images are drawn from the e-filed data.** Each page header reads "efile GRAPHIC print - DO NOT PROCESS | As Filed Data". The IRS draws these pages from the return as filed, the same data as the XML. On the filing checked by hand (EIN 14-1348692, tax period 2023-06), Part I line 12 shows current-year total revenue of 736,485,460, the same value as `CYTotalRevenueAmt` in the XML. So labels and PDFs should agree, and the images are clean typed pages, not scans of paper.
3. **ProPublica's PDF downloads are behind a bot check.** Requests to ProPublica's PDF links return HTTP 403 with a Cloudflare challenge page. The ProPublica API (JSON) works without a key and gives the file name, and the same file downloads from the IRS server with no bot check. The dataset uses the API for file names and the IRS server for the files.
4. **Two IRS index quirks.** Some 2024 batch IDs end in a lowercase letter (`2024_TEOS_XML_04a`) while the zip names are uppercase. The 2025 index puts 163,540 returns in `2025_TEOS_XML_05A`, which the server splits into `05A` and `05B`. The 2023 index has no batch column at all. The script handles all three.
5. **Some IRS zips use Deflate64.** `2025_TEOS_XML_05A`, `05B`, and `11B` use compression method 9, which Python's `zipfile` cannot read. `hospital990.remote_zip.read_member` decodes them with `inflate64`.
6. **PyMuPDF has no Intel macOS wheel.** PyMuPDF 2.2 fails to build from source on this Mac. pypdfium2 reads and renders the PDFs instead.

## Open questions for Rohan (answered 2026-12-18, see the PLAN amendments)

- **Real paper filings.** Large organizations have had to e-file Form 990 for years, so recent hospital returns are unlikely to exist as paper scans. Finding about 20 real paper filings may mean going back to returns filed before e-filing was required. This has not been checked.
- **Input paths.** With no text layer, the two Phase 2 paths could become (a) Tesseract OCR text, then the cheap model, and (b) page images, then a vision model. The synthetic scan noise from the plan applies to both.
