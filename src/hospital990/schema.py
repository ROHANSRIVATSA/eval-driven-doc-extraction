"""The extraction schema the model fills, and conversion of its answer to label types.

The model sees values as printed on the form (percent as 6.24, dates as YYYY-MM-DD,
the EIN with or without its hyphen). to_label_values converts them to the same Python
types parse_labels produces from the XML, so Phase 3 can compare like with like.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, create_model

from hospital990.fields import FIELDS, FieldSpec, FieldType
from hospital990.labels import Value

_OUTPUT_TYPES: dict[FieldType, Any] = {
    FieldType.ID: str | None,
    FieldType.NAME: str | None,
    FieldType.CODE: str | None,
    FieldType.DATE: str | None,
    FieldType.YEAR: int | None,
    FieldType.AMOUNT: int | None,
    FieldType.COUNT: int | None,
    FieldType.PERCENT: float | None,
    FieldType.BOOL: bool | None,
    FieldType.NARRATIVE: str | None,
}

_HINTS: dict[FieldType, str] = {
    FieldType.AMOUNT: "Whole US dollars as an integer. Amounts in parentheses are negative.",
    FieldType.COUNT: "Integer.",
    FieldType.YEAR: "Four-digit year.",
    FieldType.PERCENT: "The percentage as printed, as a number: 6.24 for 6.24%.",
    FieldType.BOOL: "true if the Yes box is checked, false if the No box is checked.",
    FieldType.DATE: "ISO date, YYYY-MM-DD.",
    FieldType.ID: "Nine digits.",
    FieldType.CODE: "Two-letter US state code.",
    FieldType.NAME: "As printed.",
    FieldType.NARRATIVE: "The text as printed, joined into one paragraph.",
}


def _description(spec: FieldSpec) -> str:
    return f"{spec.description} ({spec.form_line}). {_HINTS[spec.type]} null if blank."


def build_model() -> type[BaseModel]:
    fields: dict[str, Any] = {
        f.name: (_OUTPUT_TYPES[f.type], Field(description=_description(f))) for f in FIELDS
    }
    return create_model(
        "Extraction", __config__=ConfigDict(extra="forbid"), **fields
    )  # every field required: the model must answer each one, with null when blank


Extraction = build_model()


def json_schema() -> dict[str, Any]:
    return Extraction.model_json_schema()


def to_label_values(ext: BaseModel) -> dict[str, Value]:
    """Model answer -> the Python types used for labels. Unparseable values become None."""
    out: dict[str, Value] = {}
    raw = ext.model_dump()
    for spec in FIELDS:
        v = raw.get(spec.name)
        if v is None:
            out[spec.name] = None
            continue
        match spec.type:
            case FieldType.PERCENT:
                out[spec.name] = round(float(v) / 100, 6)
            case FieldType.DATE:
                try:
                    out[spec.name] = dt.date.fromisoformat(str(v).strip())
                except ValueError:
                    out[spec.name] = None
            case FieldType.ID:
                digits = re.sub(r"\D", "", str(v))
                out[spec.name] = digits.zfill(9) if spec.name == "ein" and digits else digits
            case FieldType.CODE:
                out[spec.name] = str(v).strip().upper()
            case FieldType.NAME | FieldType.NARRATIVE:
                out[spec.name] = " ".join(str(v).split())
            case _:
                out[spec.name] = v
    return out


PROMPT = """You are reading one nonprofit hospital's IRS Form 990 tax return with Schedule H.
Below are the pages that hold the requested fields, each labeled with which form page it is.

Fill every field in the JSON schema with the value printed on these pages.
- Copy values; do not compute or infer them. If a field's line is blank or not on these
  pages, return null.
- Dollar amounts: whole dollars, no commas, negative when shown in parentheses or with a
  minus sign.
- Part I of Form 990 has prior-year and current-year columns. Use the column the field asks for.
- Schedule H Part I line 7 is a table. Use column (e) net community benefit expense, or
  column (f) percent of total expense, as the field says.
"""


# ---------------------------------------------------------------- Part I both columns
# Error analysis on dev (docs/ERROR_ANALYSIS.md): the largest failure category was the
# model taking the wrong column of Form 990 Part I. These lines print two numbers. With
# this schema the model copies both, in printed order, and code picks the column.

PART1_LINES: tuple[tuple[str, str, tuple[str, str], dict[str, int]], ...] = (
    # Line 8 maps to no field. Without a slot for it, the model put line 8 into the line 9
    # slot on 29 of 150 dev filings (the first revenue line it saw).
    (
        "part1_line8",
        "Part I line 8, contributions and grants",
        ("prior_year", "current_year"),
        {},
    ),
    (
        "part1_line9",
        "Part I line 9, program service revenue (the line after contributions and grants)",
        ("prior_year", "current_year"),
        {"program_service_revenue_cy": 1},
    ),
    (
        "part1_line12",
        "Part I line 12, total revenue",
        ("prior_year", "current_year"),
        {"total_revenue_py": 0, "total_revenue_cy": 1},
    ),
    (
        "part1_line15",
        "Part I line 15, salaries, other compensation, employee benefits",
        ("prior_year", "current_year"),
        {"salaries_cy": 1},
    ),
    (
        "part1_line18",
        "Part I line 18, total expenses",
        ("prior_year", "current_year"),
        {"total_expenses_cy": 1},
    ),
    (
        "part1_line19",
        "Part I line 19, revenue less expenses",
        ("prior_year", "current_year"),
        {"revenue_less_expenses_cy": 1},
    ),
    (
        "part1_line20",
        "Part I line 20, total assets",
        ("beginning_of_year", "end_of_year"),
        {"total_assets_eoy": 1},
    ),
    (
        "part1_line21",
        "Part I line 21, total liabilities",
        ("beginning_of_year", "end_of_year"),
        {"total_liabilities_eoy": 1},
    ),
    (
        "part1_line22",
        "Part I line 22, net assets or fund balances",
        ("beginning_of_year", "end_of_year"),
        {"net_assets_eoy": 1},
    ),
)
_PART1_FIELDS = {f for _, _, _, m in PART1_LINES for f in m}
_COLUMN_HINT = {
    "prior_year": "left number on the line, under the Prior Year heading",
    "current_year": "right number on the line, under the Current Year heading",
    "beginning_of_year": "left number on the line, under Beginning of Current Year",
    "end_of_year": "right number on the line, under End of Year",
}


def build_two_column_model() -> type[BaseModel]:
    fields: dict[str, Any] = {}
    for f in FIELDS:
        if f.name not in _PART1_FIELDS:
            fields[f.name] = (_OUTPUT_TYPES[f.type], Field(description=_description(f)))
    for key, desc, cols, _ in PART1_LINES:
        sub = create_model(
            f"{key}_columns",
            __config__=ConfigDict(extra="forbid"),
            **{
                c: (
                    int | None,
                    Field(
                        description=f"{_COLUMN_HINT[c]}. Whole dollars, negative when in "
                        "parentheses or with a minus sign. null if blank."
                    ),
                )
                for c in cols
            },
        )
        fields[key] = (sub, Field(description=f"{desc}: both numbers, in printed order."))
    return create_model("ExtractionTwoColumn", __config__=ConfigDict(extra="forbid"), **fields)


ExtractionTwoColumn = build_two_column_model()


def two_column_to_label_values(ext: BaseModel) -> dict[str, Value]:
    """Flatten the Part I column pairs back to the 33 fields, then convert as usual."""
    raw = ext.model_dump()
    flat = {k: v for k, v in raw.items() if not k.startswith("part1_line")}
    for key, _, cols, mapping in PART1_LINES:
        pair = raw[key] or {}
        for field, idx in mapping.items():
            flat[field] = pair.get(cols[idx])
    return to_label_values(Extraction.model_validate(flat))


PROMPT_TWO_COLUMN = (
    PROMPT
    + """- Form 990 Part I lines 8 to 22 print two numbers per line. Copy both, in printed
  order: prior year then current year (lines 8 to 19), beginning of year then end of
  year (lines 20 to 22).
"""
)


def schema_for(part1_both_columns: bool):
    """(prompt, model class, JSON schema, converter) for a configuration."""
    if part1_both_columns:
        return (
            PROMPT_TWO_COLUMN,
            ExtractionTwoColumn,
            ExtractionTwoColumn.model_json_schema(),
            two_column_to_label_values,
        )
    return PROMPT, Extraction, json_schema(), to_label_values
