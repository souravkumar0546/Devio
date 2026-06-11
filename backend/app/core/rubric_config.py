"""
Curated mapping between QA scorecard elements (Annexure-02/03) and template fields.

The criteria TEXT comes from the parsed xlsx (knowledge.rubric_loader — auto-updates
when QA revises an annexure). This module owns the interpretation that cannot come
from the sheets: which element grades which field, what minimum information each
field needs, and which rubric applies to a session.
"""

from __future__ import annotations

import re
from typing import Optional

from app.core.field_config import FIELD_CLASS
from app.knowledge.rubric_loader import get_rubrics


def _norm(name: str) -> str:
    """Normalize an element name so minor wording drift still matches."""
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


# Normalized parsed element name -> template field IDs it grades.
# Keys must match _norm(element.name) of the parsed rubrics; the integrity check
# below (run at startup and in tests) reports any orphan on either side.
ELEMENT_TO_FIELDS: dict[str, list[str]] = {
    "description of the event": ["description"],
    # Annexure-02 initial impact element (multiline name in the sheet)
    "1 affected product materials equipment 2 impact to other sites products and materials": ["preliminary_impact"],
    # Annexure-03 initial impact element
    "affected product materials equipment system": ["preliminary_impact"],
    "immediate action correction": ["immediate_actions", "corrections"],
    "historical check is this a repeat incident": ["historical_similar_events", "historical_data_source"],
    "sequence of events": ["sequence_of_events"],
    "root cause analysis": ["five_why", "root_causes"],
    "in depth evaluation of identified direct cause obvious error human error": ["root_causes"],
    "root cause analysis findings": ["root_causes"],
    "evaluation of root cause with historical check findings": ["historical_root_cause_eval"],
    "impact on quality of product": ["impact_product_quality"],
    "impact on other products": ["impact_other_products"],
    "impact on other batches materials under storage equipment facility systems documents analytical data": ["impact_other_batches"],
    "impact on quality management system compliance and regulatory submission documents": ["impact_qms_regulatory"],
    "impact on validated state of product process or analytical method": ["impact_validated_state"],
    "impact on preventive maintenance calibration or qualification status of equipment utility or facility": ["impact_pm_calibration"],
    "1 capa plan implementation 2 interim actions if applicable": ["corrective_actions", "preventive_actions"],
    "retraining of procedures proposed as only capa for repeat root cause": ["corrective_actions", "preventive_actions"],
    "repeat capa proposed for repeat root cause": ["corrective_actions", "preventive_actions"],
    "summary and conclusion": ["conclusion"],
}

# Parsed elements that intentionally have no scorecard block: classification is
# enforced deterministically (_match_category) and notification evidence has no
# template field.
UNMAPPED_OK: set[str] = {
    "escalation criterion and classification",
}

# Minimum information the scorecard demands, as question-ready phrases.
# Keys must be askable (user/hybrid) fields — they extend priority questions.
MIN_INFO: dict[str, dict[str, list[str]]] = {
    "major_critical": {
        "document_ref_number": ["the PR/document reference number for this investigation"],
        "historical_similar_events": ["past PR references for similar events, or an explicit statement that none were found"],
        "historical_data_source": ["data sources reviewed (TrackWise log, deviation log book, trends, audit reports)"],
        "sequence_of_events": ["chronological step-by-step events with date and time stamps"],
        "investigation_team": ["each member's name, employee ID and department"],
        "immediate_actions": ["actions taken to stop further impact, or justification if none were needed"],
    },
    "minor": {
        "document_ref_number": ["the PR/document reference number for this investigation"],
        "historical_similar_events": ["past PR references for similar events, or an explicit statement that none were found"],
        "historical_data_source": ["data sources reviewed (TrackWise log, deviation log book, trends, audit reports)"],
        "immediate_actions": ["the immediate action/correction taken, if applicable"],
    },
}

CATEGORY_QUESTION: dict = {
    "field_id": "source_category",
    "question": (
        "Should this deviation be investigated as Minor or as Major/Critical? "
        "The QA scorecard requirements differ between the two."
    ),
    "unlocks": [],
}


def _field_value(session, field_id: str) -> str:
    f = session.fields.get(field_id)
    return (f.value or "").strip() if f else ""


def select_rubric(session) -> Optional[str]:
    """Which scorecard applies to this session. None = not determinable yet.

    Matching is lenient (word-boundary, not exact) because manual field edits
    via the PUT endpoint store raw text like "Major deviation".
    """
    source_type = _field_value(session, "source_type").lower()
    if (
        re.search(r"\boos\b|out of specification", source_type)
        or (re.search(r"\boot\b|out of trend", source_type) and "troublesh" not in source_type)
        or "customer complaint" in source_type
    ):
        return "major_critical"
    category = _field_value(session, "source_category").lower()
    if re.search(r"\bcritical\b|\bmajor\b", category):
        return "major_critical"
    if re.search(r"\bminor\b", category):
        return "minor"
    return None


def get_scorecard_block(field_id: str, session) -> str:
    """SCORECARD REQUIREMENTS prompt block for one field, or "" when not applicable."""
    rubric_id = select_rubric(session)
    if rubric_id is None:
        return ""
    rubric = get_rubrics().get(rubric_id)
    if rubric is None:
        return ""
    entries = [
        (el.name, el.best_text) for el in rubric.elements
        if field_id in ELEMENT_TO_FIELDS.get(_norm(el.name), ())
    ]
    if not entries:
        return ""
    bullets = "\n".join(f"- [{name}] {text}" for name, text in entries)
    return (
        "SCORECARD REQUIREMENTS (QA will score this section against these criteria; "
        "write so that ALL applicable points are satisfied. Where these criteria "
        "require more detail than the style example, the criteria win — but stay "
        "as concise as coverage allows):\n" + bullets
    )


def adjust_priority_questions(questions: list[dict], session) -> list[dict]:
    """
    Scorecard gating for this turn's priority questions.
    - Rubrics not loaded: unchanged.
    - Category unknown: the category question comes first (it gates everything else).
    - Rubric selected: question wording is extended with the scorecard's minimum info.
    """
    if not get_rubrics():
        return questions
    rubric_id = select_rubric(session)
    if rubric_id is None:
        if not _field_value(session, "source_category"):
            return [CATEGORY_QUESTION] + questions[:2]
        return questions
    min_info = MIN_INFO.get(rubric_id, {})
    adjusted = []
    for q in questions:
        items = min_info.get(q["field_id"])
        if items:
            q = {**q, "question": q["question"].rstrip() + " The scorecard needs: " + "; ".join(items) + "."}
        adjusted.append(q)
    return adjusted


def check_mapping_integrity(rubrics: dict) -> list[str]:
    """Startup sanity check: catches annexure revisions that rename/add elements."""
    problems = []
    for key, field_ids in ELEMENT_TO_FIELDS.items():
        for fid in field_ids:
            if fid not in FIELD_CLASS:
                problems.append(f"ELEMENT_TO_FIELDS['{key}'] -> unknown field '{fid}'")
    for rubric_id, fields in MIN_INFO.items():
        for fid in fields:
            if FIELD_CLASS.get(fid) not in ("user", "hybrid"):
                problems.append(
                    f"MIN_INFO['{rubric_id}'] -> field '{fid}' is not an askable (user/hybrid) field"
                )
    parsed = {_norm(el.name) for r in rubrics.values() for el in r.elements}
    if not parsed:
        return problems
    for key in ELEMENT_TO_FIELDS:
        if key not in parsed:
            problems.append(f"Mapped element not found in any parsed rubric: '{key}'")
    for name in sorted(parsed):
        if name not in ELEMENT_TO_FIELDS and name not in UNMAPPED_OK:
            problems.append(f"Parsed element neither mapped nor in UNMAPPED_OK: '{name}'")
    for name in sorted(UNMAPPED_OK - parsed):
        problems.append(f"UNMAPPED_OK entry no longer parsed from any rubric: '{name}'")
    return problems
