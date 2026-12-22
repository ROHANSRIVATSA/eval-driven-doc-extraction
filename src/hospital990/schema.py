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
