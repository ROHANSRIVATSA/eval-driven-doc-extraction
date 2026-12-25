# Experiments

Every run that called the model, in order, with its config and result. Dev split unless noted. Accuracy is over 31 scored fields per filing. Run records are in `results/runs/<run_id>/run.json` and evals in `results/eval/`.

| Date | Run ID | Config | Filings x runs | Result | Kept? |
|---|---|---|---|---|---|
| 2026-12-22 | baseline-11a22d66-dev | baseline, scans to 3.8 Flash | 5 x 1 | Pipeline check: 0 failed, 8 requests. Not scored. | Superseded |
| 2026-12-22 | baseline-09e8d49f-dev, -r2 | baseline, scans to Flash-Lite | 150 x 2 | 95.0% (CI 93.9 to 96.0); runs 95.0% and 95.0% | Baseline |
| 2026-12-22 to 24 | part1-columns-4e81674d-dev | part1-columns, first version | 150 x 1 | 95.7% (CI 95.1 to 96.3); paired change +0.7 (CI -0.2 to +1.7); program_service_revenue_cy fell 95.0% to 80.7% | Rejected |
| 2026-12-24 | part1-columns-8f5c26bb-dev | part1-columns, line 8 slot added | 150 x 1 | 96.1% (CI 95.5 to 96.7); paired change +1.1 (CI +0.3 to +2.1) | Chosen for test |

## Notes per experiment

**Scans on the strong model (baseline-11a22d66).** The first design sent scanned filings (page images) to `gemini-3.8-flash`. That model allows 20 requests a day on the free tier, and dev has 42 scans, so one dev run would take more than two days. Scans moved to `gemini-3.5-flash-lite` with page images (`routing.vision_tier = "cheap"`). Scans then scored 97.9%, higher than clean filings at 93.9%, so the cheaper model was not the bottleneck.

**Baseline (09e8d49f).** Two runs instead of the planned three: Gemini returned "503 high demand" on 41 and 53 calls, every retry counts against the daily quota, and a third run did not fit. The two runs differ by 0.03 points, so the model's errors are systematic, not random.

**Two-column Part I, first version (4e81674d).** From the error analysis ([ERROR_ANALYSIS.md](ERROR_ANALYSIS.md)): 61 of 258 failures were the model taking the wrong column of Form 990 Part I. The schema asked for both columns of lines 9 to 22. The 8 targeted fields other than line 9 improved by 3.0 to 7.0 points, but on 29 filings the model put line 8 into the line 9 slot. Rejected.

**Two-column Part I, second version (8f5c26bb).** Line 8 got a slot that maps to no field. Errors on the 9 targeted fields fell from 58 and 60 per baseline run to 5. Errors on the other 22 fields: 173 and 173 before, 175 after. Output tokens per filing rose from 629 to 883 for the extra column.

## Ideas not run

| Idea | Why not |
|---|---|
| Third baseline run | Quota: each run is about 200 requests with retries out of 500 a day. |
| Second run of the chosen config | Same quota limit. Fields that dropped by 1 to 2 points all have intervals that include zero. |
| Fix for OCR digit errors (47 failures, second largest) | Needs a different OCR engine or sending page images for every filing; out of the trimmed scope. |
| Evidence check, confidence calibration, cheap-to-strong cascade, narrative judge, local model | Dropped on 2026-12-22 when the scope was trimmed ([PLAN.md](PLAN.md)). |
