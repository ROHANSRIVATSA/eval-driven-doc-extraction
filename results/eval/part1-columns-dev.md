# Eval: part1-columns-4e81674d-dev

- Split: dev (150 filings, sha256 da9fcdbbf4e0594d)
- Config hash: 4e81674d7d59ff62; models: cheap gemini-3.5-flash-lite, strong gemini-3.8-flash
- Runs: 1; git commits: 2781903
- Scored fields: 31 per filing; not scored yet: mission_brief, mission_statement
- Created: 2026-12-25T01:41:58+00:00

## Overall

| Metric | Value | 95% CI (bootstrap over filings) |
|---|---|---|
| Accuracy | 95.7% | 95.1 to 96.3 |
| Hallucination rate | 39.2% | 24.2 to 56.2 |

Accuracy per run: 95.7% (range 95.7% to 95.7%, stdev 0.00 points).

Outcomes over all runs: correct 4420, correct_null 31, wrong 154, missed 25, hallucinated 20, no_prediction 0

By input variant: clean 95.0% (108 filings), scan 97.7% (42 filings)

## Cost and latency

- Per filing: 1.02 requests, 6,854 input and 839 output tokens; $0.00415 at list price ($0 on the free tier).
- Totals over all runs: 153 requests, 1,028,081 input and 125,824 output tokens.
- Latency per filing, p50 by run: 4.1 s; p95 by run: 8.46 s

## Per field

| Field | Type | Accuracy | 95% CI | Hallucination | Correct | Null ok | Wrong | Missed | Halluc. | No pred |
|---|---|---|---|---|---|---|---|---|---|---|
| ein | id | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| org_name | name | 89.3% | 84.0 to 94.0 | n/a | 134 | 0 | 16 | 0 | 0 | 0 |
| state | code | 95.3% | 92.0 to 98.0 | 100.0% | 143 | 0 | 6 | 0 | 1 | 0 |
| tax_period_end | date | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| tax_year | year | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| gross_receipts | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| voting_members | count | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| employee_count | count | 95.3% | 92.0 to 98.7 | n/a | 143 | 0 | 6 | 1 | 0 | 0 |
| program_service_revenue_cy | amount | 80.7% | 74.7 to 86.7 | n/a | 121 | 0 | 29 | 0 | 0 | 0 |
| total_revenue_py | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 0 | 1 | 0 | 0 |
| total_revenue_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| salaries_cy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 0 | 1 | 0 | 0 |
| total_expenses_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| revenue_less_expenses_cy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| total_assets_eoy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| total_liabilities_eoy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| net_assets_eoy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| fa_policy | bool | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| fa_written_policy | bool | 100.0% | 100.0 to 100.0 | 0.0% | 149 | 1 | 0 | 0 | 0 | 0 |
| community_benefit_report | bool | 98.0% | 95.3 to 100.0 | 100.0% | 147 | 0 | 0 | 0 | 3 | 0 |
| fa_at_cost_net | amount | 97.3% | 94.7 to 99.3 | 42.9% | 142 | 4 | 1 | 0 | 3 | 0 |
| unreimbursed_medicaid_net | amount | 91.3% | 86.7 to 95.3 | 12.5% | 123 | 14 | 4 | 7 | 2 | 0 |
| total_fa_means_tested_net | amount | 94.0% | 90.0 to 97.3 | 33.3% | 139 | 2 | 6 | 2 | 1 | 0 |
| total_community_benefit_net | amount | 59.3% | 52.0 to 67.3 | 0.0% | 88 | 1 | 52 | 9 | 0 | 0 |
| total_community_benefit_pct | percent | 90.0% | 85.3 to 94.7 | 50.0% | 134 | 1 | 12 | 2 | 1 | 0 |
| bad_debt_reported | bool | 94.0% | 90.0 to 97.3 | 100.0% | 141 | 0 | 6 | 0 | 3 | 0 |
| bad_debt_expense | amount | 96.0% | 92.7 to 98.7 | 27.3% | 136 | 8 | 2 | 1 | 3 | 0 |
| medicare_revenue | amount | 98.7% | 96.7 to 100.0 | n/a | 148 | 0 | 2 | 0 | 0 | 0 |
| medicare_cost | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| medicare_surplus_shortfall | amount | 98.0% | 95.3 to 100.0 | 100.0% | 147 | 0 | 0 | 0 | 3 | 0 |
| hospital_facilities_count | count | 93.3% | 89.3 to 97.3 | n/a | 140 | 0 | 9 | 1 | 0 | 0 |
| **Overall** | | **95.7%** | 95.1 to 96.3 | 39.2% | 4420 | 31 | 154 | 25 | 20 | 0 |
