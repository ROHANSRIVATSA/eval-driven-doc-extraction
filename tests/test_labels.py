import datetime as dt

import pytest

from hospital990.fields import FIELDS, FIELDS_BY_NAME
from hospital990.labels import convert, parse_labels

# Trimmed from a real return (EIN 14-1348692, tax period 2023-06), same structure.
XML = """\ufeff<?xml version="1.0" encoding="utf-8"?>
<Return xmlns="http://www.irs.gov/efile" returnVersion="2022v5.0">
  <ReturnHeader>
    <TaxPeriodEndDt>2023-06-30</TaxPeriodEndDt>
    <Filer>
      <EIN>141348692</EIN>
      <BusinessName><BusinessNameLine1Txt>ST PETER'S HOSPITAL</BusinessNameLine1Txt></BusinessName>
      <USAddress><StateAbbreviationCd>NY</StateAbbreviationCd></USAddress>
    </Filer>
    <TaxYr>2022</TaxYr>
  </ReturnHeader>
  <ReturnData>
    <IRS990>
      <GrossReceiptsAmt>736812206</GrossReceiptsAmt>
      <ActivityOrMissionDesc>TO PROVIDE HEALTH CARE   AND HOSPITAL SERVICES</ActivityOrMissionDesc>
      <CYTotalRevenueAmt>736485460</CYTotalRevenueAmt>
      <CYRevenuesLessExpensesAmt>-1629634</CYRevenuesLessExpensesAmt>
    </IRS990>
    <IRS990ScheduleH>
      <FinancialAssistancePolicyInd>1</FinancialAssistancePolicyInd>
      <BadDebtExpenseReportedInd>0</BadDebtExpenseReportedInd>
      <TotalCommunityBenefitsGrp>
        <NetCommunityBenefitExpnsAmt>43867642</NetCommunityBenefitExpnsAmt>
        <TotalExpensePct>0.06240</TotalExpensePct>
      </TotalCommunityBenefitsGrp>
      <MedicareSurplusOrShortfallAmt>-11734710</MedicareSurplusOrShortfallAmt>
    </IRS990ScheduleH>
  </ReturnData>
</Return>""".encode()


def test_field_list_is_the_approved_33() -> None:
    assert len(FIELDS) == 33
    assert len(FIELDS_BY_NAME) == 33


def test_parse_labels_types_and_values() -> None:
    labels = parse_labels(XML)
    assert set(labels) == set(FIELDS_BY_NAME)
    assert labels["ein"] == "141348692"
    assert labels["org_name"] == "ST PETER'S HOSPITAL"
    assert labels["state"] == "NY"
    assert labels["tax_period_end"] == dt.date(2023, 6, 30)
    assert labels["tax_year"] == 2022
    assert labels["total_revenue_cy"] == 736485460
    assert labels["revenue_less_expenses_cy"] == -1629634
    assert labels["medicare_surplus_shortfall"] == -11734710
    assert labels["total_community_benefit_pct"] == pytest.approx(0.0624)
    assert labels["fa_policy"] is True
    assert labels["bad_debt_reported"] is False
    assert labels["mission_brief"] == "TO PROVIDE HEALTH CARE AND HOSPITAL SERVICES"


def test_missing_fields_are_none() -> None:
    labels = parse_labels(XML)
    assert labels["bad_debt_expense"] is None
    assert labels["mission_statement"] is None


def test_rejects_non_irs_xml() -> None:
    with pytest.raises(ValueError, match="not an IRS e-file return"):
        parse_labels(b"<Other/>")


def test_bool_rejects_unknown_value() -> None:
    with pytest.raises(ValueError):
        convert(FIELDS_BY_NAME["fa_policy"], "maybe")


def test_ein_keeps_leading_zero() -> None:
    assert convert(FIELDS_BY_NAME["ein"], "42133860") == "042133860"


def test_org_name_joins_second_line_of_filer_name_only() -> None:
    xml = XML.replace(
        b"<BusinessNameLine1Txt>ST PETER'S HOSPITAL</BusinessNameLine1Txt>",
        b"<BusinessNameLine1Txt>WELLMONT HAWKINS COUNTY MEMORIAL</BusinessNameLine1Txt>"
        b"<BusinessNameLine2Txt>HOSPITAL INC</BusinessNameLine2Txt>",
    ).replace(
        b"<TaxYr>2022</TaxYr>",
        b"<TaxYr>2022</TaxYr><PreparerFirmGrp><PreparerFirmName>"
        b"<BusinessNameLine1Txt>A FIRM</BusinessNameLine1Txt>"
        b"<BusinessNameLine2Txt>LLP</BusinessNameLine2Txt></PreparerFirmName></PreparerFirmGrp>",
    )
    assert parse_labels(xml)["org_name"] == "WELLMONT HAWKINS COUNTY MEMORIAL HOSPITAL INC"
    assert parse_labels(XML)["org_name"] == "ST PETER'S HOSPITAL"
