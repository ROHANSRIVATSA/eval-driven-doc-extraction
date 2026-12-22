"""Ground-truth labels: parse the 33 fields out of an IRS e-file XML return."""

from __future__ import annotations

import datetime as dt
import xml.etree.ElementTree as ET

from hospital990.fields import FIELDS, FieldSpec, FieldType

IRS_NS = "http://www.irs.gov/efile"

Value = str | int | float | bool | dt.date | None

_TRUE = {"1", "true", "x"}
_FALSE = {"0", "false"}


def _ns_path(path: str) -> str:
    return "/".join(f"{{{IRS_NS}}}{part}" for part in path.split("/"))


def convert(spec: FieldSpec, text: str) -> Value:
    """Convert raw XML text to the field's Python type."""
    t = text.strip()
    match spec.type:
        case FieldType.AMOUNT | FieldType.COUNT | FieldType.YEAR:
            return int(t)
        case FieldType.PERCENT:
            return float(t)
        case FieldType.BOOL:
            low = t.lower()
            if low in _TRUE:
                return True
            if low in _FALSE:
                return False
            raise ValueError(f"{spec.name}: not a yes/no value: {text!r}")
        case FieldType.DATE:
            return dt.date.fromisoformat(t)
        case FieldType.ID:
            return t.zfill(9) if spec.name == "ein" else t
        case _:
            return " ".join(t.split())


def parse_labels(xml: bytes) -> dict[str, Value]:
    """All fields for one return. A field missing from the XML is None."""
    root = ET.fromstring(xml)  # ElementTree handles the UTF-8 byte-order mark
    if root.tag != f"{{{IRS_NS}}}Return":
        raise ValueError(f"not an IRS e-file return: root is {root.tag}")
    out: dict[str, Value] = {}
    for spec in FIELDS:
        el = root.find(_ns_path(spec.xml_path))
        text = el.text if el is not None and el.text else None
        if text and spec.continuation:
            more = root.find(_ns_path(spec.continuation))
            if more is not None and more.text:
                text = f"{text} {more.text}"  # long names continue on a second line
        out[spec.name] = convert(spec, text) if text else None
    return out
