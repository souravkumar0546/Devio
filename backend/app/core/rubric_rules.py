"""
Deterministic scorecard-compliance checks (Annexure-02/03), mirroring sop_rules.
Zero-LLM: regex/keyword presence on FILLED fields only — empty fields are handled
by priority questions, not warnings.
"""

from __future__ import annotations

import re

from app.core.rubric_config import select_rubric
from app.knowledge.rubric_loader import get_rubrics
from app.models.session import Session
from app.models.template import FieldStatus

_PR_REF_RE = re.compile(r"\bPR\b[\s.#:/-]*(?:no\.?|number|#)?[\s.#:/-]*\d", re.IGNORECASE)
_NONE_FOUND_RE = re.compile(
    r"\bno\s+(similar|such|previous|prior|repeat)\b"
    r"|\bnone\s+(were\s+|was\s+)?(found|identified|observed)\b"
    r"|\bnot\s+(been\s+)?identified\b",
    re.IGNORECASE,
)
_TIMELINE_RE = re.compile(
    r"within\s+\d+|\d+\s*(working\s+)?days?\b|\d+\s*weeks?\b|\d+\s*months?\b"
    r"|target\s+(\w+\s+)?date|\bTCD\b|\bby\s+\d{1,2}[-/\s]?[A-Za-z]{3,9}",
    re.IGNORECASE,
)
# date (12-Aug-2024, 2024-08-12, 12/08/24, 26Aug2022, 14 Jun 2024) or time (14:30)
_DATETIME_RE = re.compile(
    r"\d{1,2}\s*[-/]?\s*[A-Za-z]{3,9}\s*[-/]?\s*\d{2,4}"
    r"|\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|\d{1,2}:\d{2}"
)


def _filled_value(fields, field_id: str) -> str:
    f = fields.get(field_id)
    if f is not None and f.status in (FieldStatus.FILLED, FieldStatus.PARTIAL) and f.value:
        return f.value
    return ""


def validate_rubric_compliance(session: Session) -> list[str]:
    """Check filled fields against the applicable scorecard's minimum information."""
    if not get_rubrics():
        return []
    rubric_id = select_rubric(session)
    if rubric_id is None:
        return []

    warnings = []
    fields = session.fields

    hist = _filled_value(fields, "historical_similar_events")
    if hist and not _PR_REF_RE.search(hist) and not _NONE_FOUND_RE.search(hist):
        warnings.append(
            "Historical check should list past PR references for similar events, "
            "or state explicitly that none were found."
        )

    for fid, label in (("corrective_actions", "Corrective actions"),
                       ("preventive_actions", "Preventive actions")):
        value = _filled_value(fields, fid)
        if value and not _TIMELINE_RE.search(value):
            warnings.append(
                f"{label} should state a target timeline for each action "
                f"(e.g. 'Within 30 working days from approval')."
            )

    if rubric_id == "major_critical":
        seq = _filled_value(fields, "sequence_of_events")
        if seq and not _DATETIME_RE.search(seq):
            warnings.append(
                "Sequence of events should be chronological with date/time stamps "
                "for key events."
            )

    return warnings
