"""The 33 extracted fields: type, IRS XML path, and form line.

Paths were checked against 17 real Schedule H returns (schema versions 2021v4.2,
2022v5.0, 2023v6.0) on 2026-12-18. The field type decides the comparator in Phase 3.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class FieldType(StrEnum):
    ID = "id"  # exact match
    NAME = "name"  # normalized string match
    CODE = "code"  # exact match, case-insensitive
    DATE = "date"  # ISO date
    YEAR = "year"
    AMOUNT = "amount"  # dollars, may be negative
    COUNT = "count"
    PERCENT = "percent"  # stored as a fraction, 0.0624 for 6.24%
    BOOL = "bool"  # yes/no checkbox
    NARRATIVE = "narrative"  # scored by the LLM judge in Phase 9


HDR = "ReturnHeader"
F990 = "ReturnData/IRS990"
SCH_H = "ReturnData/IRS990ScheduleH"


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: FieldType
    xml_path: str  # relative to <Return>, without namespace prefixes
    form_line: str
    description: str
    continuation: str | None = None  # second XML element whose text is appended, if present


FIELDS: tuple[FieldSpec, ...] = (
    # Identity
    FieldSpec(
        "ein", FieldType.ID, f"{HDR}/Filer/EIN", "Header D", "Employer identification number"
    ),
    FieldSpec(
        "org_name",
        FieldType.NAME,
        f"{HDR}/Filer/BusinessName/BusinessNameLine1Txt",
        "Header C",
        "Name of organization",
        continuation=f"{HDR}/Filer/BusinessName/BusinessNameLine2Txt",
    ),
    FieldSpec(
        "state",
        FieldType.CODE,
        f"{HDR}/Filer/USAddress/StateAbbreviationCd",
        "Header C",
        "State of the organization's address",
    ),
    FieldSpec(
        "tax_period_end", FieldType.DATE, f"{HDR}/TaxPeriodEndDt", "Header A", "Tax year end date"
    ),
    FieldSpec("tax_year", FieldType.YEAR, f"{HDR}/TaxYr", "Header", "Form tax year"),
    # Form 990 Part I
    FieldSpec(
        "gross_receipts", FieldType.AMOUNT, f"{F990}/GrossReceiptsAmt", "Header G", "Gross receipts"
    ),
    FieldSpec(
        "voting_members",
        FieldType.COUNT,
        f"{F990}/VotingMembersGoverningBodyCnt",
        "Part I line 3",
        "Voting members of the governing body",
    ),
    FieldSpec(
        "employee_count",
        FieldType.COUNT,
        f"{F990}/TotalEmployeeCnt",
        "Part I line 5",
        "Total individuals employed in the calendar year",
    ),
    FieldSpec(
        "program_service_revenue_cy",
        FieldType.AMOUNT,
        f"{F990}/CYProgramServiceRevenueAmt",
        "Part I line 9",
        "Program service revenue, current year",
    ),
    FieldSpec(
        "total_revenue_py",
        FieldType.AMOUNT,
        f"{F990}/PYTotalRevenueAmt",
        "Part I line 12",
        "Total revenue, prior year",
    ),
    FieldSpec(
        "total_revenue_cy",
        FieldType.AMOUNT,
        f"{F990}/CYTotalRevenueAmt",
        "Part I line 12",
        "Total revenue, current year",
    ),
    FieldSpec(
        "salaries_cy",
        FieldType.AMOUNT,
        f"{F990}/CYSalariesCompEmpBnftPaidAmt",
        "Part I line 15",
        "Salaries, compensation, employee benefits, current year",
    ),
    FieldSpec(
        "total_expenses_cy",
        FieldType.AMOUNT,
        f"{F990}/CYTotalExpensesAmt",
        "Part I line 18",
        "Total expenses, current year",
    ),
    FieldSpec(
        "revenue_less_expenses_cy",
        FieldType.AMOUNT,
        f"{F990}/CYRevenuesLessExpensesAmt",
        "Part I line 19",
        "Revenue less expenses, current year",
    ),
    FieldSpec(
        "total_assets_eoy",
        FieldType.AMOUNT,
        f"{F990}/TotalAssetsEOYAmt",
        "Part I line 20",
        "Total assets, end of year",
    ),
    FieldSpec(
        "total_liabilities_eoy",
        FieldType.AMOUNT,
        f"{F990}/TotalLiabilitiesEOYAmt",
        "Part I line 21",
        "Total liabilities, end of year",
    ),
    FieldSpec(
        "net_assets_eoy",
        FieldType.AMOUNT,
        f"{F990}/NetAssetsOrFundBalancesEOYAmt",
        "Part I line 22",
        "Net assets or fund balances, end of year",
    ),
    # Schedule H
    FieldSpec(
        "fa_policy",
        FieldType.BOOL,
        f"{SCH_H}/FinancialAssistancePolicyInd",
        "Sch H Part I line 1a",
        "Has a financial assistance policy",
    ),
    FieldSpec(
        "fa_written_policy",
        FieldType.BOOL,
        f"{SCH_H}/WrittenPolicyInd",
        "Sch H Part I line 1b",
        "Financial assistance policy is written",
    ),
    FieldSpec(
        "community_benefit_report",
        FieldType.BOOL,
        f"{SCH_H}/AnnualCommunityBnftReportInd",
        "Sch H Part I line 6a",
        "Prepared a community benefit report",
    ),
    FieldSpec(
        "fa_at_cost_net",
        FieldType.AMOUNT,
        f"{SCH_H}/FinancialAssistanceAtCostTyp/NetCommunityBenefitExpnsAmt",
        "Sch H Part I line 7a(e)",
        "Financial assistance at cost, net community benefit expense",
    ),
    FieldSpec(
        "unreimbursed_medicaid_net",
        FieldType.AMOUNT,
        f"{SCH_H}/UnreimbursedMedicaidGrp/NetCommunityBenefitExpnsAmt",
        "Sch H Part I line 7b(e)",
        "Unreimbursed Medicaid, net community benefit expense",
    ),
    FieldSpec(
        "total_fa_means_tested_net",
        FieldType.AMOUNT,
        f"{SCH_H}/TotalFinancialAssistanceTyp/NetCommunityBenefitExpnsAmt",
        "Sch H Part I line 7d(e)",
        "Total financial assistance and means-tested government programs, net",
    ),
    FieldSpec(
        "total_community_benefit_net",
        FieldType.AMOUNT,
        f"{SCH_H}/TotalCommunityBenefitsGrp/NetCommunityBenefitExpnsAmt",
        "Sch H Part I line 7k(e)",
        "Total community benefit, net expense",
    ),
    FieldSpec(
        "total_community_benefit_pct",
        FieldType.PERCENT,
        f"{SCH_H}/TotalCommunityBenefitsGrp/TotalExpensePct",
        "Sch H Part I line 7k(f)",
        "Total community benefit as a percent of total expense",
    ),
    FieldSpec(
        "bad_debt_reported",
        FieldType.BOOL,
        f"{SCH_H}/BadDebtExpenseReportedInd",
        "Sch H Part III line 1",
        "Reported bad debt expense per HFMA Statement No. 15",
    ),
    FieldSpec(
        "bad_debt_expense",
        FieldType.AMOUNT,
        f"{SCH_H}/BadDebtExpenseAmt",
        "Sch H Part III line 2",
        "Bad debt expense at cost",
    ),
    FieldSpec(
        "medicare_revenue",
        FieldType.AMOUNT,
        f"{SCH_H}/ReimbursedByMedicareAmt",
        "Sch H Part III line 5",
        "Total revenue received from Medicare",
    ),
    FieldSpec(
        "medicare_cost",
        FieldType.AMOUNT,
        f"{SCH_H}/CostOfCareReimbursedByMedcrAmt",
        "Sch H Part III line 6",
        "Medicare allowable costs of care",
    ),
    FieldSpec(
        "medicare_surplus_shortfall",
        FieldType.AMOUNT,
        f"{SCH_H}/MedicareSurplusOrShortfallAmt",
        "Sch H Part III line 7",
        "Medicare surplus or (shortfall)",
    ),
    FieldSpec(
        "hospital_facilities_count",
        FieldType.COUNT,
        f"{SCH_H}/HospitalFacilitiesCnt",
        "Sch H Part V Section A",
        "Number of licensed hospital facilities",
    ),
    # Narrative
    FieldSpec(
        "mission_brief",
        FieldType.NARRATIVE,
        f"{F990}/ActivityOrMissionDesc",
        "Part I line 1",
        "Brief description of mission or most significant activities",
    ),
    FieldSpec(
        "mission_statement",
        FieldType.NARRATIVE,
        f"{F990}/MissionDesc",
        "Part III line 1",
        "Organization's mission",
    ),
)

FIELDS_BY_NAME: dict[str, FieldSpec] = {f.name: f for f in FIELDS}
