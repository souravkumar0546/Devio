"""
Parse the QA investigation scoring checklists (Annexure-02 / Annexure-03) from
backend/data/rubrics/*.xlsx into structured rubrics.

The parser anchors on STRUCTURE, not cell coordinates, so it survives row
insertion/removal when QA revises an annexure:
- section header rows:  "5. Investigation and Root Cause Analysis:"  (column A only)
- element header rows:  "Key Element | Best (n) | [Good (n)] | Poor (n) | ..."
  (weights are read from the header text — the two annexures differ only here)
- element rows:         name in column A, Best text in B, Good/"NA" in D, Poor in F
- trailing note/score rows end parsing
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.config import settings


@dataclass
class RubricElement:
    rubric_id: str
    section: str
    name: str
    best_text: str
    good_text: Optional[str]
    poor_text: str
    max_score: int


@dataclass
class Rubric:
    rubric_id: str  # "minor" | "major_critical"
    title: str
    elements: list[RubricElement] = field(default_factory=list)


_SECTION_RE = re.compile(r"^(\d+)\.\s*(.+?):?\s*$")
_WEIGHT_RE = re.compile(r"\((\d+)\)")
_STOP_PREFIXES = (
    "note:", "acceptance criteria", "total score", "result",
    "scored by", "all key elements",
)


def _clean(value) -> str:
    """Cell text -> single line: tabs to spaces, newlines to '; ', spaces collapsed."""
    if value is None:
        return ""
    text = str(value).replace("\t", " ")
    text = re.sub(r"\s*\n\s*", "; ", text.strip())
    return re.sub(r"  +", " ", text).strip()


def parse_rubric_xlsx(path: Path) -> Rubric:
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.worksheets[0]
    rubric_id = "minor" if "minor" in path.name.lower() else "major_critical"
    rubric = Rubric(rubric_id=rubric_id, title=_clean(ws.cell(row=1, column=2).value))

    section = ""
    best_weight: Optional[int] = None

    for row in ws.iter_rows(values_only=True):
        a = _clean(row[0] if len(row) > 0 else None)
        b = _clean(row[1] if len(row) > 1 else None)
        if not a and not b:
            continue
        low = a.lower()
        if any(low.startswith(p) for p in _STOP_PREFIXES):
            break

        if low == "key element":
            m = _WEIGHT_RE.search(b)
            best_weight = int(m.group(1)) if m else None
            continue

        section_match = _SECTION_RE.match(a)
        if section_match and not b:
            section = section_match.group(2).strip()
            continue

        if best_weight and a and b:
            d = _clean(row[3] if len(row) > 3 else None)
            rubric.elements.append(RubricElement(
                rubric_id=rubric_id,
                section=section,
                name=a,
                best_text=b,
                good_text=None if (not d or d.upper() == "NA") else d,
                poor_text=_clean(row[5] if len(row) > 5 else None),
                max_score=best_weight,
            ))

    return rubric


def load_rubrics() -> dict[str, Rubric]:
    """Parse every scorecard in data/rubrics/. Any failure degrades, never raises."""
    rubrics: dict[str, Rubric] = {}
    rubrics_dir = settings.rubrics_dir
    if not rubrics_dir.exists():
        print(f"[RUBRICS] Directory not found: {rubrics_dir} — scorecard features disabled")
        return rubrics
    for path in sorted(rubrics_dir.glob("*.xlsx")):
        if path.name.startswith("~$"):  # Excel lock files
            continue
        try:
            rubric = parse_rubric_xlsx(path)
        except Exception as e:
            print(f"[RUBRICS] Failed to parse {path.name}: {e}")
            continue
        if rubric.elements:
            rubrics[rubric.rubric_id] = rubric
        else:
            print(f"[RUBRICS] No elements parsed from {path.name} — skipped")
    return rubrics


# Singleton cache, same pattern as loader.get_examples / get_sop_text
_rubrics_cache: Optional[dict[str, Rubric]] = None


def get_rubrics() -> dict[str, Rubric]:
    global _rubrics_cache
    if _rubrics_cache is None:
        _rubrics_cache = load_rubrics()
    return _rubrics_cache
