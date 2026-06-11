import pytest

from app.config import settings

pytestmark = pytest.mark.skipif(
    not (settings.rubrics_dir.exists() and any(settings.rubrics_dir.glob("*.xlsx"))),
    reason="scorecard xlsx files not present (backend/data/ is gitignored)",
)

from app.core import rubric_config
from app.core.rubric_config import (
    adjust_priority_questions,
    check_mapping_integrity,
    get_scorecard_block,
    select_rubric,
)
from app.core.field_config import get_askable_field_ids, get_priority_questions
from app.knowledge.rubric_loader import get_rubrics
from app.models.session import Session
from app.models.template import FieldStatus


def _session(**field_values) -> Session:
    s = Session()
    for fid, value in field_values.items():
        s.fields[fid].value = value
        s.fields[fid].status = FieldStatus.FILLED
    return s


def test_mapping_integrity():
    # Failure messages list the exact orphan names — if QA renames an element,
    # this test (and the startup check) tells you the new parsed name to map.
    assert check_mapping_integrity(get_rubrics()) == []


def test_select_rubric_table():
    assert select_rubric(_session()) is None
    assert select_rubric(_session(source_category="Minor")) == "minor"
    assert select_rubric(_session(source_category="Major")) == "major_critical"
    assert select_rubric(_session(source_category="Critical")) == "major_critical"
    assert select_rubric(_session(source_type="OOS")) == "major_critical"
    assert select_rubric(_session(source_type="OOT")) == "major_critical"
    assert select_rubric(_session(source_type="Customer Complaint")) == "major_critical"
    # OOS/OOT/complaint outranks a contradictory Minor category (Annexure-02 covers them)
    assert select_rubric(_session(source_type="OOS", source_category="Minor")) == "major_critical"
    assert select_rubric(_session(source_type="Deviation")) is None
    # lenient matching: manual edits via the PUT endpoint store raw text
    assert select_rubric(_session(source_category="Major deviation")) == "major_critical"
    assert select_rubric(_session(source_category=" MINOR ")) == "minor"
    assert select_rubric(_session(source_type="Out of Specification (OOS)")) == "major_critical"
    assert select_rubric(_session(source_category="documentation error")) is None


def test_scorecard_block_for_mapped_field():
    block = get_scorecard_block("root_causes", _session(source_category="Major"))
    assert block.startswith("SCORECARD REQUIREMENTS")
    assert "root cause" in block.lower()


def test_scorecard_block_minor_differs_from_major():
    major = get_scorecard_block("description", _session(source_category="Major"))
    minor = get_scorecard_block("description", _session(source_category="Minor"))
    assert major and minor and major != minor
    assert "5W" in minor  # Annexure-03 wording


def test_scorecard_block_empty_cases():
    assert get_scorecard_block("root_causes", _session()) == ""  # no rubric yet
    assert get_scorecard_block("gemba_walk", _session(source_category="Major")) == ""  # unmapped


def test_capa_field_collects_all_capa_elements():
    # Annexure-02 has three CAPA-section elements; all grade corrective_actions
    block = get_scorecard_block("corrective_actions", _session(source_category="Major"))
    assert "Retraining" in block
    assert "Repeat CAPA" in block


def test_category_question_prepended_when_unknown():
    questions = get_priority_questions(set(get_askable_field_ids()))
    adjusted = adjust_priority_questions(questions, _session())
    assert adjusted[0]["field_id"] == "source_category"
    assert len(adjusted) <= 3


def test_min_info_enrichment_does_not_mutate_originals():
    questions = get_priority_questions({"historical_similar_events"})
    adjusted = adjust_priority_questions(questions, _session(source_category="Major"))
    assert "The scorecard needs:" in adjusted[0]["question"]
    assert "past PR references" in adjusted[0]["question"]
    # the shared QUESTION_PRIORITY dict must not be mutated
    assert "The scorecard needs:" not in questions[0]["question"]


def test_no_rubrics_loaded_noop(monkeypatch):
    monkeypatch.setattr(rubric_config, "get_rubrics", lambda: {})
    questions = get_priority_questions({"historical_similar_events"})
    assert adjust_priority_questions(questions, _session()) == questions
