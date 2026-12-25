# Eval: part1-columns-8f5c26bb-test

- Split: test (100 filings, sha256 17f2362f64422222)
- Config hash: 8f5c26bbb4e3207a; models: cheap gemini-3.5-flash-lite, strong gemini-3.8-flash
- Runs: 1; git commits: 68efbc6
- Scored fields: 31 per filing; not scored yet: mission_brief, mission_statement
- Created: 2026-12-25T03:04:35+00:00

## Overall

| Metric | Value | 95% CI (bootstrap over filings) |
|---|---|---|
| Accuracy | 96.9% | 96.1 to 97.5 |
| Hallucination rate | 30.3% | 12.8 to 50.0 |

Accuracy per run: 96.9% (range 96.9% to 96.9%, stdev 0.00 points).

Outcomes over all runs: correct 2980, correct_null 23, wrong 76, missed 11, hallucinated 10, no_prediction 0

By input variant: clean 95.9% (66 filings), scan 98.8% (34 filings)

## Cost and latency

- Per filing: 1.08 requests, 7,224 input and 889 output tokens; $0.00439 at list price ($0 on the free tier).
- Totals over all runs: 108 requests, 722,416 input and 88,890 output tokens.
- Latency per filing, p50 by run: 4.2 s; p95 by run: 8.41 s

## Per field

| Field | Type | Accuracy | 95% CI | Hallucination | Correct | Null ok | Wrong | Missed | Halluc. | No pred |
|---|---|---|---|---|---|---|---|---|---|---|
| ein | id | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| org_name | name | 86.0% | 79.0 to 92.0 | n/a | 86 | 0 | 14 | 0 | 0 | 0 |
| state | code | 98.0% | 95.0 to 100.0 | n/a | 98 | 0 | 2 | 0 | 0 | 0 |
| tax_period_end | date | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| tax_year | year | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| gross_receipts | amount | 99.0% | 97.0 to 100.0 | n/a | 99 | 0 | 1 | 0 | 0 | 0 |
| voting_members | count | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| employee_count | count | 99.0% | 97.0 to 100.0 | n/a | 99 | 0 | 1 | 0 | 0 | 0 |
| program_service_revenue_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| total_revenue_py | amount | 100.0% | 100.0 to 100.0 | 0.0% | 99 | 1 | 0 | 0 | 0 | 0 |
| total_revenue_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| salaries_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| total_expenses_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| revenue_less_expenses_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| total_assets_eoy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| total_liabilities_eoy | amount | 99.0% | 97.0 to 100.0 | n/a | 99 | 0 | 1 | 0 | 0 | 0 |
| net_assets_eoy | amount | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| fa_policy | bool | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| fa_written_policy | bool | 100.0% | 100.0 to 100.0 | n/a | 100 | 0 | 0 | 0 | 0 | 0 |
| community_benefit_report | bool | 98.0% | 95.0 to 100.0 | 100.0% | 98 | 0 | 0 | 0 | 2 | 0 |
| fa_at_cost_net | amount | 98.0% | 95.0 to 100.0 | 50.0% | 97 | 1 | 1 | 0 | 1 | 0 |
| unreimbursed_medicaid_net | amount | 89.0% | 82.0 to 95.0 | 33.3% | 83 | 6 | 4 | 4 | 3 | 0 |
| total_fa_means_tested_net | amount | 92.0% | 86.0 to 97.0 | 100.0% | 92 | 0 | 7 | 0 | 1 | 0 |
| total_community_benefit_net | amount | 70.0% | 61.0 to 79.0 | 0.0% | 69 | 1 | 27 | 3 | 0 | 0 |
| total_community_benefit_pct | percent | 90.0% | 83.0 to 95.0 | 0.0% | 89 | 1 | 10 | 0 | 0 | 0 |
| bad_debt_reported | bool | 99.0% | 97.0 to 100.0 | 100.0% | 99 | 0 | 0 | 0 | 1 | 0 |
| bad_debt_expense | amount | 98.0% | 95.0 to 100.0 | 0.0% | 91 | 7 | 1 | 1 | 0 | 0 |
| medicare_revenue | amount | 98.0% | 95.0 to 100.0 | 0.0% | 96 | 2 | 2 | 0 | 0 | 0 |
| medicare_cost | amount | 100.0% | 100.0 to 100.0 | 0.0% | 98 | 2 | 0 | 0 | 0 | 0 |
| medicare_surplus_shortfall | amount | 97.0% | 93.0 to 100.0 | 50.0% | 95 | 2 | 1 | 0 | 2 | 0 |
| hospital_facilities_count | count | 93.0% | 88.0 to 97.0 | n/a | 93 | 0 | 4 | 3 | 0 | 0 |
| **Overall** | | **96.9%** | 96.1 to 97.5 | 30.3% | 2980 | 23 | 76 | 11 | 10 | 0 |
