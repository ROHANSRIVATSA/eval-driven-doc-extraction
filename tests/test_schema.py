import datetime as dt
import json

import pytest
from pydantic import ValidationError

from hospital990.fields import FIELDS
from hospital990.schema import Extraction, json_schema, to_label_values


def _answer(**over):
    base = dict.fromkeys((f.name for f in FIELDS), None)
    base.update(over)
    return base


def test_schema_requires_every_field_and_allows_null():
    s = json_schema()
    assert s["required"] == [f.name for f in FIELDS]
    assert {"type": "null"} in s["properties"]["total_revenue_cy"]["anyOf"]
    assert "Part I line 12" in s["properties"]["total_revenue_cy"]["description"]


def test_missing_or_extra_keys_are_rejected():
    a = _answer()
    del a["ein"]
    with pytest.raises(ValidationError):
        Extraction.model_validate(a)
    with pytest.raises(ValidationError):
        Extraction.model_validate(_answer(extra_field=1))


def test_to_label_values_converts_to_label_types():
    ext = Extraction.model_validate_json(
        json.dumps(
            _answer(
                ein="14-1348692",
                state="ny",
                tax_period_end="2023-06-30",
                total_community_benefit_pct=6.24,
                total_revenue_cy=736485460,
                medicare_surplus_shortfall=-1200,
                org_name="  St.  Mary's   Hospital ",
                fa_policy=True,
            )
        )
    )
    v = to_label_values(ext)
    assert v["ein"] == "141348692"
    assert v["state"] == "NY"
    assert v["tax_period_end"] == dt.date(2023, 6, 30)
    assert v["total_community_benefit_pct"] == pytest.approx(0.0624)
    assert v["total_revenue_cy"] == 736485460
    assert v["medicare_surplus_shortfall"] == -1200
    assert v["org_name"] == "St. Mary's Hospital"
    assert v["fa_policy"] is True
    assert v["bad_debt_expense"] is None


def test_bad_date_becomes_none():
    v = to_label_values(Extraction.model_validate(_answer(tax_period_end="June 2023")))
    assert v["tax_period_end"] is None


def test_two_column_schema_asks_for_both_part1_columns():
    from hospital990.schema import ExtractionTwoColumn

    s = ExtractionTwoColumn.model_json_schema()
    assert "part1_line12" in s["required"] and "total_revenue_cy" not in s["properties"]
    assert "ein" in s["properties"]


def test_two_column_answer_maps_columns_to_fields():
    from hospital990.schema import (
        PART1_LINES,
        ExtractionTwoColumn,
        two_column_to_label_values,
    )

    ans = {k: v for k, v in _answer().items()}
    for key, _, cols, mapping in PART1_LINES:
        for f in mapping:
            ans.pop(f, None)
        ans[key] = {cols[0]: 100, cols[1]: 200}
    ans["part1_line12"] = {"prior_year": 133533110, "current_year": 123990683}
    ans["part1_line19"] = {"prior_year": 5524008, "current_year": -6612919}
    v = two_column_to_label_values(ExtractionTwoColumn.model_validate(ans))
    assert v["total_revenue_py"] == 133533110 and v["total_revenue_cy"] == 123990683
    assert v["revenue_less_expenses_cy"] == -6612919
    assert v["total_assets_eoy"] == 200 and v["program_service_revenue_cy"] == 200
    assert len(v) == len(FIELDS)


def test_two_column_schema_has_a_slot_for_line8_that_maps_to_no_field():
    from hospital990.schema import PART1_LINES, ExtractionTwoColumn

    s = ExtractionTwoColumn.model_json_schema()
    assert "part1_line8" in s["required"]
    line8 = next(m for k, _, _, m in PART1_LINES if k == "part1_line8")
    assert line8 == {}


def test_config_hash_covers_the_prompt_only_for_the_non_default_schema(monkeypatch):
    from pathlib import Path

    import hospital990.schema as schema
    from hospital990.config import RunConfig

    base = RunConfig.load(Path("configs/baseline.toml"))
    fix = RunConfig.load(Path("configs/part1-columns.toml"))
    assert base.config_hash().startswith("09e8d49f")  # unchanged since the baseline runs
    before = fix.config_hash()
    monkeypatch.setattr(schema, "PROMPT_TWO_COLUMN", schema.PROMPT_TWO_COLUMN + "- extra\n")
    assert fix.config_hash() != before
    assert base.config_hash().startswith("09e8d49f")
