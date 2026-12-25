# Compare: baseline-dev (base) vs part1-columns-dev (new)

- Split: dev (150 filings, sha256 da9fcdbbf4e0594d)
- Base: config 09e8d49fa629c369, runs baseline-09e8d49f-dev, baseline-09e8d49f-dev-r2
- New: config 4e81674d7d59ff62, runs part1-columns-4e81674d-dev
- Paired bootstrap over filings: both sides use the same resampled filings, so the interval is on the difference.
- Created: 2026-12-25T01:41:59+00:00

## Overall

| Metric | Base | New | Change (points) | 95% CI of change |
|---|---|---|---|---|
| Accuracy | 95.0% | 95.7% | +0.7 | -0.2 to +1.7 |
| Hallucination rate | 38.2% | 39.2% | +1.0 | -3.8 to +7.3 |

Filing-fields that got better: 98; got worse: 53 (correctness averaged over each side's runs).

## Fields that changed

| Field | Base | New | Change (points) | 95% CI | Better | Worse |
|---|---|---|---|---|---|---|
| salaries_cy | 92.3% | 99.3% | +7.0 | +3.3 to +11.3 | 12 | 0 |
| revenue_less_expenses_cy | 94.7% | 99.3% | +4.7 | +1.7 to +8.0 | 8 | 0 |
| total_expenses_cy | 96.0% | 100.0% | +4.0 | +1.3 to +7.3 | 7 | 0 |
| total_assets_eoy | 96.7% | 100.0% | +3.3 | +1.0 to +6.3 | 6 | 0 |
| total_liabilities_eoy | 96.0% | 99.3% | +3.3 | +1.0 to +6.3 | 6 | 0 |
| net_assets_eoy | 96.7% | 100.0% | +3.3 | +1.0 to +6.3 | 6 | 0 |
| total_revenue_py | 96.3% | 99.3% | +3.0 | +0.7 to +5.7 | 6 | 0 |
| total_revenue_cy | 97.0% | 100.0% | +3.0 | +0.7 to +5.7 | 6 | 0 |
| fa_at_cost_net | 95.0% | 97.3% | +2.3 | +0.3 to +5.0 | 4 | 0 |
| state | 93.7% | 95.3% | +1.7 | +0.0 to +4.0 | 3 | 0 |
| unreimbursed_medicaid_net | 90.0% | 91.3% | +1.3 | -1.7 to +4.7 | 5 | 2 |
| hospital_facilities_count | 92.0% | 93.3% | +1.3 | +0.0 to +3.0 | 3 | 0 |
| bad_debt_reported | 93.0% | 94.0% | +1.0 | -2.3 to +4.3 | 7 | 3 |
| total_fa_means_tested_net | 93.3% | 94.0% | +0.7 | -1.7 to +3.3 | 3 | 2 |
| medicare_cost | 99.7% | 100.0% | +0.3 | +0.0 to +1.0 | 1 | 0 |
| org_name | 89.7% | 89.3% | -0.3 | -2.7 to +2.0 | 3 | 4 |
| bad_debt_expense | 96.3% | 96.0% | -0.3 | -2.3 to +1.7 | 1 | 2 |
| medicare_revenue | 99.0% | 98.7% | -0.3 | -1.0 to +0.0 | 0 | 1 |
| total_community_benefit_net | 60.0% | 59.3% | -0.7 | -3.3 to +2.3 | 3 | 6 |
| employee_count | 96.3% | 95.3% | -1.0 | -2.7 to +0.0 | 0 | 2 |
| total_community_benefit_pct | 91.3% | 90.0% | -1.3 | -3.3 to +0.0 | 0 | 2 |
| program_service_revenue_cy | 95.0% | 80.7% | -14.3 | -21.0 to -7.3 | 8 | 29 |
