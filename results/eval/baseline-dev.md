# Eval: baseline-09e8d49f-dev, baseline-09e8d49f-dev-r2

- Split: dev (150 filings, sha256 da9fcdbbf4e0594d)
- Config hash: 09e8d49fa629c369; models: cheap gemini-3.5-flash-lite, strong gemini-3.8-flash
- Runs: 2; git commits: 4daf335, 71c29cc
- Scored fields: 31 per filing; not scored yet: mission_brief, mission_statement
- Created: 2026-12-22T22:02:27+00:00

## Overall

| Metric | Value | 95% CI (bootstrap over filings) |
|---|---|---|
| Accuracy | 95.0% | 93.9 to 96.0 |
| Hallucination rate | 38.2% | 24.2 to 54.4 |

Accuracy per run: 95.0%, 95.0% (range 95.0% to 95.0%, stdev 0.03 points).

Outcomes over all runs: correct 8773, correct_null 63, wrong 342, missed 83, hallucinated 39, no_prediction 0

By input variant: clean 93.9% (108 filings), scan 97.9% (42 filings)

## Cost and latency

- Per filing: 1.313 requests, 6,790 input and 629 output tokens; $0.00361 at list price ($0 on the free tier).
- Totals over all runs: 394 requests, 2,036,962 input and 188,708 output tokens.
- Latency per filing, p50 by run: 6.1 s, 5.56 s; p95 by run: 11.08 s, 11.79 s

## Per field

| Field | Type | Accuracy | 95% CI | Hallucination | Correct | Null ok | Wrong | Missed | Halluc. | No pred |
|---|---|---|---|---|---|---|---|---|---|---|
| ein | id | 100.0% | 100.0 to 100.0 | n/a | 300 | 0 | 0 | 0 | 0 | 0 |
| org_name | name | 89.7% | 84.7 to 94.3 | n/a | 269 | 0 | 31 | 0 | 0 | 0 |
| state | code | 93.7% | 89.7 to 97.3 | 100.0% | 281 | 0 | 17 | 0 | 2 | 0 |
| tax_period_end | date | 100.0% | 100.0 to 100.0 | n/a | 300 | 0 | 0 | 0 | 0 | 0 |
| tax_year | year | 100.0% | 100.0 to 100.0 | n/a | 300 | 0 | 0 | 0 | 0 | 0 |
| gross_receipts | amount | 99.3% | 98.0 to 100.0 | n/a | 298 | 0 | 2 | 0 | 0 | 0 |
| voting_members | count | 100.0% | 100.0 to 100.0 | n/a | 300 | 0 | 0 | 0 | 0 | 0 |
| employee_count | count | 96.3% | 93.0 to 98.7 | n/a | 289 | 0 | 8 | 3 | 0 | 0 |
| program_service_revenue_cy | amount | 95.0% | 91.7 to 98.0 | n/a | 285 | 0 | 15 | 0 | 0 | 0 |
| total_revenue_py | amount | 96.3% | 93.3 to 99.0 | n/a | 289 | 0 | 9 | 2 | 0 | 0 |
| total_revenue_cy | amount | 97.0% | 94.0 to 99.3 | n/a | 291 | 0 | 9 | 0 | 0 | 0 |
| salaries_cy | amount | 92.3% | 88.0 to 96.3 | n/a | 277 | 0 | 13 | 10 | 0 | 0 |
| total_expenses_cy | amount | 96.0% | 92.7 to 98.7 | n/a | 288 | 0 | 12 | 0 | 0 | 0 |
| revenue_less_expenses_cy | amount | 94.7% | 91.0 to 98.0 | n/a | 284 | 0 | 16 | 0 | 0 | 0 |
| total_assets_eoy | amount | 96.7% | 93.7 to 99.0 | n/a | 290 | 0 | 10 | 0 | 0 | 0 |
| total_liabilities_eoy | amount | 96.0% | 92.3 to 98.7 | n/a | 288 | 0 | 12 | 0 | 0 | 0 |
| net_assets_eoy | amount | 96.7% | 93.7 to 99.0 | n/a | 290 | 0 | 10 | 0 | 0 | 0 |
| fa_policy | bool | 100.0% | 100.0 to 100.0 | n/a | 300 | 0 | 0 | 0 | 0 | 0 |
| fa_written_policy | bool | 100.0% | 100.0 to 100.0 | 0.0% | 298 | 2 | 0 | 0 | 0 | 0 |
| community_benefit_report | bool | 98.0% | 95.3 to 100.0 | 100.0% | 294 | 0 | 0 | 0 | 6 | 0 |
| fa_at_cost_net | amount | 95.0% | 91.0 to 98.0 | 50.0% | 278 | 7 | 4 | 4 | 7 | 0 |
| unreimbursed_medicaid_net | amount | 90.0% | 85.3 to 94.3 | 21.9% | 245 | 25 | 11 | 12 | 7 | 0 |
| total_fa_means_tested_net | amount | 93.3% | 89.7 to 97.0 | 33.3% | 276 | 4 | 15 | 3 | 2 | 0 |
| total_community_benefit_net | amount | 60.0% | 53.0 to 67.3 | 0.0% | 178 | 2 | 88 | 32 | 0 | 0 |
| total_community_benefit_pct | percent | 91.3% | 86.7 to 95.3 | 0.0% | 270 | 4 | 21 | 5 | 0 | 0 |
| bad_debt_reported | bool | 93.0% | 89.0 to 96.3 | 100.0% | 279 | 0 | 15 | 0 | 6 | 0 |
| bad_debt_expense | amount | 96.3% | 93.0 to 99.0 | 13.6% | 270 | 19 | 6 | 2 | 3 | 0 |
| medicare_revenue | amount | 99.0% | 97.3 to 100.0 | n/a | 297 | 0 | 3 | 0 | 0 | 0 |
| medicare_cost | amount | 99.7% | 99.0 to 100.0 | n/a | 299 | 0 | 1 | 0 | 0 | 0 |
| medicare_surplus_shortfall | amount | 98.0% | 95.3 to 100.0 | 100.0% | 294 | 0 | 0 | 0 | 6 | 0 |
| hospital_facilities_count | count | 92.0% | 87.3 to 96.0 | n/a | 276 | 0 | 14 | 10 | 0 | 0 |
| **Overall** | | **95.0%** | 93.9 to 96.0 | 38.2% | 8773 | 63 | 342 | 83 | 39 | 0 |
