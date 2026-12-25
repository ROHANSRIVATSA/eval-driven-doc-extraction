# Eval: part1-columns-8f5c26bb-dev

- Split: dev (150 filings, sha256 da9fcdbbf4e0594d)
- Config hash: 8f5c26bbb4e3207a; models: cheap gemini-3.5-flash-lite, strong gemini-3.8-flash
- Runs: 1; git commits: 973677d
- Scored fields: 31 per filing; not scored yet: mission_brief, mission_statement
- Created: 2026-12-25T01:55:47+00:00

## Overall

| Metric | Value | 95% CI (bootstrap over filings) |
|---|---|---|
| Accuracy | 96.1% | 95.5 to 96.7 |
| Hallucination rate | 41.2% | 25.0 to 58.7 |

Accuracy per run: 96.1% (range 96.1% to 96.1%, stdev 0.00 points).

Outcomes over all runs: correct 4440, correct_null 30, wrong 127, missed 32, hallucinated 21, no_prediction 0

By input variant: clean 95.3% (108 filings), scan 98.2% (42 filings)

## Cost and latency

- Per filing: 1.067 requests, 6,854 input and 883 output tokens; $0.00426 at list price ($0 on the free tier).
- Totals over all runs: 160 requests, 1,028,081 input and 132,379 output tokens.
- Latency per filing, p50 by run: 4.37 s; p95 by run: 8.36 s

## Per field

| Field | Type | Accuracy | 95% CI | Hallucination | Correct | Null ok | Wrong | Missed | Halluc. | No pred |
|---|---|---|---|---|---|---|---|---|---|---|
| ein | id | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| org_name | name | 90.0% | 84.7 to 94.7 | n/a | 135 | 0 | 15 | 0 | 0 | 0 |
| state | code | 92.7% | 88.7 to 96.0 | 100.0% | 139 | 0 | 10 | 0 | 1 | 0 |
| tax_period_end | date | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| tax_year | year | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| gross_receipts | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| voting_members | count | 98.0% | 95.3 to 100.0 | n/a | 147 | 0 | 3 | 0 | 0 | 0 |
| employee_count | count | 94.7% | 90.7 to 98.0 | n/a | 142 | 0 | 7 | 1 | 0 | 0 |
| program_service_revenue_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| total_revenue_py | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 0 | 1 | 0 | 0 |
| total_revenue_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| salaries_cy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 0 | 1 | 0 | 0 |
| total_expenses_cy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| revenue_less_expenses_cy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| total_assets_eoy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| total_liabilities_eoy | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| net_assets_eoy | amount | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| fa_policy | bool | 100.0% | 100.0 to 100.0 | n/a | 150 | 0 | 0 | 0 | 0 | 0 |
| fa_written_policy | bool | 99.3% | 98.0 to 100.0 | 100.0% | 149 | 0 | 0 | 0 | 1 | 0 |
| community_benefit_report | bool | 98.0% | 95.3 to 100.0 | 100.0% | 147 | 0 | 0 | 0 | 3 | 0 |
| fa_at_cost_net | amount | 96.0% | 92.7 to 98.7 | 57.1% | 141 | 3 | 2 | 0 | 4 | 0 |
| unreimbursed_medicaid_net | amount | 90.0% | 85.3 to 94.7 | 18.8% | 122 | 13 | 3 | 9 | 3 | 0 |
| total_fa_means_tested_net | amount | 94.7% | 90.7 to 98.0 | 33.3% | 140 | 2 | 5 | 2 | 1 | 0 |
| total_community_benefit_net | amount | 64.0% | 56.7 to 71.3 | 0.0% | 95 | 1 | 44 | 10 | 0 | 0 |
| total_community_benefit_pct | percent | 93.3% | 89.3 to 96.7 | 50.0% | 139 | 1 | 8 | 1 | 1 | 0 |
| bad_debt_reported | bool | 90.7% | 86.0 to 95.3 | 100.0% | 136 | 0 | 11 | 0 | 3 | 0 |
| bad_debt_expense | amount | 96.7% | 93.3 to 99.3 | 9.1% | 135 | 10 | 3 | 1 | 1 | 0 |
| medicare_revenue | amount | 98.0% | 95.3 to 100.0 | n/a | 147 | 0 | 3 | 0 | 0 | 0 |
| medicare_cost | amount | 99.3% | 98.0 to 100.0 | n/a | 149 | 0 | 1 | 0 | 0 | 0 |
| medicare_surplus_shortfall | amount | 98.0% | 95.3 to 100.0 | 100.0% | 147 | 0 | 0 | 0 | 3 | 0 |
| hospital_facilities_count | count | 90.7% | 86.0 to 94.7 | n/a | 136 | 0 | 8 | 6 | 0 | 0 |
| **Overall** | | **96.1%** | 95.5 to 96.7 | 41.2% | 4440 | 30 | 127 | 32 | 21 | 0 |
