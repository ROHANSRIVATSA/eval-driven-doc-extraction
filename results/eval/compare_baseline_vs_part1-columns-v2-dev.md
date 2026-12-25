# Compare: baseline-dev (base) vs part1-columns-v2-dev (new)

- Split: dev (150 filings, sha256 da9fcdbbf4e0594d)
- Base: config 09e8d49fa629c369, runs baseline-09e8d49f-dev, baseline-09e8d49f-dev-r2
- New: config 8f5c26bbb4e3207a, runs part1-columns-8f5c26bb-dev
- Paired bootstrap over filings: both sides use the same resampled filings, so the interval is on the difference.
- Created: 2026-12-25T01:55:48+00:00

## Overall

| Metric | Base | New | Change (points) | 95% CI of change |
|---|---|---|---|---|
| Accuracy | 95.0% | 96.1% | +1.1 | +0.3 to +2.1 |
| Hallucination rate | 38.2% | 41.2% | +2.9 | -3.3 to +9.0 |

Filing-fields that got better: 103; got worse: 37 (correctness averaged over each side's runs).

## Fields that changed

| Field | Base | New | Change (points) | 95% CI | Better | Worse |
|---|---|---|---|---|---|---|
| salaries_cy | 92.3% | 99.3% | +7.0 | +3.3 to +11.3 | 12 | 0 |
| program_service_revenue_cy | 95.0% | 100.0% | +5.0 | +2.0 to +8.3 | 10 | 0 |
| revenue_less_expenses_cy | 94.7% | 99.3% | +4.7 | +1.7 to +8.0 | 8 | 0 |
| total_expenses_cy | 96.0% | 100.0% | +4.0 | +1.3 to +7.3 | 7 | 0 |
| total_community_benefit_net | 60.0% | 64.0% | +4.0 | +1.0 to +7.7 | 9 | 2 |
| total_liabilities_eoy | 96.0% | 99.3% | +3.3 | +1.0 to +6.3 | 6 | 0 |
| net_assets_eoy | 96.7% | 100.0% | +3.3 | +1.0 to +6.3 | 6 | 0 |
| total_revenue_py | 96.3% | 99.3% | +3.0 | +0.7 to +5.7 | 6 | 0 |
| total_revenue_cy | 97.0% | 100.0% | +3.0 | +0.7 to +5.7 | 6 | 0 |
| total_assets_eoy | 96.7% | 99.3% | +2.7 | -0.3 to +6.0 | 6 | 1 |
| total_community_benefit_pct | 91.3% | 93.3% | +2.0 | -1.3 to +5.3 | 5 | 2 |
| total_fa_means_tested_net | 93.3% | 94.7% | +1.3 | -1.0 to +4.0 | 4 | 1 |
| fa_at_cost_net | 95.0% | 96.0% | +1.0 | -0.7 to +3.3 | 2 | 1 |
| org_name | 89.7% | 90.0% | +0.3 | -3.0 to +3.7 | 6 | 5 |
| bad_debt_expense | 96.3% | 96.7% | +0.3 | +0.0 to +1.0 | 1 | 0 |
| unreimbursed_medicaid_net | 90.0% | 90.0% | +0.0 | -2.7 to +3.0 | 3 | 3 |
| medicare_cost | 99.7% | 99.3% | -0.3 | -2.0 to +1.0 | 1 | 1 |
| fa_written_policy | 100.0% | 99.3% | -0.7 | -2.0 to +0.0 | 0 | 1 |
| state | 93.7% | 92.7% | -1.0 | -2.7 to +0.0 | 0 | 2 |
| medicare_revenue | 99.0% | 98.0% | -1.0 | -2.7 to +0.0 | 0 | 2 |
| hospital_facilities_count | 92.0% | 90.7% | -1.3 | -3.7 to +0.3 | 1 | 3 |
| employee_count | 96.3% | 94.7% | -1.7 | -4.0 to +0.0 | 0 | 3 |
| voting_members | 100.0% | 98.0% | -2.0 | -4.7 to +0.0 | 0 | 3 |
| bad_debt_reported | 93.0% | 90.7% | -2.3 | -6.0 to +1.0 | 4 | 7 |
